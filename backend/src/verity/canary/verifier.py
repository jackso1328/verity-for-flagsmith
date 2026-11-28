"""Verification and root-cause diagnosis for Ground-Truth Canary."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import httpx
from pydantic import SecretStr

from verity.canary.generator import EXPOSURE_EVENT_NAME, GeneratedCanaryBatch, generate_canary_batch
from verity.canary.models import (
    CanaryDiscrepancy,
    CanaryReport,
    CanarySpec,
    ExecutionMode,
    SyntheticEvent,
)
from verity.config import Settings
from verity.integrations.flagsmith.client import FlagsmithClient
from verity.integrations.flagsmith.errors import FlagsmithError
from verity.integrations.flagsmith.source import FlagsmithExperimentationSource
from verity.models import CheckResult, VerificationStatus, aggregate_status


@dataclass(frozen=True)
class ObservedTelemetry:
    """Aggregated telemetry observed after running a Canary batch."""

    accepted: int
    rejected: int
    exposures_by_variant: dict[str, int]
    attributed_conversions_by_variant: dict[str, int]
    distinct_event_names: list[str]


def emulate_flagsmith_pipeline(
    batch: GeneratedCanaryBatch,
) -> ObservedTelemetry:
    """Apply Flagsmith's verified ingestion and per-identity exposure->conversion join rules.

    Mirrors the rules documented in Flagsmith's `sdk_events.py` and `run-an-experiment`:
    - `$flag_exposure` requires a non-empty `identifier`, matching `feature_name`, and a non-empty
      variation key in `value`. Identities served multiple distinct variants are quarantined.
    - Conversion events must match `spec.expected_event_name` **case-sensitively** and carry the
      same `identifier` as an enrolled exposure occurring at or before the conversion timestamp.
    """
    spec = batch.spec
    valid_variants = {spec.control_key, spec.treatment_key}

    # Track first exposure per identity and quarantine multi-variant identities.
    first_exposure: dict[str, tuple[str, int]] = {}
    quarantined: set[str] = set()
    distinct_names: set[str] = set()
    accepted = 0
    rejected = 0

    for ev in batch.events:
        if not ev.event:
            rejected += 1
            continue
        if ev.event == EXPOSURE_EVENT_NAME and not ev.feature_name:
            rejected += 1
            continue

        accepted += 1
        distinct_names.add(ev.event)

        if ev.event == EXPOSURE_EVENT_NAME:
            if ev.feature_name != spec.feature_name:
                continue
            if not ev.identifier or not ev.value or ev.value not in valid_variants:
                continue
            if ev.identifier in quarantined:
                continue
            existing = first_exposure.get(ev.identifier)
            if existing is None:
                first_exposure[ev.identifier] = (ev.value, ev.timestamp)
            elif existing[0] != ev.value:
                quarantined.add(ev.identifier)
                first_exposure.pop(ev.identifier, None)

    exposures_by_variant = {spec.control_key: 0, spec.treatment_key: 0}
    for variant_key, _ in first_exposure.values():
        exposures_by_variant[variant_key] += 1

    # Occurrence metric: count unique enrolled identities converting at/after exposure.
    converted_identities: dict[str, set[str]] = {
        spec.control_key: set(),
        spec.treatment_key: set(),
    }
    for ev in batch.events:
        if ev.event != spec.expected_event_name or not ev.identifier:
            continue
        enrolled = first_exposure.get(ev.identifier)
        if enrolled is None:
            continue
        variant_key, exp_ts = enrolled
        if ev.timestamp >= exp_ts:
            converted_identities[variant_key].add(ev.identifier)

    attributed_conversions = {
        variant_key: len(ids) for variant_key, ids in converted_identities.items()
    }
    return ObservedTelemetry(
        accepted=accepted,
        rejected=rejected,
        exposures_by_variant=exposures_by_variant,
        attributed_conversions_by_variant=attributed_conversions,
        distinct_event_names=sorted(distinct_names),
    )


def evaluate_canary_observations(
    batch: GeneratedCanaryBatch,
    observed: ObservedTelemetry,
    *,
    mode: ExecutionMode,
) -> CanaryReport:
    """Compare expected ground-truth counts against observed telemetry and diagnose root causes."""
    spec = batch.spec
    discrepancies: list[CanaryDiscrepancy] = []
    checks: list[CheckResult] = []

    # 1. Ingestion acceptance check
    if observed.rejected > 0 or observed.accepted == 0:
        discrepancies.append(
            CanaryDiscrepancy(
                category="ingestion_rejection",
                expected=f"{len(batch.events)} accepted, 0 rejected",
                observed=f"{observed.accepted} accepted, {observed.rejected} rejected",
                likely_cause=(
                    "Event ingestion rejected part or all of the batch (schema or timestamp)."
                ),
            )
        )
        checks.append(
            CheckResult(
                name="canary_event_ingestion",
                status=VerificationStatus.RED,
                summary=(
                    f"Ingestion rejected {observed.rejected} of {len(batch.events)} "
                    "synthetic events."
                ),
            )
        )
    else:
        checks.append(
            CheckResult(
                name="canary_event_ingestion",
                status=VerificationStatus.GREEN,
                summary=f"Accepted all {observed.accepted} synthetic events.",
            )
        )

    # 2. Exposure attribution check
    exp_ok = observed.exposures_by_variant == batch.expected_exposures
    if not exp_ok:
        total_obs_exp = sum(observed.exposures_by_variant.values())
        total_exp_exp = sum(batch.expected_exposures.values())
        cause = (
            "Exposures carried an empty or unrecognised variation key (`value`); "
            "every multivariate variation in Flagsmith must have a key to record exposures."
            if total_obs_exp == 0
            else "Observed exposure counts per variant diverged from expected synthetic traffic."
        )
        discrepancies.append(
            CanaryDiscrepancy(
                category="exposure_loss",
                expected=f"{total_exp_exp} exposures ({batch.expected_exposures})",
                observed=f"{total_obs_exp} exposures ({observed.exposures_by_variant})",
                likely_cause=cause,
            )
        )
        checks.append(
            CheckResult(
                name="canary_exposures_attributed",
                status=VerificationStatus.RED,
                summary=f"Expected {total_exp_exp} attributed exposures, observed {total_obs_exp}.",
            )
        )
    else:
        total_exp_exp = sum(batch.expected_exposures.values())
        checks.append(
            CheckResult(
                name="canary_exposures_attributed",
                status=VerificationStatus.GREEN,
                summary=(
                    f"All {total_exp_exp} exposures attributed across "
                    f"'{spec.control_key}' and '{spec.treatment_key}'."
                ),
            )
        )

    # 3. Conversion attribution & case-sensitivity / identity-join diagnosis
    conv_ok = observed.attributed_conversions_by_variant == batch.expected_conversions
    total_exp_conv = sum(batch.expected_conversions.values())
    total_obs_conv = sum(observed.attributed_conversions_by_variant.values())

    if not conv_ok:
        non_exposure_names = [n for n in observed.distinct_event_names if n != EXPOSURE_EVENT_NAME]
        case_insensitive_matches = [
            n
            for n in non_exposure_names
            if n.lower() == spec.expected_event_name.lower() and n != spec.expected_event_name
        ]
        if case_insensitive_matches:
            wrong_name = case_insensitive_matches[0]
            discrepancies.append(
                CanaryDiscrepancy(
                    category="event_name_mismatch",
                    expected=f"event '{spec.expected_event_name}' ({total_exp_conv} conversions)",
                    observed=(
                        f"event '{wrong_name}' ({total_obs_conv} conversions "
                        f"matched '{spec.expected_event_name}')"
                    ),
                    likely_cause=(
                        f"Case-sensitive event name mismatch: application sent '{wrong_name}', "
                        f"but the experiment metric expects '{spec.expected_event_name}'."
                    ),
                )
            )
        elif total_obs_conv == 0 and spec.expected_event_name in non_exposure_names and exp_ok:
            discrepancies.append(
                CanaryDiscrepancy(
                    category="identity_join_mismatch",
                    expected=(
                        f"Same identifier on exposure and '{spec.expected_event_name}' "
                        f"({total_exp_conv} joined)"
                    ),
                    observed=(
                        f"0 conversions joined despite '{spec.expected_event_name}' events arriving"
                    ),
                    likely_cause=(
                        "Identity mismatch: conversion events used a different `identifier` "
                        "(e.g. anonymous session ID) from the `$flag_exposure` identity."
                    ),
                )
            )
        else:
            discrepancies.append(
                CanaryDiscrepancy(
                    category="conversion_loss",
                    expected=f"{total_exp_conv} conversions ({batch.expected_conversions})",
                    observed=(
                        f"{total_obs_conv} conversions "
                        f"({observed.attributed_conversions_by_variant})"
                    ),
                    likely_cause=(
                        "Conversion events were dropped before reaching the warehouse or skipped "
                        "because exposures were not attributed."
                    ),
                )
            )
        checks.append(
            CheckResult(
                name="canary_conversions_attributed",
                status=VerificationStatus.RED,
                summary=(
                    f"Expected {total_exp_conv} attributed '{spec.expected_event_name}' "
                    f"conversions, observed {total_obs_conv}."
                ),
            )
        )
    else:
        checks.append(
            CheckResult(
                name="canary_conversions_attributed",
                status=VerificationStatus.GREEN,
                summary=(
                    f"All {total_exp_conv} '{spec.expected_event_name}' conversions "
                    "matched ground truth."
                ),
            )
        )

    status = aggregate_status(c.effective_status for c in checks)
    mode_tag = (
        "Live Flagsmith" if mode is ExecutionMode.LIVE_FLAGSMITH else "Sandbox pipeline simulation"
    )
    if status is VerificationStatus.GREEN:
        summary = (
            f"{mode_tag}: Canary PASSED — {sum(batch.expected_exposures.values())} exposures and "
            f"{total_exp_conv} '{spec.expected_event_name}' conversions matched ground truth."
        )
    else:
        first_cause = (
            discrepancies[0].likely_cause if discrepancies else "See failed Canary checks."
        )
        summary = f"{mode_tag}: Canary FAILED — {first_cause}"

    return CanaryReport(
        mode=mode,
        status=status,
        spec=spec,
        summary=summary,
        events_generated=len(batch.events),
        events_accepted=observed.accepted,
        events_rejected=observed.rejected,
        expected_exposures=batch.expected_exposures,
        observed_exposures=observed.exposures_by_variant,
        expected_conversions=batch.expected_conversions,
        observed_attributed_conversions=observed.attributed_conversions_by_variant,
        observed_event_names=observed.distinct_event_names,
        discrepancies=discrepancies,
        checks=checks,
    )


def run_sandbox_canary(spec: CanarySpec) -> CanaryReport:
    """Run Canary locally in sandbox mode (no network calls; never claims live status)."""
    batch = generate_canary_batch(spec)
    observed = emulate_flagsmith_pipeline(batch)
    return evaluate_canary_observations(batch, observed, mode=ExecutionMode.SANDBOX_SIMULATION)


def send_events_to_flagsmith(
    base_url: str,
    environment_key: SecretStr,
    events: Sequence[SyntheticEvent],
    *,
    timeout: float = 10.0,
    transport: httpx.BaseTransport | None = None,
) -> tuple[int, int]:
    """POST synthetic Canary events to Flagsmith's `/api/v1/events/` endpoint.

    This sends SDK telemetry events only — it never creates, modifies, or deletes flags.
    """
    payload = {"events": [ev.model_dump(exclude_none=True) for ev in events]}
    headers = {
        "Content-Type": "application/json",
        "X-Environment-Key": environment_key.get_secret_value(),
    }
    url = f"{base_url.rstrip('/')}/api/v1/events/"
    with httpx.Client(timeout=timeout, transport=transport, follow_redirects=True) as http:
        try:
            resp = http.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise RuntimeError(
                f"Could not reach Flagsmith events endpoint at {base_url} ({type(exc).__name__})"
            ) from exc

    if resp.status_code in (401, 403):
        raise RuntimeError(f"Events endpoint denied the environment key (HTTP {resp.status_code}).")
    if resp.status_code == 404:
        raise RuntimeError(
            "Events endpoint returned HTTP 404 "
            "(environment does not use the Flagsmith-database warehouse)."
        )
    if resp.status_code not in (200, 202, 400):
        raise RuntimeError(f"Events endpoint returned unexpected HTTP {resp.status_code}.")

    try:
        body = resp.json()
    except ValueError as exc:
        raise RuntimeError("Events endpoint returned a non-JSON body.") from exc

    accepted = int(body.get("accepted", 0)) if isinstance(body, dict) else 0
    rejected_list = body.get("rejected", []) if isinstance(body, dict) else []
    rejected = len(rejected_list) if isinstance(rejected_list, list) else 0
    return accepted, rejected


def run_live_canary(
    settings: Settings,
    spec: CanarySpec,
    *,
    ingest_transport: httpx.BaseTransport | None = None,
    mgmt_transport: httpx.BaseTransport | None = None,
) -> CanaryReport:
    """Run Ground-Truth Canary against a configured self-hosted Flagsmith instance.

    If Flagsmith is not configured or cannot be reached, returns ``UNKNOWN`` honestly.
    """
    batch = generate_canary_batch(spec)
    missing = settings.missing_for_flagsmith()
    if missing:
        check = CheckResult(
            name="canary_live_prerequisites",
            status=VerificationStatus.UNKNOWN,
            summary="Live Canary could not run because Flagsmith is not configured.",
            details={"missing": ", ".join(missing)},
        )
        return CanaryReport(
            mode=ExecutionMode.LIVE_FLAGSMITH,
            status=VerificationStatus.UNKNOWN,
            spec=spec,
            summary="Live Flagsmith is not configured; Canary status is UNKNOWN.",
            events_generated=len(batch.events),
            events_accepted=0,
            events_rejected=0,
            expected_exposures=batch.expected_exposures,
            observed_exposures={},
            expected_conversions=batch.expected_conversions,
            observed_attributed_conversions={},
            checks=[check],
        )

    assert settings.flagsmith_api_url is not None
    assert settings.flagsmith_admin_api_key is not None
    assert settings.flagsmith_environment_key is not None

    try:
        accepted, rejected = send_events_to_flagsmith(
            settings.flagsmith_api_url,
            settings.flagsmith_environment_key,
            batch.events,
            timeout=settings.flagsmith_request_timeout_seconds,
            transport=ingest_transport,
        )
    except RuntimeError as exc:
        check = CheckResult(
            name="canary_event_ingestion",
            status=VerificationStatus.UNKNOWN,
            summary=f"Live Canary event ingestion could not be verified: {exc}",
        )
        return CanaryReport(
            mode=ExecutionMode.LIVE_FLAGSMITH,
            status=VerificationStatus.UNKNOWN,
            spec=spec,
            summary=f"Live Canary could not verify event ingestion: {exc}",
            events_generated=len(batch.events),
            events_accepted=0,
            events_rejected=0,
            expected_exposures=batch.expected_exposures,
            observed_exposures={},
            expected_conversions=batch.expected_conversions,
            observed_attributed_conversions={},
            checks=[check],
        )

    # Read warehouse connection metadata & recorded event names via GET-only FlagsmithClient.
    observed_names: list[str] = []
    warehouse_check: CheckResult
    with FlagsmithClient(
        settings.flagsmith_api_url,
        settings.flagsmith_admin_api_key,
        auth_scheme=settings.flagsmith_auth_scheme,
        timeout=settings.flagsmith_request_timeout_seconds,
        transport=mgmt_transport,
    ) as client:
        source = FlagsmithExperimentationSource(
            client, settings.flagsmith_environment_key.get_secret_value()
        )
        try:
            connections = source.list_warehouse_connections()
            if not connections:
                warehouse_check = CheckResult(
                    name="canary_warehouse_observation",
                    status=VerificationStatus.RED,
                    summary="Environment has no warehouse connection.",
                )
            else:
                conn = connections[0]
                env_key = settings.flagsmith_environment_key.get_secret_value()
                ev_payload = client.get_json(
                    f"/api/v1/environments/{env_key}/warehouse-connections/{conn.id}/events/"
                )
                if isinstance(ev_payload, dict) and isinstance(ev_payload.get("events"), list):
                    observed_names = [str(x) for x in ev_payload["events"]]
                if spec.expected_event_name in observed_names:
                    warehouse_check = CheckResult(
                        name="canary_warehouse_observation",
                        status=VerificationStatus.GREEN,
                        summary=(
                            f"Warehouse confirmed receipt of event '{spec.expected_event_name}' "
                            f"(total events received: {conn.total_events_received})."
                        ),
                    )
                else:
                    warehouse_check = CheckResult(
                        name="canary_warehouse_observation",
                        status=VerificationStatus.RED,
                        summary=(
                            f"Expected event '{spec.expected_event_name}' was not found in "
                            f"warehouse event names ({observed_names})."
                        ),
                    )
        except FlagsmithError as exc:
            warehouse_check = CheckResult(
                name="canary_warehouse_observation",
                status=VerificationStatus.UNKNOWN,
                summary=f"Could not read warehouse event names from Flagsmith: {exc}",
            )

    ingestion_status = (
        VerificationStatus.GREEN
        if accepted == len(batch.events) and rejected == 0
        else VerificationStatus.RED
    )
    ingestion_check = CheckResult(
        name="canary_event_ingestion",
        status=ingestion_status,
        summary=(
            f"Flagsmith events endpoint accepted {accepted}/{len(batch.events)} events "
            f"({rejected} rejected)."
        ),
    )
    # Without direct read-only SQL to flagsmith_exp.events, per-variant join counts remain
    # unverified from the Management API alone unless an experiment refresh runs; report honestly.
    join_check = CheckResult(
        name="canary_variant_join",
        status=VerificationStatus.YELLOW
        if warehouse_check.status is VerificationStatus.GREEN
        and ingestion_status is VerificationStatus.GREEN
        else warehouse_check.status,
        summary=(
            "Events accepted and observed in warehouse metadata; per-variant SQL join check "
            "requires read-only warehouse SQL or a dedicated Canary experiment readout."
            if warehouse_check.status is VerificationStatus.GREEN
            else "Per-variant join could not be confirmed."
        ),
        required=False,
    )

    checks = [ingestion_check, warehouse_check, join_check]
    overall = aggregate_status(c.effective_status for c in checks)
    return CanaryReport(
        mode=ExecutionMode.LIVE_FLAGSMITH,
        status=overall,
        spec=spec,
        summary=(f"Live Flagsmith Canary: {overall.value} — {warehouse_check.summary}"),
        events_generated=len(batch.events),
        events_accepted=accepted,
        events_rejected=rejected,
        expected_exposures=batch.expected_exposures,
        observed_exposures={},
        expected_conversions=batch.expected_conversions,
        observed_attributed_conversions={},
        observed_event_names=observed_names,
        checks=checks,
    )
