"""Decision-safety evaluation for an in-flight or completed experiment snapshot."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field, field_validator

from verity.models import CheckResult, VerificationStatus, aggregate_status
from verity.peek_guard.models import PeekSimulationConfig, PeekSimulationResult
from verity.peek_guard.simulator import run_peek_simulation
from verity.peek_guard.stats import one_sided_two_proportion_z_test

if TYPE_CHECKING:
    from verity.integrations.flagsmith.discovery import LiveExperimentDataView


class ExperimentDecisionInput(BaseModel):
    """Observed metrics and operating policy for evaluating decision safety."""

    experiment_name: str = Field(default="checkout-redesign", min_length=1, max_length=200)
    control_visitors: int = Field(default=1000, ge=1, le=50_000_000)
    control_conversions: int = Field(default=100, ge=0, le=50_000_000)
    treatment_visitors: int = Field(default=1000, ge=1, le=50_000_000)
    treatment_conversions: int = Field(default=101, ge=0, le=50_000_000)
    planned_n_per_arm: int = Field(default=2500, ge=10, le=50_000_000)
    looks_performed: int = Field(default=7, ge=1, le=1000)
    nominal_alpha: float = Field(default=0.05, gt=0.0, lt=1.0)
    expected_treatment_traffic_share: float = Field(default=0.50, gt=0.0, lt=1.0)
    reported_win_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    lower_is_better: bool = False
    simulations: int = Field(default=2000, ge=200, le=100_000)
    seed: int = 42

    @field_validator(
        "control_visitors",
        "control_conversions",
        "treatment_visitors",
        "treatment_conversions",
        "planned_n_per_arm",
        "looks_performed",
        "simulations",
        "seed",
        mode="before",
    )
    @classmethod
    def _reject_bool_int(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("boolean values are not valid integers")
        return value


class PeekDecisionReport(BaseModel):
    """Peek Guard assessment of whether an experiment result is safe to act on."""

    experiment_name: str
    metric_name: str | None = None
    control_variant_key: str = "control"
    treatment_variant_key: str = "treatment"
    data_provenance: str = "user_supplied"
    policy_provenance: str = "user_supplied"
    status: VerificationStatus
    headline: str
    recommendation: str
    control_rate: float
    treatment_rate: float
    relative_lift_pct: float | None
    sample_progress_pct: float | None
    srm_p_value: float | None
    flagsmith_bayesian_win_prob: float | None = None
    observed_one_sided_p_value: float | None
    bonferroni_alpha: float | None
    simulated_unadjusted_fp_rate: float | None
    simulated_fixed_horizon_fp_rate: float | None
    simulation: PeekSimulationResult | None = None
    limitations: list[str] = Field(default_factory=list)
    checks: list[CheckResult]
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


def two_arm_srm_p_value(
    control_n: int,
    treatment_n: int,
    expected_treatment_share: float = 0.5,
) -> float:
    """Exact 1-df chi-square p-value for two-arm Sample Ratio Mismatch (using erfc)."""
    total = control_n + treatment_n
    if total <= 0:
        return 1.0
    exp_t = total * expected_treatment_share
    exp_c = total * (1.0 - expected_treatment_share)
    if exp_t <= 0.0 or exp_c <= 0.0:
        return 1.0
    chi2 = ((control_n - exp_c) ** 2) / exp_c + ((treatment_n - exp_t) ** 2) / exp_t
    return math.erfc(math.sqrt(max(0.0, chi2) / 2.0))


def evaluate_experiment_decision(inp: ExperimentDecisionInput) -> PeekDecisionReport:
    """Assess decision safety given observed counts, planned sample horizon, and look frequency."""
    if inp.control_conversions > inp.control_visitors:
        raise ValueError("control_conversions cannot exceed control_visitors")
    if inp.treatment_conversions > inp.treatment_visitors:
        raise ValueError("treatment_conversions cannot exceed treatment_visitors")

    c_rate = inp.control_conversions / inp.control_visitors
    t_rate = inp.treatment_conversions / inp.treatment_visitors
    lift_pct = ((t_rate - c_rate) / c_rate * 100.0) if c_rate > 0.0 else None

    min_arm_n = min(inp.control_visitors, inp.treatment_visitors)
    progress_pct = min(100.0, (min_arm_n / inp.planned_n_per_arm) * 100.0)

    total_conv = inp.control_conversions + inp.treatment_conversions
    total_vis = inp.control_visitors + inp.treatment_visitors
    pooled_rate = min(0.99, max(0.01, total_conv / total_vis if total_vis > 0 else 0.10))
    sim_max_n = max(inp.planned_n_per_arm, inp.looks_performed, 2)

    sim_config = PeekSimulationConfig(
        simulations=inp.simulations,
        baseline_rate=pooled_rate,
        max_n_per_arm=sim_max_n,
        looks=inp.looks_performed,
        alpha=inp.nominal_alpha,
        seed=inp.seed,
    )
    sim_result = run_peek_simulation(sim_config)

    checks: list[CheckResult] = []

    # Check 1: Sample Ratio Mismatch (SRM)
    srm_p = two_arm_srm_p_value(
        inp.control_visitors,
        inp.treatment_visitors,
        inp.expected_treatment_traffic_share,
    )
    if srm_p < 0.001:
        checks.append(
            CheckResult(
                name="peek_sample_ratio_balance",
                status=VerificationStatus.RED,
                summary=(
                    f"Sample Ratio Mismatch detected (chi-square p = {srm_p:.4g}): traffic split "
                    f"({inp.control_visitors} vs {inp.treatment_visitors}) deviates severely from "
                    f"expected {inp.expected_treatment_traffic_share * 100:.1f}% treatment share."
                ),
            )
        )
    else:
        checks.append(
            CheckResult(
                name="peek_sample_ratio_balance",
                status=VerificationStatus.GREEN,
                summary=(
                    f"Traffic allocation looks balanced ({inp.control_visitors} control vs "
                    f"{inp.treatment_visitors} treatment; SRM p = {srm_p:.3f})."
                ),
            )
        )

    # Check 2: Planned sample-horizon completion
    reached_horizon = min_arm_n >= inp.planned_n_per_arm
    if not reached_horizon:
        checks.append(
            CheckResult(
                name="peek_planned_sample_horizon",
                status=VerificationStatus.YELLOW,
                summary=(
                    f"Experiment reached {min_arm_n:,} / {inp.planned_n_per_arm:,} visitors/arm "
                    f"({progress_pct:.1f}% of planned sample size)."
                ),
            )
        )
    else:
        checks.append(
            CheckResult(
                name="peek_planned_sample_horizon",
                status=VerificationStatus.GREEN,
                summary=(
                    f"Reached planned sample horizon "
                    f"({min_arm_n:,} >= {inp.planned_n_per_arm:,} per arm)."
                ),
            )
        )

    # Check 3: Multiple-looks statistical discipline (frequentist z-test)
    if inp.lower_is_better:
        z_outcome = one_sided_two_proportion_z_test(
            inp.treatment_conversions,
            inp.treatment_visitors,
            inp.control_conversions,
            inp.control_visitors,
        )
    else:
        z_outcome = one_sided_two_proportion_z_test(
            inp.control_conversions,
            inp.control_visitors,
            inp.treatment_conversions,
            inp.treatment_visitors,
        )

    obs_p = z_outcome.p_value_one_sided if z_outcome is not None else None
    bonf_alpha = inp.nominal_alpha / inp.looks_performed
    unadj_fp_pct = sim_result.repeated_peeking.empirical_false_positive_rate * 100.0

    if obs_p is None:
        checks.append(
            CheckResult(
                name="peek_multiple_looks_discipline",
                status=VerificationStatus.YELLOW,
                summary=(
                    "Insufficient expected cell counts (< 5) for frequentist normal-approximation "
                    "two-proportion z-test."
                ),
            )
        )
    elif obs_p < bonf_alpha and reached_horizon:
        checks.append(
            CheckResult(
                name="peek_multiple_looks_discipline",
                status=VerificationStatus.GREEN,
                summary=(
                    f"Frequentist one-sided p = {obs_p:.4f} clears Bonferroni-adjusted threshold "
                    f"({bonf_alpha:.4f} across {inp.looks_performed} looks) at full sample horizon."
                ),
            )
        )
    else:
        bayes_note = (
            f" Flagsmith Bayesian chance-to-win is {inp.reported_win_probability * 100.0:.1f}% "
            "(Bayesian posterior probability, not a frequentist p-value)."
            if inp.reported_win_probability is not None
            else ""
        )
        checks.append(
            CheckResult(
                name="peek_multiple_looks_discipline",
                status=VerificationStatus.YELLOW,
                summary=(
                    f"Policy specifies {inp.looks_performed} look(s) (under a simulated null A/A "
                    f"model, unadjusted peeking inflates policy false-positive risk to "
                    f"~{unadj_fp_pct:.1f}% vs {inp.nominal_alpha * 100:.1f}% nominal)."
                    f"{bayes_note} Frequentist one-sided p = {obs_p:.4f} has not cleared the "
                    f"schedule-adjusted threshold ({bonf_alpha:.4f}) at full horizon."
                ),
            )
        )

    overall = aggregate_status(c.effective_status for c in checks)
    if overall is VerificationStatus.RED:
        headline = "STOP — Sample Ratio Mismatch compromises experiment validity"
        recommendation = (
            "Do not ship based on this readout. Investigate why visitors are splitting unevenly "
            "between Control and Treatment before trusting conversion metrics."
        )
    elif overall is VerificationStatus.YELLOW:
        headline = "DECISION RISK — Don't declare a winner yet"
        recommendation = (
            f"Continue collecting data until reaching {inp.planned_n_per_arm:,} visitors per arm "
            f"and evaluate according to your planned {inp.looks_performed}-look decision policy."
        )
    else:
        headline = "DECISION SAFE — Planned sample horizon and adjusted threshold satisfied"
        recommendation = (
            "Frequentist stopping criteria are satisfied under the configured look schedule. "
            "Confirm Canary pipeline health is also GREEN before rolling out."
        )

    return PeekDecisionReport(
        experiment_name=inp.experiment_name,
        status=overall,
        headline=headline,
        recommendation=recommendation,
        control_rate=c_rate,
        treatment_rate=t_rate,
        relative_lift_pct=lift_pct,
        sample_progress_pct=progress_pct,
        srm_p_value=srm_p,
        flagsmith_bayesian_win_prob=inp.reported_win_probability,
        observed_one_sided_p_value=obs_p,
        bonferroni_alpha=bonf_alpha,
        simulated_unadjusted_fp_rate=sim_result.repeated_peeking.empirical_false_positive_rate,
        simulated_fixed_horizon_fp_rate=sim_result.fixed_horizon.empirical_false_positive_rate,
        simulation=sim_result,
        checks=checks,
    )


def evaluate_live_peek_guard(
    exp_view: LiveExperimentDataView,
    *,
    planned_n_per_arm: int | None = None,
    looks_performed: int | None = None,
    nominal_alpha: float = 0.05,
    simulations: int = 2000,
    seed: int = 42,
) -> PeekDecisionReport:
    """Evaluate Peek Guard on validated live Flagsmith experiment data.

    Never invents ``planned_n_per_arm`` or ``looks_performed`` when they are not supplied,
    because Flagsmith does not store sample horizons or interim look history.
    Refuses to run binomial proportion tests on non-occurrence metrics (e.g. revenue sum).
    """
    metric = exp_view.selected_metric
    if metric is None or not metric.peek_guard_compatible:
        reason = (
            metric.compatibility_explanation
            if metric is not None
            else "No compatible occurrence metric is attached to this experiment."
        )
        raise ValueError(reason)

    assert metric.mapped_control_visitors is not None
    assert metric.mapped_control_conversions is not None
    assert metric.mapped_treatment_visitors is not None
    assert metric.mapped_treatment_conversions is not None

    ctrl_n = metric.mapped_control_visitors
    ctrl_c = metric.mapped_control_conversions
    trt_n = metric.mapped_treatment_visitors
    trt_c = metric.mapped_treatment_conversions
    trt_key = metric.selected_treatment_key or "treatment"

    c_rate = ctrl_c / ctrl_n
    t_rate = trt_c / trt_n
    lift_pct = ((t_rate - c_rate) / c_rate * 100.0) if c_rate > 0.0 else None

    # Resolve expected traffic share from Flagsmith rollout weights if available.
    exp_share = metric.expected_treatment_traffic_share

    if planned_n_per_arm is not None and looks_performed is not None:
        share_to_use = exp_share if exp_share is not None else 0.50
        limitations: list[str] = [
            "Planned sample horizon and interim-look count are user-supplied policy inputs "
            "(Flagsmith's API does not store sample-size targets or dashboard look history)."
        ]
        if exp_share is None:
            limitations.append(
                "Flagsmith rollout variant weights were not available on the experiment detail; "
                "SRM check defaulted to an equal 50%/50% two-arm split."
            )
        report = evaluate_experiment_decision(
            ExperimentDecisionInput(
                experiment_name=exp_view.name,
                control_visitors=ctrl_n,
                control_conversions=ctrl_c,
                treatment_visitors=trt_n,
                treatment_conversions=trt_c,
                planned_n_per_arm=planned_n_per_arm,
                looks_performed=looks_performed,
                nominal_alpha=nominal_alpha,
                expected_treatment_traffic_share=share_to_use,
                reported_win_probability=metric.mapped_bayesian_win_prob,
                lower_is_better=metric.lower_is_better,
                simulations=simulations,
                seed=seed,
            )
        )
        # Annotate policy checks with explicit provenance details.
        annotated_checks: list[CheckResult] = []
        for chk in report.checks:
            details = dict(chk.details)
            if chk.name == "peek_sample_ratio_balance":
                details["counts_provenance"] = "flagsmith_api"
                details["expected_share_provenance"] = (
                    "flagsmith_api" if exp_share is not None else "default_50_50"
                )
            else:
                details["counts_provenance"] = "flagsmith_api"
                details["policy_provenance"] = "user_supplied"
            annotated_checks.append(chk.model_copy(update={"details": details}))

        return report.model_copy(
            update={
                "metric_name": metric.metric_name,
                "control_variant_key": "control",
                "treatment_variant_key": trt_key,
                "data_provenance": "flagsmith_api",
                "policy_provenance": "user_supplied",
                "limitations": limitations,
                "checks": annotated_checks,
            }
        )

    # Unconfigured stopping policy: evaluate ONLY what Flagsmith's own data supports!
    checks: list[CheckResult] = []
    srm_p: float | None = None
    if exp_share is not None:
        srm_p = two_arm_srm_p_value(ctrl_n, trt_n, exp_share)
        checks.append(
            CheckResult(
                name="peek_sample_ratio_balance",
                status=(VerificationStatus.RED if srm_p < 0.001 else VerificationStatus.GREEN),
                summary=(
                    f"Sample Ratio Mismatch detected (p = {srm_p:.4g}) against configured "
                    f"{exp_share * 100:.1f}% '{trt_key}' share."
                    if srm_p < 0.001
                    else f"Observed split ({ctrl_n} control vs {trt_n} '{trt_key}') is consistent "
                    f"with configured {exp_share * 100:.1f}% rollout share (SRM p = {srm_p:.3f})."
                ),
                details={"provenance": "flagsmith_api + verity_calculated"},
            )
        )
    elif exp_view.srm_p_value is not None:
        srm_p = exp_view.srm_p_value
        checks.append(
            CheckResult(
                name="peek_sample_ratio_balance",
                status=(VerificationStatus.RED if srm_p < 0.001 else VerificationStatus.GREEN),
                summary=(
                    f"Flagsmith reported SRM p-value = {srm_p:.4g} "
                    f"({'severe mismatch' if srm_p < 0.001 else 'balanced'})."
                ),
                details={"provenance": "flagsmith_api"},
            )
        )
    else:
        checks.append(
            CheckResult(
                name="peek_sample_ratio_balance",
                status=VerificationStatus.UNKNOWN,
                summary=(
                    "Expected traffic allocation shares are not available from Flagsmith for "
                    "this experiment; SRM could not be verified without an explicit split."
                ),
                details={"provenance": "unavailable"},
            )
        )

    checks.append(
        CheckResult(
            name="peek_planned_sample_horizon",
            status=VerificationStatus.UNKNOWN,
            summary=(
                "Flagsmith does not store a planned sample size per arm. Specify your planned "
                "visitors per arm on the Peek Guard page to verify sample-horizon completion."
            ),
            details={"provenance": "unavailable"},
        )
    )
    checks.append(
        CheckResult(
            name="peek_multiple_looks_discipline",
            status=VerificationStatus.UNKNOWN,
            summary=(
                "Flagsmith does not record interim dashboard look counts or a stopping schedule. "
                "Specify your planned interim looks on the Peek Guard page to evaluate "
                "multiple-testing discipline."
            ),
            details={"provenance": "unavailable"},
        )
    )

    if metric.lower_is_better:
        z_out = one_sided_two_proportion_z_test(trt_c, trt_n, ctrl_c, ctrl_n)
    else:
        z_out = one_sided_two_proportion_z_test(ctrl_c, ctrl_n, trt_c, trt_n)
    obs_p = z_out.p_value_one_sided if z_out is not None else None

    overall = aggregate_status(c.effective_status for c in checks)
    headline = (
        "STOP — Sample Ratio Mismatch detected in live Flagsmith experiment"
        if overall is VerificationStatus.RED
        else "POLICY REQUIRED — Specify planned sample horizon and interim looks in Peek Guard"
    )
    recommendation = (
        "Investigate variant traffic allocation imbalance before trusting experiment results."
        if overall is VerificationStatus.RED
        else "Flagsmith counts were retrieved, but Flagsmith does not store sample-size targets "
        "or look schedules. Open Peek Guard to supply your stopping policy."
    )

    return PeekDecisionReport(
        experiment_name=exp_view.name,
        metric_name=metric.metric_name,
        control_variant_key="control",
        treatment_variant_key=trt_key,
        data_provenance="flagsmith_api",
        policy_provenance="unavailable",
        status=overall,
        headline=headline,
        recommendation=recommendation,
        control_rate=c_rate,
        treatment_rate=t_rate,
        relative_lift_pct=lift_pct,
        sample_progress_pct=None,
        srm_p_value=srm_p,
        flagsmith_bayesian_win_prob=metric.mapped_bayesian_win_prob,
        observed_one_sided_p_value=obs_p,
        bonferroni_alpha=None,
        simulated_unadjusted_fp_rate=None,
        simulated_fixed_horizon_fp_rate=None,
        simulation=None,
        limitations=[
            "Flagsmith's API does not expose planned sample horizon or interim look history; "
            "Verity leaves those checks UNKNOWN rather than inventing numbers."
        ],
        checks=checks,
    )
