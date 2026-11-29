"""Service and data-adapter layer for Live Flagsmith connection, discovery, and results."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from verity.integrations.flagsmith.client import FlagsmithClient
from verity.integrations.flagsmith.errors import (
    FlagsmithAuthError,
    FlagsmithError,
    FlagsmithNotFound,
)
from verity.integrations.flagsmith.models import (
    EnvironmentInfo,
    ExperimentFeatureInfo,
    ExperimentMetricInfo,
    ExperimentSummary,
    OrganisationInfo,
    ProjectInfo,
    RedactedEnvironmentInfo,
    ResultsEnvelope,
    WarehouseConnectionInfo,
)
from verity.integrations.flagsmith.parsing import (
    parse_environments,
    parse_experiment_detail,
    parse_experiments,
    parse_organisations,
    parse_projects,
    parse_results,
    parse_warehouse_connections,
    redact_environment,
)
from verity.models import CheckResult, VerificationStatus, aggregate_status


class VariantObservedCounts(BaseModel):
    """Observed per-variant counts extracted from Flagsmith's stored results payload."""

    variant_key: str
    exposures: int
    total_metric_sum: float
    win_probability: float | None = None
    relative_lift: float | None = None


class LiveExperimentDataView(BaseModel):
    """Strict separation between experiment metadata, configuration, and statistical results."""

    experiment_id: int
    name: str
    status: str
    hypothesis: str
    started_at: datetime | None = None
    ended_at: datetime | None = None

    # Configuration & Variants
    feature_id: int | None = None
    feature_name: str | None = None
    control_value: str | None = None
    configured_variants: list[str] = Field(default_factory=list)
    metrics: list[ExperimentMetricInfo] = Field(default_factory=list)

    # Statistical Results Availability (never fabricated)
    results_accessible: bool = False
    results_unavailable_reason: str | None = None
    missing_data_source: str | None = None
    results_as_of: datetime | None = None
    results_is_final: bool = False
    srm_p_value: float | None = None
    variant_counts: list[VariantObservedCounts] = Field(default_factory=list)

    # Pre-mapped counts for Peek Guard when two variants have accessible occurrence/count data
    can_populate_peek_guard: bool = False
    mapped_control_visitors: int | None = None
    mapped_control_conversions: int | None = None
    mapped_treatment_visitors: int | None = None
    mapped_treatment_conversions: int | None = None
    mapped_reported_win_prob: float | None = None


@dataclass
class DiscoveryOutcome:
    organisations: list[OrganisationInfo]
    projects: list[ProjectInfo]
    environments: list[EnvironmentInfo]
    redacted_environments: list[RedactedEnvironmentInfo]
    limitations: list[str]


