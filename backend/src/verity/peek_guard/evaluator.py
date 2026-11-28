"""Decision-safety evaluation for an in-flight or completed experiment snapshot."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from verity.models import CheckResult, VerificationStatus, aggregate_status
from verity.peek_guard.models import PeekSimulationConfig, PeekSimulationResult
from verity.peek_guard.simulator import run_peek_simulation
from verity.peek_guard.stats import one_sided_two_proportion_z_test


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
    status: VerificationStatus
    headline: str
    recommendation: str
    control_rate: float
    treatment_rate: float
    relative_lift_pct: float | None
    sample_progress_pct: float
    srm_p_value: float
    observed_one_sided_p_value: float | None
    bonferroni_alpha: float
    simulated_unadjusted_fp_rate: float
    simulated_fixed_horizon_fp_rate: float
    simulation: PeekSimulationResult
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
    # For df = 1, P(Chi2 >= x) = erfc(sqrt(x / 2)).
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

    # Calibrate an A/A simulation using the pooled conversion rate (clamped to (0, 1)).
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
                    f"Sample Ratio Mismatch detected (p = {srm_p:.4g}): traffic split "
                    f"({inp.control_visitors} vs {inp.treatment_visitors}) deviates severely from "
                    f"expected {inp.expected_treatment_traffic_share * 100:.0f}% allocation."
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

    # Check 3: Multiple-looks statistical discipline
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
                    "Insufficient conversions per arm (< 5 expected count) "
                    "for normal-approximation test."
                ),
            )
        )
    elif obs_p < bonf_alpha and reached_horizon:
        checks.append(
            CheckResult(
                name="peek_multiple_looks_discipline",
                status=VerificationStatus.GREEN,
                summary=(
                    f"Observed one-sided p = {obs_p:.4f} clears Bonferroni-adjusted threshold "
                    f"({bonf_alpha:.4f} across {inp.looks_performed} looks) at full sample horizon."
                ),
            )
        )
    else:
        win_pct = (
            inp.reported_win_probability * 100.0
            if inp.reported_win_probability is not None
            else None
        )
        win_note = (
            f" Reported dashboard win probability is {win_pct:.1f}%, but "
            if win_pct is not None
            else " "
        )
        checks.append(
            CheckResult(
                name="peek_multiple_looks_discipline",
                status=VerificationStatus.YELLOW,
                summary=(
                    f"Checked {inp.looks_performed} time(s) (unadjusted peeking inflates A/A false "
                    f"positives to ~{unadj_fp_pct:.1f}% vs {inp.nominal_alpha * 100:.1f}% nominal)."
                    f"{win_note.strip()} observed one-sided p = {obs_p:.4f} has not cleared the "
                    f"schedule-safe threshold ({bonf_alpha:.4f}) at full horizon."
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
            "Statistical stopping criteria are satisfied under the configured look schedule. "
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
        observed_one_sided_p_value=obs_p,
        bonferroni_alpha=bonf_alpha,
        simulated_unadjusted_fp_rate=sim_result.repeated_peeking.empirical_false_positive_rate,
        simulated_fixed_horizon_fp_rate=sim_result.fixed_horizon.empirical_false_positive_rate,
        simulation=sim_result,
        checks=checks,
    )
