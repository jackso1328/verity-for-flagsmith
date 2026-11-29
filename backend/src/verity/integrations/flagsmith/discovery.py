"""Service and data-adapter layer for Live Flagsmith connection, discovery, and results."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from verity.integrations.flagsmith.client import FlagsmithClient
from verity.integrations.flagsmith.errors import (
    FlagsmithAuthError,
    FlagsmithError,
    FlagsmithNotFound,
)
from verity.integrations.flagsmith.models import (
    DataProvenance,
    EnvironmentInfo,
    EnvironmentMetricDefinition,
    ExperimentFeatureInfo,
    ExperimentMetricInfo,
    ExperimentSummary,
    ExposuresEnvelope,
    OrganisationInfo,
    ProjectInfo,
    RedactedEnvironmentInfo,
    ResultsEnvelope,
    WarehouseConnectionInfo,
)
from verity.integrations.flagsmith.parsing import (
    parse_environment_metrics,
    parse_environments,
    parse_experiment_detail,
    parse_experiments,
    parse_exposures,
    parse_organisations,
    parse_projects,
    parse_results,
    parse_warehouse_connections,
    redact_environment,
)
from verity.models import CheckResult, VerificationStatus, aggregate_status

MetricCompatibilityStatus = Literal[
    "compatible",
    "unsupported_aggregation",
    "missing_definition",
    "missing_variant_results",
    "invalid_counts",
]


class VariantObservedCounts(BaseModel):
    """Summary per-variant counts for backward-compatible overview tables."""

    variant_key: str
    exposures: int
    total_metric_sum: float
    win_probability: float | None = None
    relative_lift: float | None = None


class LiveVariantResultRow(BaseModel):
    """Per-variant row preserving original Flagsmith values and explicit provenance.

    Missing variants remain ``None`` (``has_source_stats=False``); they are never coerced to 0
    unless Flagsmith explicitly returned ``n=0`` for that variant.
    """

    variant_key: str
    is_control: bool = False
    configured_allocation_pct: float | None = None
    has_source_stats: bool = False
    exposures_n: int | None = None
    raw_metric_sum: float | None = None
    raw_sum_squares: float | None = None
    mean_value: float | None = None
    conversion_count: int | None = None
    conversion_rate: float | None = None
    bayesian_chance_to_win: float | None = None
    bayesian_lift: float | None = None
    bayesian_ci_low: float | None = None
    bayesian_ci_high: float | None = None
    provenance: DataProvenance = DataProvenance.UNAVAILABLE


class LiveMetricAnalysisView(BaseModel):
    """Validated interpretation of one attached Flagsmith experiment metric."""

    metric_id: int
    metric_name: str
    aggregation: str
    direction: str = ""
    expected_direction: str = ""
    event_name: str | None = None
    event_name_provenance: DataProvenance = DataProvenance.UNAVAILABLE
    results_present: bool = False
    peek_guard_compatible: bool = False
    compatibility_status: MetricCompatibilityStatus = "missing_variant_results"
    compatibility_explanation: str = ""
    transformation_note: str | None = None
    variants: list[LiveVariantResultRow] = Field(default_factory=list)
    selected_control_key: str = "control"
    selected_treatment_key: str | None = None
    expected_treatment_traffic_share: float | None = None
    traffic_share_provenance: DataProvenance = DataProvenance.UNAVAILABLE
    lower_is_better: bool = False
    mapped_control_visitors: int | None = None
    mapped_control_conversions: int | None = None
    mapped_treatment_visitors: int | None = None
    mapped_treatment_conversions: int | None = None
    mapped_bayesian_win_prob: float | None = None


class LiveExperimentDataView(BaseModel):
    """Strict separation between experiment metadata, configuration, and statistical results."""

    experiment_id: int
    name: str
    status: str
    hypothesis: str
    started_at: datetime | None = None
    ended_at: datetime | None = None

    # Configuration & Variants (Retrieved from Flagsmith API)
    feature_id: int | None = None
    feature_name: str | None = None
    control_value: str | None = None
    configured_variants: list[str] = Field(default_factory=list)
    unkeyed_multivariate_options: int = 0
    variant_allocations_pct: dict[str, float] = Field(default_factory=dict)
    rollout_enabled: bool | None = None
    rollout_percentage: float | None = None
    metrics: list[ExperimentMetricInfo] = Field(default_factory=list)

    # Exposures & Warehouse Metadata
    exposures_accessible: bool = False
    exposures_as_of: datetime | None = None
    excluded_quarantined_identities: int | None = None
    exposures_by_variant: dict[str, int] = Field(default_factory=dict)
    warehouse_distinct_events: list[str] = Field(default_factory=list)

    # Statistical Results Availability (never fabricated)
    results_accessible: bool = False
    results_unavailable_reason: str | None = None
    missing_data_source: str | None = None
    results_as_of: datetime | None = None
    results_is_final: bool = False
    srm_p_value: float | None = None
    srm_provenance: DataProvenance = DataProvenance.UNAVAILABLE

    # Per-metric validated views and active selection
    metric_views: list[LiveMetricAnalysisView] = Field(default_factory=list)
    selected_metric_id: int | None = None
    selected_metric: LiveMetricAnalysisView | None = None
    selected_treatment_key: str | None = None
    variant_counts: list[VariantObservedCounts] = Field(default_factory=list)

    # Pre-mapped counts ONLY when selected metric is validated occurrence & has real data
    can_populate_peek_guard: bool = False
    mapped_control_visitors: int | None = None
    mapped_control_conversions: int | None = None
    mapped_treatment_visitors: int | None = None
    mapped_treatment_conversions: int | None = None
    mapped_reported_win_prob: float | None = None
    expected_treatment_traffic_share: float | None = None

    # Explicit source provenance map for UI & auditability
    provenance_summary: dict[str, DataProvenance] = Field(default_factory=dict)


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
    """Run real Flagsmith connection checks and discover accessible resources."""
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

    # Step 2: Authentication accepted + Paginated Resource Discovery
    auth_ok = False
    try:
        org_items = client.get_paginated_list("/api/v1/organisations/", what="organisations")
        organisations = parse_organisations(org_items)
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
            proj_items = client.get_paginated_list("/api/v1/projects/", what="projects")
            projects = parse_projects(proj_items)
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
                    env_items = client.get_paginated_list(
                        "/api/v1/environments/",
                        params={"project": proj.id},
                        what="environments",
                    )
                    proj_envs = parse_environments(env_items)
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
        if environment_key:
            try:
                wh_items = client.get_paginated_list(
                    f"/api/v1/environments/{environment_key}/warehouse-connections/",
                    what="warehouse connections",
                )
                warehouses = parse_warehouse_connections(wh_items)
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
            wh_items = client.get_paginated_list(
                f"/api/v1/environments/{resolved_env_key}/warehouse-connections/",
                what="warehouse connections",
            )
            warehouses = parse_warehouse_connections(wh_items)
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

    # Step 5: Experiments endpoint readable (paginated)
    try:
        exp_items = client.get_paginated_list(
            f"/api/v1/environments/{resolved_env_key}/experiments/",
            what="experiments",
        )
        experiments = parse_experiments(exp_items)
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


def _extract_variant_allocations(
    detail: ExperimentSummary,
) -> tuple[list[str], int, dict[str, float]]:
    """Extract configured variant keys, unkeyed option count, and allocation percentages."""
    variants: list[str] = ["control"]
    unkeyed = 0
    option_key_by_id: dict[int, str] = {}
    default_allocs: dict[str, float] = {}

    if isinstance(detail.feature, ExperimentFeatureInfo):
        for opt in detail.feature.multivariate_options:
            if opt.key and opt.key.strip():
                v_key = opt.key.strip()
                if v_key not in variants:
                    variants.append(v_key)
                if opt.id is not None:
                    option_key_by_id[opt.id] = v_key
                if opt.default_percentage_allocation is not None:
                    default_allocs[v_key] = float(opt.default_percentage_allocation)
            else:
                unkeyed += 1

    allocs_pct: dict[str, float] = {}
    if (
        detail.experiment_rollout is not None
        and detail.experiment_rollout.multivariate_feature_state_values
    ):
        total_mv = 0.0
        for mv in detail.experiment_rollout.multivariate_feature_state_values:
            mapped_key = option_key_by_id.get(mv.multivariate_feature_option)
            if mapped_key is not None:
                pct = float(mv.percentage_allocation)
                allocs_pct[mapped_key] = pct
                total_mv += pct
        if 0.0 <= total_mv <= 100.0:
            allocs_pct["control"] = round(100.0 - total_mv, 6)
    elif default_allocs:
        total_def = sum(default_allocs.values())
        if 0.0 < total_def <= 100.0:
            allocs_pct.update(default_allocs)
            allocs_pct["control"] = round(100.0 - total_def, 6)

    return variants, unkeyed, allocs_pct


def _is_valid_integer_float(val: float) -> bool:
    return math.isfinite(val) and abs(val - round(val)) <= 1e-6


def _build_single_metric_view(
    em: ExperimentMetricInfo,
    env_defs_by_id: dict[int, EnvironmentMetricDefinition],
    raw_metric_results_by_id: dict[int, dict[str, Any]],
    configured_variants: list[str],
    allocations_pct: dict[str, float],
    preferred_treatment_key: str | None,
) -> LiveMetricAnalysisView:
    """Validate one experiment metric and map its variant rows without inventing values."""
    m_id = em.metric if em.metric is not None else (em.id or 0)
    env_def = env_defs_by_id.get(m_id)
    agg = (em.aggregation or (env_def.aggregation if env_def else "")).strip().lower()
    direction = (em.direction or (env_def.direction if env_def else "")).strip().lower()
    exp_dir = (em.expected_direction or "").strip().lower()
    m_name = em.metric_name or (env_def.name if env_def else "") or f"Metric #{m_id}"
    ev_name = env_def.event_name if env_def else None
    ev_prov = DataProvenance.FLAGSMITH_API if ev_name is not None else DataProvenance.UNAVAILABLE
    lower_is_better = direction == "down" or exp_dir in ("decrease", "not_increase")

    raw_res = raw_metric_results_by_id.get(m_id)
    raw_variants = (
        raw_res.get("variants")
        if isinstance(raw_res, dict) and isinstance(raw_res.get("variants"), dict)
        else None
    )
    raw_inference = (
        raw_res.get("inference")
        if isinstance(raw_res, dict) and isinstance(raw_res.get("inference"), dict)
        else None
    )

    # Preserve order: configured variants first, plus any unexpected keys returned in results.
    ordered_keys = list(configured_variants)
    if raw_variants is not None:
        for k in raw_variants:
            ks = str(k)
            if ks not in ordered_keys:
                ordered_keys.append(ks)

    rows: list[LiveVariantResultRow] = []
    for v_key in ordered_keys:
        alloc = allocations_pct.get(v_key)
        stats_obj = raw_variants.get(v_key) if raw_variants is not None else None
        if not isinstance(stats_obj, dict):
            rows.append(
                LiveVariantResultRow(
                    variant_key=v_key,
                    is_control=(v_key == "control"),
                    configured_allocation_pct=alloc,
                    has_source_stats=False,
                    provenance=DataProvenance.UNAVAILABLE,
                )
            )
            continue

        n_raw = stats_obj.get("n")
        sum_raw = stats_obj.get("sum")
        ss_raw = stats_obj.get("sum_squares")
        if (
            isinstance(n_raw, bool)
            or not isinstance(n_raw, int)
            or n_raw < 0
            or isinstance(sum_raw, bool)
            or not isinstance(sum_raw, (int, float))
            or not math.isfinite(float(sum_raw))
        ):
            rows.append(
                LiveVariantResultRow(
                    variant_key=v_key,
                    is_control=(v_key == "control"),
                    configured_allocation_pct=alloc,
                    has_source_stats=False,
                    provenance=DataProvenance.UNAVAILABLE,
                )
            )
            continue

        sum_f = float(sum_raw)
        ss_f = (
            float(ss_raw)
            if isinstance(ss_raw, (int, float))
            and not isinstance(ss_raw, bool)
            and math.isfinite(float(ss_raw))
            else None
        )
        mean_val = (sum_f / n_raw) if n_raw > 0 else None

        conv_count: int | None = None
        conv_rate: float | None = None
        if agg == "occurrence" and _is_valid_integer_float(sum_f):
            candidate = round(sum_f)
            if 0 <= candidate <= n_raw:
                conv_count = candidate
                conv_rate = (candidate / n_raw) if n_raw > 0 else None

        win_p: float | None = None
        lift_v: float | None = None
        ci_lo: float | None = None
        ci_hi: float | None = None
        if raw_inference is not None and isinstance(raw_inference.get(v_key), dict):
            inf_v = raw_inference[v_key]
            for attr_key, target in (
                ("chance_to_win", "win"),
                ("lift", "lift"),
                ("ci_low", "lo"),
                ("ci_high", "hi"),
            ):
                val = inf_v.get(attr_key)
                if (
                    isinstance(val, (int, float))
                    and not isinstance(val, bool)
                    and math.isfinite(float(val))
                ):
                    if target == "win":
                        win_p = float(val)
                    elif target == "lift":
                        lift_v = float(val)
                    elif target == "lo":
                        ci_lo = float(val)
                    elif target == "hi":
                        ci_hi = float(val)

        rows.append(
            LiveVariantResultRow(
                variant_key=v_key,
                is_control=(v_key == "control"),
                configured_allocation_pct=alloc,
                has_source_stats=True,
                exposures_n=n_raw,
                raw_metric_sum=sum_f,
                raw_sum_squares=ss_f,
                mean_value=mean_val,
                conversion_count=conv_count,
                conversion_rate=conv_rate,
                bayesian_chance_to_win=win_p,
                bayesian_lift=lift_v,
                bayesian_ci_low=ci_lo,
                bayesian_ci_high=ci_hi,
                provenance=DataProvenance.FLAGSMITH_API,
            )
        )

    view = LiveMetricAnalysisView(
        metric_id=m_id,
        metric_name=m_name,
        aggregation=agg or "unknown",
        direction=direction,
        expected_direction=exp_dir,
        event_name=ev_name,
        event_name_provenance=ev_prov,
        results_present=(raw_variants is not None),
        variants=rows,
        lower_is_better=lower_is_better,
    )

    # Step 1: Validate metric definition / aggregation compatibility BEFORE looking at counts.
    if not agg:
        view.peek_guard_compatible = False
        view.compatibility_status = "missing_definition"
        view.compatibility_explanation = (
            f"Metric '{m_name}' has no aggregation type reported by Flagsmith; "
            "Verity refuses to guess whether 'sum' represents binary conversions."
        )
        return view

    if agg != "occurrence":
        view.peek_guard_compatible = False
        view.compatibility_status = "unsupported_aggregation"
        agg_desc = {
            "sum": "continuous/numeric value total (e.g. revenue)",
            "mean": "per-identity numeric average",
            "count": "total event count per identity (multiple events per visitor allowed)",
        }.get(agg, f"'{agg}' aggregation")
        view.compatibility_explanation = (
            f"Unsupported by Peek Guard two-proportion analysis: metric '{m_name}' uses "
            f"'{agg}' aggregation ({agg_desc}). Peek Guard's binomial z-test requires an "
            "'occurrence' metric where each exposed visitor converts 0 or 1 time."
        )
        return view

    # Step 2: Resolve control and selected treatment variant rows.
    ctrl_row = next((r for r in rows if r.variant_key == "control"), None)
    non_ctrl_rows = [r for r in rows if r.variant_key != "control"]
    chosen_trt: LiveVariantResultRow | None = None
    if preferred_treatment_key:
        chosen_trt = next(
            (r for r in non_ctrl_rows if r.variant_key == preferred_treatment_key),
            None,
        )
    if chosen_trt is None and non_ctrl_rows:
        chosen_trt = next((r for r in non_ctrl_rows if r.has_source_stats), non_ctrl_rows[0])

    view.selected_treatment_key = chosen_trt.variant_key if chosen_trt else None

    if chosen_trt is not None:
        w_c = allocations_pct.get("control")
        w_t = allocations_pct.get(chosen_trt.variant_key)
        if w_c is not None and w_t is not None and (w_c + w_t) > 0:
            view.expected_treatment_traffic_share = round(w_t / (w_c + w_t), 6)
            view.traffic_share_provenance = DataProvenance.FLAGSMITH_API

    if raw_variants is None or ctrl_row is None or chosen_trt is None:
        view.peek_guard_compatible = False
        view.compatibility_status = "missing_variant_results"
        view.compatibility_explanation = (
            f"Metric '{m_name}' ('occurrence') has no computed control/treatment results in "
            "Flagsmith yet."
        )
        return view

    if not ctrl_row.has_source_stats or not chosen_trt.has_source_stats:
        missing_names = [r.variant_key for r in (ctrl_row, chosen_trt) if not r.has_source_stats]
        view.peek_guard_compatible = False
        view.compatibility_status = "missing_variant_results"
        view.compatibility_explanation = (
            f"Flagsmith results are missing observations for variant(s): "
            f"{', '.join(missing_names)}. Missing variants are kept missing, never set to zero."
        )
        return view

    assert ctrl_row.exposures_n is not None
    assert chosen_trt.exposures_n is not None
    if (
        ctrl_row.exposures_n < 1
        or chosen_trt.exposures_n < 1
        or ctrl_row.conversion_count is None
        or chosen_trt.conversion_count is None
    ):
        view.peek_guard_compatible = False
        view.compatibility_status = "invalid_counts"
        view.compatibility_explanation = (
            f"Metric '{m_name}' ('occurrence') requires >= 1 exposed visitor in both "
            f"'control' and '{chosen_trt.variant_key}' and valid integer conversion counts "
            "within [0, n]."
        )
        return view

    view.peek_guard_compatible = True
    view.compatibility_status = "compatible"
    view.compatibility_explanation = (
        f"Metric '{m_name}' uses 'occurrence' aggregation (binary 0/1 conversion per exposed "
        f"visitor) and has verified counts for 'control' and '{chosen_trt.variant_key}'."
    )
    view.transformation_note = (
        "Flagsmith's 'occurrence' query assigns each exposed identity 1 if at least one "
        "matching post-exposure event occurred and 0 otherwise, so raw VariantStats.sum "
        "is the exact count of unique converted visitors."
    )
    view.mapped_control_visitors = ctrl_row.exposures_n
    view.mapped_control_conversions = ctrl_row.conversion_count
    view.mapped_treatment_visitors = chosen_trt.exposures_n
    view.mapped_treatment_conversions = chosen_trt.conversion_count
    view.mapped_bayesian_win_prob = chosen_trt.bayesian_chance_to_win
    return view


def build_live_experiment_data_view(
    detail: ExperimentSummary,
    results: ResultsEnvelope | None,
    *,
    env_metrics: list[EnvironmentMetricDefinition] | None = None,
    exposures: ExposuresEnvelope | None = None,
    warehouse_events: list[str] | None = None,
    selected_metric_id: int | None = None,
    selected_treatment_key: str | None = None,
    results_fetch_error: str | None = None,
) -> LiveExperimentDataView:
    """Build a separated view of metadata, configuration, and actual statistical counts.

    Never invents or substitutes mock numbers when results are missing or uncomputed, and
    never treats non-occurrence metrics (e.g. revenue sum) as conversion counts.
    """
    control_val: str | None = None
    if (
        isinstance(detail.feature, ExperimentFeatureInfo)
        and detail.feature.initial_value is not None
    ):
        control_val = str(detail.feature.initial_value)

    variants, unkeyed, allocs_pct = _extract_variant_allocations(detail)
    env_defs_by_id = {m.id: m for m in (env_metrics or [])}

    provenance_map: dict[str, DataProvenance] = {
        "experiment_metadata": DataProvenance.FLAGSMITH_API,
        "variant_configuration": DataProvenance.FLAGSMITH_API,
        "metric_definitions": (
            DataProvenance.FLAGSMITH_API if env_metrics else DataProvenance.UNAVAILABLE
        ),
        "exposures_summary": (
            DataProvenance.FLAGSMITH_API
            if exposures and exposures.has_payload
            else DataProvenance.UNAVAILABLE
        ),
        "warehouse_events": (
            DataProvenance.WAREHOUSE if warehouse_events is not None else DataProvenance.UNAVAILABLE
        ),
        "experiment_results": DataProvenance.UNAVAILABLE,
        "planned_sample_horizon": DataProvenance.UNAVAILABLE,
        "interim_looks_history": DataProvenance.UNAVAILABLE,
    }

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
        unkeyed_multivariate_options=unkeyed,
        variant_allocations_pct=allocs_pct,
        rollout_enabled=(detail.experiment_rollout.enabled if detail.experiment_rollout else None),
        rollout_percentage=(
            detail.experiment_rollout.rollout_percentage if detail.experiment_rollout else None
        ),
        metrics=detail.metrics,
        exposures_accessible=bool(exposures and exposures.has_payload),
        exposures_as_of=(exposures.as_of if exposures else None),
        excluded_quarantined_identities=(exposures.excluded_identities if exposures else None),
        exposures_by_variant=(dict(exposures.exposures_by_variant) if exposures else {}),
        warehouse_distinct_events=list(warehouse_events or []),
        provenance_summary=provenance_map,
    )

    # Extract raw metric results keyed by metric_id when available.
    raw_results_by_metric_id: dict[int, dict[str, Any]] = {}
    if results is not None and isinstance(results.payload, dict):
        srm_raw = results.payload.get("srm_p_value")
        if (
            isinstance(srm_raw, (int, float))
            and not isinstance(srm_raw, bool)
            and math.isfinite(float(srm_raw))
        ):
            base.srm_p_value = float(srm_raw)
            base.srm_provenance = DataProvenance.FLAGSMITH_API
        raw_m_list = results.payload.get("metrics")
        if isinstance(raw_m_list, list):
            for entry in raw_m_list:
                if isinstance(entry, dict) and isinstance(entry.get("metric_id"), int):
                    raw_results_by_metric_id[entry["metric_id"]] = entry

    # Build validated metric views even if results are not yet computed, so UI always shows
    # which metrics exist and whether their aggregation is supported!
    metric_entries = list(detail.metrics)
    known_ids = {(em.metric if em.metric is not None else (em.id or 0)) for em in metric_entries}
    for extra_mid in raw_results_by_metric_id:
        if extra_mid not in known_ids:
            env_m = env_defs_by_id.get(extra_mid)
            metric_entries.append(
                ExperimentMetricInfo(
                    metric=extra_mid,
                    metric_name=env_m.name if env_m else f"Metric #{extra_mid}",
                    aggregation=env_m.aggregation if env_m else "",
                    direction=env_m.direction if env_m else "",
                )
            )

    built_views = [
        _build_single_metric_view(
            em,
            env_defs_by_id,
            raw_results_by_metric_id,
            variants,
            allocs_pct,
            selected_treatment_key,
        )
        for em in metric_entries
    ]
    base.metric_views = built_views

    # Resolve active metric view (explicit selection -> first compatible -> first available).
    chosen_metric: LiveMetricAnalysisView | None = None
    if selected_metric_id is not None:
        chosen_metric = next(
            (mv for mv in built_views if mv.metric_id == selected_metric_id),
            None,
        )
    if chosen_metric is None and built_views:
        chosen_metric = next(
            (mv for mv in built_views if mv.peek_guard_compatible),
            built_views[0],
        )

    base.selected_metric = chosen_metric
    base.selected_metric_id = chosen_metric.metric_id if chosen_metric else None
    base.selected_treatment_key = chosen_metric.selected_treatment_key if chosen_metric else None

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
            "(trigger results refresh in Flagsmith after events arrive)"
        )
        return base

    base.results_as_of = results.as_of
    base.results_is_final = results.is_final

    if not raw_results_by_metric_id:
        base.results_accessible = False
        base.results_unavailable_reason = (
            "Experiment results not accessible: the stored results payload contains no metric "
            "aggregates yet."
        )
        base.missing_data_source = "Metric variant statistics in ExperimentResults.payload"
        return base

    if chosen_metric is None or not any(v.has_source_stats for v in chosen_metric.variants):
        base.results_accessible = False
        base.results_unavailable_reason = (
            "Experiment results not accessible: zero variant exposure counts are present for "
            "the selected metric in Flagsmith's stored results snapshot."
        )
        base.missing_data_source = "Exposures in ExperimentResults.payload"
        return base

    base.results_accessible = True
    base.provenance_summary["experiment_results"] = DataProvenance.FLAGSMITH_API
    base.variant_counts = [
        VariantObservedCounts(
            variant_key=v.variant_key,
            exposures=v.exposures_n,
            total_metric_sum=v.raw_metric_sum,
            win_probability=v.bayesian_chance_to_win,
            relative_lift=v.bayesian_lift,
        )
        for v in chosen_metric.variants
        if v.has_source_stats and v.exposures_n is not None and v.raw_metric_sum is not None
    ]

    if chosen_metric.peek_guard_compatible:
        base.can_populate_peek_guard = True
        base.mapped_control_visitors = chosen_metric.mapped_control_visitors
        base.mapped_control_conversions = chosen_metric.mapped_control_conversions
        base.mapped_treatment_visitors = chosen_metric.mapped_treatment_visitors
        base.mapped_treatment_conversions = chosen_metric.mapped_treatment_conversions
        base.mapped_reported_win_prob = chosen_metric.mapped_bayesian_win_prob
        base.expected_treatment_traffic_share = chosen_metric.expected_treatment_traffic_share

    return base


def inspect_live_experiment(
    client: FlagsmithClient,
    environment_key: str,
    experiment_id: int,
    *,
    selected_metric_id: int | None = None,
    selected_treatment_key: str | None = None,
    warehouse_connection_id: int | None = None,
) -> LiveExperimentDataView:
    """Fetch experiment detail, metric definitions, exposures, warehouse events, and results."""
    base_path = f"/api/v1/environments/{environment_key}/experiments/{experiment_id}"
    detail = parse_experiment_detail(client.get_json(f"{base_path}/"))

    env_metrics: list[EnvironmentMetricDefinition] | None = None
    try:
        metric_items = client.get_paginated_list(
            f"/api/v1/environments/{environment_key}/experiment-metrics/",
            what="experiment metrics",
        )
        env_metrics = parse_environment_metrics(metric_items)
    except FlagsmithError:
        env_metrics = None

    exposures_env: ExposuresEnvelope | None = None
    try:
        exposures_env = parse_exposures(client.get_json(f"{base_path}/exposures/"))
    except FlagsmithError:
        exposures_env = None

    warehouse_events: list[str] | None = None
    if warehouse_connection_id is not None:
        try:
            ev_payload = client.get_json(
                f"/api/v1/environments/{environment_key}"
                f"/warehouse-connections/{warehouse_connection_id}/events/"
            )
            if isinstance(ev_payload, dict) and isinstance(ev_payload.get("events"), list):
                warehouse_events = [str(x) for x in ev_payload["events"]]
        except FlagsmithError:
            warehouse_events = None

    try:
        results_envelope = parse_results(client.get_json(f"{base_path}/results/"))
        return build_live_experiment_data_view(
            detail,
            results_envelope,
            env_metrics=env_metrics,
            exposures=exposures_env,
            warehouse_events=warehouse_events,
            selected_metric_id=selected_metric_id,
            selected_treatment_key=selected_treatment_key,
        )
    except FlagsmithNotFound:
        return build_live_experiment_data_view(
            detail,
            None,
            env_metrics=env_metrics,
            exposures=exposures_env,
            warehouse_events=warehouse_events,
            selected_metric_id=selected_metric_id,
            selected_treatment_key=selected_treatment_key,
        )
    except FlagsmithError as exc:
        return build_live_experiment_data_view(
            detail,
            None,
            env_metrics=env_metrics,
            exposures=exposures_env,
            warehouse_events=warehouse_events,
            selected_metric_id=selected_metric_id,
            selected_treatment_key=selected_treatment_key,
            results_fetch_error=str(exc),
        )