def verify_connection_and_discover(
    client: FlagsmithClient,
    environment_key: str | None,
) -> tuple[
    list[CheckResult],
    VerificationStatus,
    DiscoveryOutcome,
    list[WarehouseConnectionInfo],
    list[ExperimentSummary],
]:
    """Run real Flagsmith connection checks and discover accessible resources.

    Returns ``(checks, overall_status, discovery, warehouses, experiments)``.
    """
    checks: list[CheckResult] = []
    organisations: list[OrganisationInfo] = []
    projects: list[ProjectInfo] = []
    environments: list[EnvironmentInfo] = []
    limitations: list[str] = []
    warehouses: list[WarehouseConnectionInfo] = []
    experiments: list[ExperimentSummary] = []

    # Step 1: API reachable (/health)
    try:
        client.ping()
        checks.append(
            CheckResult(
                name="api_reachable",
                status=VerificationStatus.GREEN,
                summary="Flagsmith API responded to /health liveness probe.",
            )
        )
    except FlagsmithError as exc:
        checks.append(
            CheckResult(
                name="api_reachable",
                status=VerificationStatus.RED,
                summary=f"Flagsmith server is unreachable: {exc}",
            )
        )
        for skipped_name in (
            "authentication_accepted",
            "environment_accessible",
            "warehouse_readable",
            "experiments_readable",
        ):
            checks.append(
                CheckResult(
                    name=skipped_name,
                    status=VerificationStatus.UNKNOWN,
                    summary="Not checked because the Flagsmith API could not be reached.",
                )
            )
        empty_disc = DiscoveryOutcome([], [], [], [], [])
        return checks, VerificationStatus.RED, empty_disc, [], []

    # Step 2: Authentication accepted + Resource Discovery
    auth_ok = False
    try:
        organisations = parse_organisations(client.get_json("/api/v1/organisations/"))
        auth_ok = True
    except FlagsmithAuthError as exc:
        checks.append(
            CheckResult(
                name="authentication_accepted",
                status=VerificationStatus.RED,
                summary=f"Management API credential was rejected: {exc}",
            )
        )
    except FlagsmithError as exc:
        limitations.append(f"Organisations list could not be retrieved ({exc}).")

    if auth_ok or not checks or checks[-1].name != "authentication_accepted":
        try:
            projects = parse_projects(client.get_json("/api/v1/projects/"))
            auth_ok = True
        except FlagsmithAuthError as exc:
            if not auth_ok:
                checks.append(
                    CheckResult(
                        name="authentication_accepted",
                        status=VerificationStatus.RED,
                        summary=f"Management API credential was rejected: {exc}",
                    )
                )
        except FlagsmithError as exc:
            limitations.append(f"Projects list could not be retrieved ({exc}).")

    if auth_ok:
        checks.append(
            CheckResult(
                name="authentication_accepted",
                status=VerificationStatus.GREEN,
                summary=(
                    f"Management API credential accepted ({len(organisations)} "
                    f"organisation(s), {len(projects)} project(s) accessible)."
                ),
            )
        )
        if projects:
            seen_env_ids: set[int] = set()
            for proj in projects:
                try:
                    proj_envs = parse_environments(
                        client.get_json(f"/api/v1/environments/?project={proj.id}")
                    )
                    for env_item in proj_envs:
                        if env_item.id not in seen_env_ids:
                            seen_env_ids.add(env_item.id)
                            environments.append(env_item)
                except FlagsmithError as exc:
                    limitations.append(
                        f"Could not list environments for project '{proj.name}' ({exc}); "
                        "provide an Environment API key manually if needed."
                    )
        else:
            limitations.append(
                "No accessible projects returned; provide an Environment API key manually."
            )
    elif checks[-1].name != "authentication_accepted":
        # Neither /organisations/ nor /projects/ succeeded cleanly; try environment if provided.
        if environment_key:
            try:
                warehouses = parse_warehouse_connections(
                    client.get_json(
                        f"/api/v1/environments/{environment_key}/warehouse-connections/"
                    )
                )
                auth_ok = True
                checks.append(
                    CheckResult(
                        name="authentication_accepted",
                        status=VerificationStatus.GREEN,
                        summary=(
                            "Credential accepted for environment-scoped experimentation endpoints."
                        ),
                    )
                )
                limitations.append(
                    "Credential does not list top-level organisations/projects; "
                    "using supplied Environment API key."
                )
            except FlagsmithAuthError as exc:
                checks.append(
                    CheckResult(
                        name="authentication_accepted",
                        status=VerificationStatus.RED,
                        summary=f"Authentication rejected: {exc}",
                    )
                )
            except FlagsmithError as exc:
                checks.append(
                    CheckResult(
                        name="authentication_accepted",
                        status=VerificationStatus.UNKNOWN,
                        summary=f"Could not verify authentication: {exc}",
                    )
                )
        else:
            checks.append(
                CheckResult(
                    name="authentication_accepted",
                    status=VerificationStatus.UNKNOWN,
                    summary=(
                        "Could not verify Management API credential against "
                        "/organisations/ or /projects/."
                    ),
                )
            )

    if not auth_ok:
        for skipped_name in (
            "environment_accessible",
            "warehouse_readable",
            "experiments_readable",
        ):
            checks.append(
                CheckResult(
                    name=skipped_name,
                    status=VerificationStatus.UNKNOWN,
                    summary="Not checked because authentication did not succeed.",
                )
            )
        disc = DiscoveryOutcome(
            organisations,
            projects,
            environments,
            [redact_environment(e) for e in environments],
            limitations,
        )
        return checks, aggregate_status(c.effective_status for c in checks), disc, [], []

    # Resolve active environment key (supplied or auto-selected if exactly one environment exists).
    resolved_env_key = environment_key
    if not resolved_env_key and len(environments) == 1:
        resolved_env_key = environments[0].api_key

    if not resolved_env_key:
        checks.append(
            CheckResult(
                name="environment_accessible",
                status=VerificationStatus.YELLOW,
                summary=(
                    f"Discovered {len(environments)} accessible environment(s). "
                    "Select an environment (or enter an Environment API key) to inspect "
                    "experiments."
                ),
                required=False,
            )
        )
        checks.append(
            CheckResult(
                name="warehouse_readable",
                status=VerificationStatus.UNKNOWN,
                summary="Select an environment to check its experimentation warehouse connection.",
                required=False,
            )
        )
        checks.append(
            CheckResult(
                name="experiments_readable",
                status=VerificationStatus.UNKNOWN,
                summary="Select an environment to discover its experiments.",
                required=False,
            )
        )
        disc = DiscoveryOutcome(
            organisations,
            projects,
            environments,
            [redact_environment(e) for e in environments],
            limitations,
        )
        return checks, aggregate_status(c.effective_status for c in checks), disc, [], []

    # Step 3 & 4: Environment accessible + Warehouse configuration readable
    try:
        if not warehouses:
            warehouses = parse_warehouse_connections(
                client.get_json(f"/api/v1/environments/{resolved_env_key}/warehouse-connections/")
            )
        checks.append(
            CheckResult(
                name="environment_accessible",
                status=VerificationStatus.GREEN,
                summary=(
                    "Target Flagsmith environment is accessible with environment-admin permissions."
                ),
            )
        )
        if not warehouses:
            checks.append(
                CheckResult(
                    name="warehouse_readable",
                    status=VerificationStatus.YELLOW,
                    summary=(
                        "Warehouse endpoint is readable, but no warehouse connection "
                        "is enabled for this environment yet."
                    ),
                )
            )
        else:
            wh = warehouses[0]
            wh_status = (
                VerificationStatus.GREEN
                if wh.status == "connected"
                else VerificationStatus.RED
                if wh.status == "errored"
                else VerificationStatus.YELLOW
            )
            checks.append(
                CheckResult(
                    name="warehouse_readable",
                    status=wh_status,
                    summary=f"Warehouse '{wh.name or wh.warehouse_type}' status is '{wh.status}'.",
                    details={"warehouse_type": wh.warehouse_type, "status": wh.status},
                )
            )
    except FlagsmithNotFound:
        checks.append(
            CheckResult(
                name="environment_accessible",
                status=VerificationStatus.RED,
                summary="Environment API key was not found on this Flagsmith server (HTTP 404).",
            )
        )
        checks.append(
            CheckResult(
                name="warehouse_readable",
                status=VerificationStatus.UNKNOWN,
                summary="Skipped because the environment was not found.",
            )
        )
    except FlagsmithAuthError as exc:
        checks.append(
            CheckResult(
                name="environment_accessible",
                status=VerificationStatus.RED,
                summary=(
                    f"Access denied for this environment ({exc}). Ensure "
                    "EXPERIMENTATION_ENABLED=true and the credential has "
                    "environment-admin rights."
                ),
            )
        )
        checks.append(
            CheckResult(
                name="warehouse_readable",
                status=VerificationStatus.UNKNOWN,
                summary="Skipped because environment access was denied.",
            )
        )
    except FlagsmithError as exc:
        checks.append(
            CheckResult(
                name="environment_accessible",
                status=VerificationStatus.UNKNOWN,
                summary=f"Could not verify environment access: {exc}",
            )
        )
        checks.append(
            CheckResult(
                name="warehouse_readable",
                status=VerificationStatus.UNKNOWN,
                summary=f"Could not read warehouse connections: {exc}",
            )
        )

    # Step 5: Experiments endpoint readable
    try:
        experiments = parse_experiments(
            client.get_json(f"/api/v1/environments/{resolved_env_key}/experiments/")
        )
        checks.append(
            CheckResult(
                name="experiments_readable",
                status=VerificationStatus.GREEN,
                summary=(
                    f"Experiments endpoint is readable ({len(experiments)} experiment(s) found)."
                ),
            )
        )
    except FlagsmithError as exc:
        checks.append(
            CheckResult(
                name="experiments_readable",
                status=VerificationStatus.RED
                if isinstance(exc, (FlagsmithAuthError, FlagsmithNotFound))
                else VerificationStatus.UNKNOWN,
                summary=f"Experiments endpoint could not be read: {exc}",
            )
        )

    disc = DiscoveryOutcome(
        organisations,
        projects,
        environments,
        [redact_environment(e) for e in environments],
        limitations,
    )
    overall = aggregate_status(c.effective_status for c in checks)
    return checks, overall, disc, warehouses, experiments


