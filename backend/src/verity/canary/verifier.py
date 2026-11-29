"""Verification and root-cause diagnosis for Ground-Truth Canary (Mode 1 & Mode 2)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

import httpx
from pydantic import SecretStr

from verity.canary.generator import (
    EXPOSURE_EVENT_NAME,
    GeneratedCanaryBatch,
    generate_canary_batch,
)
from verity.canary.models import (
    CanaryDiscrepancy,
    CanaryReport,
    CanarySpec,
    ExecutionMode,
    SyntheticEvent,
)
from verity.config import Settings
from verity.integrations.flagsmith.client import FlagsmithClient
from verity.integrations.flagsmith.discovery import LiveExperimentDataView
from verity.integrations.flagsmith.errors import FlagsmithError
from verity.integrations.flagsmith.models import WarehouseConnectionInfo
from verity.integrations.flagsmith.parsing import is_production_like_name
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


def _event_counts_by_name(events: Sequence[SyntheticEvent]) -> dict[str, int]:
    counts = Counter(ev.event for ev in events)
    return dict(sorted(counts.items()))


def emulate_flagsmith_pipeline(
    batch: GeneratedCanaryBatch,
) -> ObservedTelemetry:
    """Apply Flagsmith's verified ingestion and per-identity exposure->conversion join rules.

    Mirrors the rules in Flagsmith's `sdk_events.py` and `results_query.py`:
    - `$flag_exposure` requires a non-empty `identifier`, matching `feature_name`, and a non-empty
      variation key in `value`. Identities served multiple distinct variants are quarantined.
    - Conversion events must match `spec.expected_event_name` **case-sensitively** and carry the
      same `identifier` as an enrolled exposure occurring at or before the conversion timestamp.
    """
    spec = batch.spec
    valid_variants = {spec.control_key, spec.treatment_key}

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
                summary=(
                    f"Expected {total_exp_exp} attributed exposures, observed {total_obs_exp}."
                ),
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
        writes_synthetic_events=False,
        attribution_verified=(status is VerificationStatus.GREEN),
        events_generated=len(batch.events),
        events_accepted=observed.accepted,
        events_rejected=observed.rejected,
        emitted_event_counts=_event_counts_by_name(batch.events),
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

    NOTE: This is an explicit SDK telemetry write operation to the target environment's
    warehouse; feature flag configurations are never created, modified, or toggled.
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
    environment_name: str | None = None,
    ingest_transport: httpx.BaseTransport | None = None,
    mgmt_transport: httpx.BaseTransport | None = None,
) -> CanaryReport:
    """Mode 1: Submit deterministic synthetic telemetry to a non-production Flagsmith environment.

    Never claims ``GREEN`` unless variant-level exposure and conversion attribution are actually
    observed. When only HTTP ingestion and warehouse event names can be confirmed via the
    Management API, reports ``YELLOW`` ("Event ingestion verified; variant-level attribution
    not verified.").
    """
    batch = generate_canary_batch(spec)
    emitted_counts = _event_counts_by_name(batch.events)

    if environment_name and is_production_like_name(environment_name):
        raise ValueError(
            f"Refusing to send synthetic Canary events to production-like environment "
            f"'{environment_name}'."
        )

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
            target_environment_name=environment_name,
            writes_synthetic_events=False,
            attribution_verified=False,
            events_generated=len(batch.events),
            events_accepted=0,
            events_rejected=0,
            emitted_event_counts=emitted_counts,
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
            target_environment_name=environment_name,
            writes_synthetic_events=True,
            attribution_verified=False,
            events_generated=len(batch.events),
            events_accepted=0,
            events_rejected=0,
            emitted_event_counts=emitted_counts,
            expected_exposures=batch.expected_exposures,
            observed_exposures={},
            expected_conversions=batch.expected_conversions,
            observed_attributed_conversions={},
            checks=[check],
        )

    observed_names: list[str] = []
    discrepancies: list[CanaryDiscrepancy] = []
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

                has_exp = EXPOSURE_EVENT_NAME in observed_names
                has_conv = spec.expected_event_name in observed_names
                near_misses = [
                    n
                    for n in observed_names
                    if n != EXPOSURE_EVENT_NAME
                    and n.lower() == spec.expected_event_name.lower()
                    and n != spec.expected_event_name
                ]
                if has_exp and has_conv:
                    warehouse_check = CheckResult(
                        name="canary_warehouse_observation",
                        status=VerificationStatus.GREEN,
                        summary=(
                            f"Warehouse confirmed receipt of '{EXPOSURE_EVENT_NAME}' and "
                            f"'{spec.expected_event_name}' "
                            f"(total events received: {conn.total_events_received})."
                        ),
                    )
                else:
                    if near_misses and not has_conv:
                        discrepancies.append(
                            CanaryDiscrepancy(
                                category="event_name_mismatch",
                                expected=spec.expected_event_name,
                                observed=near_misses[0],
                                likely_cause=(
                                    f"Case-sensitive event name mismatch in warehouse: "
                                    f"observed '{near_misses[0]}', expected "
                                    f"'{spec.expected_event_name}'."
                                ),
                            )
                        )
                    missing_ev = [
                        n
                        for n, present in (
                            (EXPOSURE_EVENT_NAME, has_exp),
                            (spec.expected_event_name, has_conv),
                        )
                        if not present
                    ]
                    warehouse_check = CheckResult(
                        name="canary_warehouse_observation",
                        status=VerificationStatus.RED,
                        summary=(
                            f"Expected event(s) {missing_ev} not found in warehouse "
                            f"event names ({observed_names})."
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
    if ingestion_status is VerificationStatus.RED:
        discrepancies.append(
            CanaryDiscrepancy(
                category="ingestion_rejection",
                expected=f"{len(batch.events)} accepted, 0 rejected",
                observed=f"{accepted} accepted, {rejected} rejected",
                likely_cause="Flagsmith events endpoint rejected one or more synthetic events.",
            )
        )

    ingestion_check = CheckResult(
        name="canary_event_ingestion",
        status=ingestion_status,
        summary=(
            f"Flagsmith events endpoint accepted {accepted}/{len(batch.events)} events "
            f"({rejected} rejected)."
        ),
        details={
            "exposure_events_sent": str(emitted_counts.get(EXPOSURE_EVENT_NAME, 0)),
            "conversion_events_sent": str(
                emitted_counts.get(batch.emitted_conversion_event_name, 0)
            ),
            "conversion_event_name": batch.emitted_conversion_event_name,
        },
    )

    # STRICT REQUIRED ATTRIBUTION CHECKS (never optional, never assumed GREEN without evidence)
    both_upstream_green = (
        ingestion_status is VerificationStatus.GREEN
        and warehouse_check.status is VerificationStatus.GREEN
    )
    attr_status = VerificationStatus.YELLOW if both_upstream_green else VerificationStatus.UNKNOWN
    attr_reason = (
        "Event ingestion verified; variant-level attribution not verified "
        "(Flagsmith Management API exposes distinct warehouse event names, not per-identity "
        "SQL exposure-to-conversion joins)."
        if both_upstream_green
        else "Variant-level attribution could not be checked because ingestion or warehouse "
        "event observation did not pass."
    )

    exposure_attr_check = CheckResult(
        name="canary_exposures_attributed",
        status=attr_status,
        required=True,
        summary=attr_reason,
    )
    conversion_attr_check = CheckResult(
        name="canary_conversions_attributed",
        status=attr_status,
        required=True,
        summary=attr_reason,
    )

    checks = [
        ingestion_check,
        warehouse_check,
        exposure_attr_check,
        conversion_attr_check,
    ]
    overall = aggregate_status(c.effective_status for c in checks)

    if both_upstream_green:
        summary_msg = "Event ingestion verified; variant-level attribution not verified."
    elif overall is VerificationStatus.RED:
        summary_msg = f"Live Canary failed: {warehouse_check.summary}"
    else:
        summary_msg = f"Live Canary unverified ({overall.value}): {warehouse_check.summary}"

    limitations = [
        "Synthetic Canary submits test events to /api/v1/events/ in the selected non-production "
        "environment; it does not inspect your application's own SDK code path.",
        "Flagsmith's REST Management API exposes distinct warehouse event names rather than "
        "raw per-identity SQL rows, so variant-level attribution remains YELLOW until verified "
        "via computed experiment results (Mode 2) or direct warehouse SQL.",
    ]

    return CanaryReport(
        mode=ExecutionMode.LIVE_FLAGSMITH,
        status=overall,
        spec=spec,
        summary=summary_msg,
        target_environment_name=environment_name,
        writes_synthetic_events=True,
        attribution_verified=False,
        events_generated=len(batch.events),
        events_accepted=accepted,
        events_rejected=rejected,
        emitted_event_counts=emitted_counts,
        expected_exposures=batch.expected_exposures,
        observed_exposures={},
        expected_conversions=batch.expected_conversions,
        observed_attributed_conversions={},
        observed_event_names=observed_names,
        discrepancies=discrepancies,
        limitations=limitations,
        checks=checks,
    )


def inspect_real_experiment_evidence(
    exp_view: LiveExperimentDataView,
    warehouses: Sequence[WarehouseConnectionInfo],
    *,
    environment_name: str | None = None,
) -> CanaryReport:
    """Mode 2: Read-only inspection of actual Flagsmith experiment & warehouse evidence.

    Never sends synthetic events. Evaluates real warehouse status, multivariate variation keys,
    distinct warehouse event names, quarantined multi-variant exposures, and observed per-variant
    exposure/conversion rows from Flagsmith's computed results.
    """
    selected_metric = exp_view.selected_metric
    expected_ev = (
        selected_metric.event_name
        if selected_metric and selected_metric.event_name
        else "unknown_metric_event"
    )
    non_ctrl = [v for v in exp_view.configured_variants if v != "control"]
    trt_key = exp_view.selected_treatment_key or (non_ctrl[0] if non_ctrl else "treatment")

    spec = CanarySpec(
        experiment_name=exp_view.name,
        feature_name=exp_view.feature_name or f"feature_{exp_view.feature_id or 0}",
        expected_event_name=expected_ev,
        control_key="control",
        treatment_key=trt_key if trt_key != "control" else "treatment",
        exposures_per_variant=10,
    )

    checks: list[CheckResult] = []
    discrepancies: list[CanaryDiscrepancy] = []
    limitations: list[str] = [
        "Observational inspection of real Flagsmith experiment data (read-only; zero synthetic "
        "events sent). Confirms whether live exposures and metric events arrived and joined per "
        "variant, not exact recall against a known synthetic ground-truth batch."
    ]

    # Check 1: Warehouse connection active
    if not warehouses:
        checks.append(
            CheckResult(
                name="canary_warehouse_observation",
                status=VerificationStatus.RED,
                summary="Environment has no active warehouse connection configured in Flagsmith.",
            )
        )
    else:
        wh = warehouses[0]
        if wh.status == "connected":
            checks.append(
                CheckResult(
                    name="canary_warehouse_observation",
                    status=VerificationStatus.GREEN,
                    summary=(
                        f"Warehouse '{wh.name or wh.warehouse_type}' is connected "
                        f"(total events received: {wh.total_events_received})."
                    ),
                )
            )
        elif wh.status == "errored":
            checks.append(
                CheckResult(
                    name="canary_warehouse_observation",
                    status=VerificationStatus.RED,
                    summary=f"Warehouse '{wh.name or wh.warehouse_type}' is in 'errored' state.",
                )
            )
        else:
            checks.append(
                CheckResult(
                    name="canary_warehouse_observation",
                    status=VerificationStatus.YELLOW,
                    summary=(
                        f"Warehouse '{wh.name or wh.warehouse_type}' status is '{wh.status}'."
                    ),
                )
            )

    # Check 2: Multivariate variation keys configured
    if exp_view.unkeyed_multivariate_options > 0:
        discrepancies.append(
            CanaryDiscrepancy(
                category="unkeyed_variants",
                expected="All multivariate options have an explicit variation 'key'",
                observed=f"{exp_view.unkeyed_multivariate_options} option(s) have key=null",
                likely_cause=(
                    "Multivariate option(s) lack a variation key; Flagsmith cannot attribute "
                    "their exposures or run valid SRM checks."
                ),
            )
        )
        checks.append(
            CheckResult(
                name="canary_variant_keys_configured",
                status=VerificationStatus.RED,
                summary=(
                    f"{exp_view.unkeyed_multivariate_options} multivariate option(s) on feature "
                    f"'{exp_view.feature_name}' lack a variation key."
                ),
            )
        )
    else:
        checks.append(
            CheckResult(
                name="canary_variant_keys_configured",
                status=VerificationStatus.GREEN,
                summary=(
                    f"Feature '{exp_view.feature_name or exp_view.feature_id}' defines explicit "
                    f"variant keys: {', '.join(exp_view.configured_variants)}."
                ),
            )
        )

    # Check 3: Event name alignment in warehouse (if warehouse distinct events & metric event known)
    obs_names = list(exp_view.warehouse_distinct_events)
    if selected_metric is None or selected_metric.event_name is None:
        checks.append(
            CheckResult(
                name="canary_event_name_alignment",
                status=VerificationStatus.UNKNOWN,
                summary=(
                    "Metric target event name could not be resolved from "
                    "/experiment-metrics/; event-name casing alignment could not be checked."
                ),
            )
        )
    elif not obs_names:
        checks.append(
            CheckResult(
                name="canary_event_name_alignment",
                status=(
                    VerificationStatus.YELLOW
                    if exp_view.results_accessible
                    else VerificationStatus.UNKNOWN
                ),
                summary=(
                    "Distinct warehouse event list is empty or unsupported for this warehouse "
                    "type; could not inspect raw event-name casing directly."
                ),
            )
        )
    else:
        target_ev = selected_metric.event_name
        has_exp_ev = EXPOSURE_EVENT_NAME in obs_names
        has_target_ev = target_ev in obs_names
        near_misses = [
            n
            for n in obs_names
            if n != EXPOSURE_EVENT_NAME and n.lower() == target_ev.lower() and n != target_ev
        ]
        if has_exp_ev and has_target_ev:
            checks.append(
                CheckResult(
                    name="canary_event_name_alignment",
                    status=VerificationStatus.GREEN,
                    summary=(
                        f"Warehouse contains both '{EXPOSURE_EVENT_NAME}' and exact metric "
                        f"event '{target_ev}'."
                    ),
                )
            )
        elif near_misses and not has_target_ev:
            discrepancies.append(
                CanaryDiscrepancy(
                    category="event_name_mismatch",
                    expected=target_ev,
                    observed=near_misses[0],
                    likely_cause=(
                        f"Case-sensitive event mismatch in live warehouse: observed "
                        f"'{near_misses[0]}' while metric '{selected_metric.metric_name}' "
                        f"expects '{target_ev}'."
                    ),
                )
            )
            checks.append(
                CheckResult(
                    name="canary_event_name_alignment",
                    status=VerificationStatus.RED,
                    summary=(
                        f"Warehouse recorded '{near_misses[0]}', which does not match metric "
                        f"event '{target_ev}' case-sensitively."
                    ),
                )
            )
        else:
            checks.append(
                CheckResult(
                    name="canary_event_name_alignment",
                    status=VerificationStatus.YELLOW,
                    summary=(
                        f"Expected '{EXPOSURE_EVENT_NAME}' and '{target_ev}' in warehouse; "
                        f"currently observed: {obs_names}."
                    ),
                )
            )

    # Check 4: Observed per-variant exposures & quarantine rate
    obs_exposures: dict[str, int] = {}
    if selected_metric and exp_view.results_accessible:
        for row in selected_metric.variants:
            if row.has_source_stats and row.exposures_n is not None:
                obs_exposures[row.variant_key] = row.exposures_n
    elif exp_view.exposures_by_variant:
        obs_exposures.update(exp_view.exposures_by_variant)

    if not obs_exposures:
        checks.append(
            CheckResult(
                name="canary_exposures_attributed",
                status=VerificationStatus.UNKNOWN,
                summary=(
                    "No computed variant exposure counts are available in Flagsmith yet "
                    "(trigger exposures/results refresh in Flagsmith)."
                ),
            )
        )
    else:
        missing_vars = [v for v in exp_view.configured_variants if obs_exposures.get(v, 0) <= 0]
        quarantined = exp_view.excluded_quarantined_identities
        total_exp = sum(obs_exposures.values())
        if quarantined is not None and quarantined > 0 and total_exp > 0:
            q_share = quarantined / (total_exp + quarantined)
            discrepancies.append(
                CanaryDiscrepancy(
                    category="quarantined_identities",
                    expected="0 multi-variant quarantined identities",
                    observed=f"{quarantined} quarantined identities ({q_share * 100:.1f}%)",
                    likely_cause=(
                        "Identities received multiple distinct variant values during the "
                        "experiment window and were quarantined by Flagsmith."
                    ),
                )
            )
            checks.append(
                CheckResult(
                    name="canary_exposures_attributed",
                    status=(
                        VerificationStatus.RED if q_share >= 0.05 else VerificationStatus.YELLOW
                    ),
                    summary=(
                        f"Observed {obs_exposures}, with {quarantined} multi-variant "
                        f"identities quarantined ({q_share * 100:.1f}%)."
                    ),
                )
            )
        elif missing_vars:
            checks.append(
                CheckResult(
                    name="canary_exposures_attributed",
                    status=VerificationStatus.YELLOW,
                    summary=(
                        f"Variant(s) {missing_vars} have 0 observed exposures in Flagsmith "
                        f"(observed: {obs_exposures})."
                    ),
                )
            )
        elif quarantined is None:
            checks.append(
                CheckResult(
                    name="canary_exposures_attributed",
                    status=VerificationStatus.YELLOW,
                    summary=(
                        f"Exposures observed across all configured variants ({obs_exposures}), "
                        "but Flagsmith's /exposures/ quarantine count has not been refreshed yet."
                    ),
                )
            )
        else:
            checks.append(
                CheckResult(
                    name="canary_exposures_attributed",
                    status=VerificationStatus.GREEN,
                    summary=(
                        f"Exposures observed across all configured variants ({obs_exposures}) "
                        "with 0 quarantined multi-variant identities."
                    ),
                )
            )

    # Check 5: Post-exposure metric / conversion join evidence
    obs_conversions: dict[str, int] = {}
    if not exp_view.results_accessible or selected_metric is None:
        checks.append(
            CheckResult(
                name="canary_conversions_attributed",
                status=VerificationStatus.UNKNOWN,
                summary=(
                    "Cannot verify post-exposure conversion joins because Flagsmith experiment "
                    "results are not accessible yet."
                ),
            )
        )
    else:
        raw_sums = {
            r.variant_key: r.raw_metric_sum
            for r in selected_metric.variants
            if r.has_source_stats and r.raw_metric_sum is not None
        }
        for r in selected_metric.variants:
            if r.conversion_count is not None:
                obs_conversions[r.variant_key] = r.conversion_count

        total_joined_sum = sum(raw_sums.values())
        if total_joined_sum <= 0:
            ev_seen = (
                selected_metric.event_name is not None and selected_metric.event_name in obs_names
            )
            if ev_seen:
                discrepancies.append(
                    CanaryDiscrepancy(
                        category="identity_join_mismatch",
                        expected=(
                            f"> 0 post-exposure '{selected_metric.event_name}' events joined "
                            "to exposed identities"
                        ),
                        observed="0 joined across all variants despite event existing in warehouse",
                        likely_cause=(
                            "Warehouse contains the metric event, yet 0 post-exposure events "
                            "joined to enrolled identities (check SDK identifier consistency "
                            "or timestamps relative to experiment started_at)."
                        ),
                    )
                )
            checks.append(
                CheckResult(
                    name="canary_conversions_attributed",
                    status=VerificationStatus.YELLOW,
                    summary=(
                        f"Zero post-exposure values joined for metric "
                        f"'{selected_metric.metric_name}' across variants ({raw_sums})."
                    ),
                )
            )
        else:
            checks.append(
                CheckResult(
                    name="canary_conversions_attributed",
                    status=VerificationStatus.GREEN,
                    summary=(
                        f"Flagsmith joined positive post-exposure '{selected_metric.metric_name}' "
                        f"({selected_metric.aggregation}) totals to enrolled variants ({raw_sums})."
                    ),
                )
            )

    overall = aggregate_status(c.effective_status for c in checks)
    attr_verified = any(
        c.name == "canary_exposures_attributed" and c.status is VerificationStatus.GREEN
        for c in checks
    ) and any(
        c.name == "canary_conversions_attributed" and c.status is VerificationStatus.GREEN
        for c in checks
    )
    summary = f"Real experiment evidence inspection ({overall.value}): " + (
        "Exposures, warehouse event names, and post-exposure metric joins observed across "
        "configured variants."
        if overall is VerificationStatus.GREEN
        else discrepancies[0].likely_cause
        if discrepancies
        else "Partial or uncomputed live telemetry evidence; review checks below."
    )

    return CanaryReport(
        mode=ExecutionMode.OBSERVATIONAL_EVIDENCE,
        status=overall,
        spec=spec,
        summary=summary,
        target_environment_name=environment_name,
        writes_synthetic_events=False,
        attribution_verified=attr_verified,
        events_generated=0,
        events_accepted=0,
        events_rejected=0,
        expected_exposures={},
        observed_exposures=obs_exposures,
        expected_conversions={},
        observed_attributed_conversions=obs_conversions,
        observed_event_names=obs_names,
        discrepancies=discrepancies,
        limitations=limitations,
        checks=checks,
    )