def build_live_experiment_data_view(
    detail: ExperimentSummary,
    results: ResultsEnvelope | None,
    *,
    results_fetch_error: str | None = None,
) -> LiveExperimentDataView:
    """Build a separated view of metadata, configuration, and actual statistical counts.

    Never invents or substitutes mock numbers when results are missing or uncomputed.
    """
    control_val: str | None = None
    variants: list[str] = ["control"]
    if isinstance(detail.feature, ExperimentFeatureInfo):
        if detail.feature.initial_value is not None:
            control_val = str(detail.feature.initial_value)
        for opt in detail.feature.multivariate_options:
            label = opt.key or opt.string_value
            if label and label not in variants:
                variants.append(label)

    base = LiveExperimentDataView(
        experiment_id=detail.id,
        name=detail.name,
        status=detail.status,
        hypothesis=detail.hypothesis,
        started_at=detail.started_at,
        ended_at=detail.ended_at,
        feature_id=detail.feature_id,
        feature_name=detail.feature_name,
        control_value=control_val,
        configured_variants=variants,
        metrics=detail.metrics,
    )

    if results_fetch_error:
        base.results_accessible = False
        base.results_unavailable_reason = (
            f"Experiment results not accessible: {results_fetch_error}"
        )
        base.missing_data_source = "Flagsmith /experiments/<id>/results/ endpoint"
        return base

    if results is None or results.payload is None:
        base.results_accessible = False
        base.results_unavailable_reason = (
            "Experiment results not accessible: Flagsmith has not computed a results snapshot "
            "for this experiment yet (no refresh has completed or no warehouse events exist)."
        )
        base.missing_data_source = (
            "Computed Flagsmith ExperimentResults payload "
            "(or direct read-only warehouse connection)"
        )
        return base

    payload = results.payload
    raw_metrics = payload.get("metrics")
    srm_raw = payload.get("srm_p_value")
    srm_p = float(srm_raw) if isinstance(srm_raw, (int, float)) else None

    if not isinstance(raw_metrics, list) or len(raw_metrics) == 0:
        base.results_accessible = False
        base.results_as_of = results.as_of
        base.results_is_final = results.is_final
        base.srm_p_value = srm_p
        base.results_unavailable_reason = (
            "Experiment results not accessible: the stored results payload contains no metric "
            "aggregates yet."
        )
        base.missing_data_source = "Metric variant statistics in ExperimentResults.payload"
        return base

    primary: Any = raw_metrics[0]
    raw_variants = primary.get("variants") if isinstance(primary, dict) else None
    raw_inference = primary.get("inference") if isinstance(primary, dict) else None

    if not isinstance(raw_variants, dict) or len(raw_variants) == 0:
        base.results_accessible = False
        base.results_as_of = results.as_of
        base.results_is_final = results.is_final
        base.srm_p_value = srm_p
        base.results_unavailable_reason = (
            "Experiment results not accessible: zero variant exposure counts are present in the "
            "stored results snapshot."
        )
        base.missing_data_source = "Exposures in ExperimentResults.payload"
        return base

    extracted_counts: list[VariantObservedCounts] = []
    for v_key, stats_obj in raw_variants.items():
        if not isinstance(stats_obj, dict):
            continue
        n_val = stats_obj.get("n")
        sum_val = stats_obj.get("sum")
        if not isinstance(n_val, int) or not isinstance(sum_val, (int, float)):
            continue
        win_prob: float | None = None
        rel_lift: float | None = None
        if isinstance(raw_inference, dict) and isinstance(raw_inference.get(v_key), dict):
            inf_v = raw_inference[v_key]
            if isinstance(inf_v.get("chance_to_win"), (int, float)):
                win_prob = float(inf_v["chance_to_win"])
            if isinstance(inf_v.get("lift"), (int, float)):
                rel_lift = float(inf_v["lift"])
        extracted_counts.append(
            VariantObservedCounts(
                variant_key=str(v_key),
                exposures=n_val,
                total_metric_sum=float(sum_val),
                win_probability=win_prob,
                relative_lift=rel_lift,
            )
        )

    if not extracted_counts:
        base.results_accessible = False
        base.results_unavailable_reason = (
            "Experiment results not accessible: variant summary rows could not be parsed."
        )
        base.missing_data_source = "VariantStats (n, sum) in ExperimentResults.payload"
        return base

    base.results_accessible = True
    base.results_as_of = results.as_of
    base.results_is_final = results.is_final
    base.srm_p_value = srm_p
    base.variant_counts = extracted_counts

    # Map to Peek Guard binary conversion input when control + >=1 treatment have valid counts.
    ctrl = next((c for c in extracted_counts if c.variant_key == "control"), extracted_counts[0])
    treatments = [c for c in extracted_counts if c.variant_key != ctrl.variant_key]
    if treatments and ctrl.exposures > 0:
        trt = treatments[0]
        ctrl_conv = round(ctrl.total_metric_sum)
        trt_conv = round(trt.total_metric_sum)
        valid_ctrl = 0 <= ctrl_conv <= ctrl.exposures
        valid_trt = 0 <= trt_conv <= trt.exposures and trt.exposures > 0
        if valid_ctrl and valid_trt:
            base.can_populate_peek_guard = True
            base.mapped_control_visitors = ctrl.exposures
            base.mapped_control_conversions = ctrl_conv
            base.mapped_treatment_visitors = trt.exposures
            base.mapped_treatment_conversions = trt_conv
            base.mapped_reported_win_prob = trt.win_probability

    return base


def inspect_live_experiment(
    client: FlagsmithClient,
    environment_key: str,
    experiment_id: int,
) -> LiveExperimentDataView:
    """Fetch experiment detail and stored results from Flagsmith (strictly read-only GETs)."""
    base_path = f"/api/v1/environments/{environment_key}/experiments/{experiment_id}"
    detail = parse_experiment_detail(client.get_json(f"{base_path}/"))
    try:
        results_envelope = parse_results(client.get_json(f"{base_path}/results/"))
        return build_live_experiment_data_view(detail, results_envelope)
    except FlagsmithNotFound:
        return build_live_experiment_data_view(detail, None)
    except FlagsmithError as exc:
        return build_live_experiment_data_view(detail, None, results_fetch_error=str(exc))
