"""Combined Verity verdict engine: unites Ground-Truth Canary and Peek Guard."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field

from verity.canary import (
    CanaryReport,
    CanarySpec,
    ExecutionMode,
    FaultMode,
    run_live_canary,
    run_sandbox_canary,
)
from verity.config import Settings
from verity.models import CheckResult, VerificationStatus, aggregate_status
from verity.peek_guard import (
    ExperimentDecisionInput,
    PeekDecisionReport,
    evaluate_experiment_decision,
)


class VerityVerdictReport(BaseModel):
    """Unified report combining pipeline health (Canary) and decision safety (Peek Guard)."""

    experiment_name: str
    mode: ExecutionMode
    status: VerificationStatus
    headline: str
    explanation: str
    recommendation: str
    canary: CanaryReport
    peek_guard: PeekDecisionReport
    checks: list[CheckResult]
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


def combine_verdict(
    canary: CanaryReport,
    peek_guard: PeekDecisionReport,
    *,
    extra_checks: list[CheckResult] | None = None,
) -> VerityVerdictReport:
    """Combine independent Canary and Peek Guard findings into a single Verity verdict."""
    pillar_checks = [
        CheckResult(
            name="pillar_canary_pipeline",
            status=canary.status,
            summary=canary.summary,
        ),
        CheckResult(
            name="pillar_peek_guard_decision",
            status=peek_guard.status,
            summary=f"{peek_guard.headline} — {peek_guard.recommendation}",
        ),
        *(extra_checks or []),
    ]
    overall = aggregate_status(c.effective_status for c in pillar_checks)

    if overall is VerificationStatus.RED:
        if canary.status is VerificationStatus.RED:
            headline = "BLOCKED — Experimentation pipeline failure detected"
            explanation = (
                "Ground-Truth Canary detected lost or mismatched experiment telemetry. "
                "Reported numbers cannot be trusted while the event pipeline is unhealthy."
            )
            recommendation = (
                canary.discrepancies[0].likely_cause
                if canary.discrepancies
                else "Fix the failed Canary check and re-run Verity before acting on results."
            )
        else:
            headline = "BLOCKED — Severe statistical integrity failure"
            explanation = peek_guard.headline
            recommendation = peek_guard.recommendation
    elif overall is VerificationStatus.UNKNOWN:
        headline = "UNVERIFIED — Required Flagsmith data source could not be checked"
        explanation = (
            "One or more required live checks returned UNKNOWN (missing config or unreachable "
            "self-hosted Flagsmith instance). Missing evidence never produces GREEN."
        )
        recommendation = (
            "Configure VERITY_FLAGSMITH_* environment variables and ensure your self-hosted "
            "Flagsmith server is reachable, or explicitly run `--mode sandbox` for offline testing."
        )
    elif overall is VerificationStatus.YELLOW:
        headline = "WAIT — Pipeline healthy, but experiment is not cleared for rollout"
        explanation = (
            "Ground-Truth Canary confirmed synthetic telemetry is flowing accurately, "
            "but Peek Guard flagged decision-safety risk under repeated or premature inspection."
        )
        recommendation = peek_guard.recommendation
    else:
        headline = "CLEARED — Pipeline verified and statistical stopping criteria met"
        explanation = (
            "Ground-Truth Canary verified exposure and conversion attribution, and Peek Guard "
            "confirmed the planned sample horizon and schedule-adjusted threshold are satisfied."
        )
        recommendation = (
            "Evidence is reliable enough for a human release decision. Verity never alters flags "
            "automatically; review and roll out in Flagsmith when ready."
        )

    return VerityVerdictReport(
        experiment_name=peek_guard.experiment_name,
        mode=canary.mode,
        status=overall,
        headline=headline,
        explanation=explanation,
        recommendation=recommendation,
        canary=canary,
        peek_guard=peek_guard,
        checks=[*pillar_checks, *canary.checks, *peek_guard.checks],
    )


class ScenarioPreset(BaseModel):
    """Named interactive scenario for CLI demos, CI gate examples, and the dashboard."""

    id: str
    title: str
    subtitle: str
    expected_verdict: VerificationStatus
    canary_spec: CanarySpec
    decision_input: ExperimentDecisionInput


SCENARIO_PRESETS: dict[str, ScenarioPreset] = {
    "checkout_peeking_yellow": ScenarioPreset(
        id="checkout_peeking_yellow",
        title="Checkout Redesign — Healthy Pipeline, Premature Peek (YELLOW)",
        subtitle=(
            "Pipeline records all 200 purchases accurately, "
            "but team peeked 7 times at 40% sample size."
        ),
        expected_verdict=VerificationStatus.YELLOW,
        canary_spec=CanarySpec(
            experiment_name="checkout-canary",
            feature_name="checkout_design_canary",
            expected_event_name="purchase",
            exposures_per_variant=1000,
            control_conversion_rate=0.10,
            treatment_conversion_rate=0.10,
            fault_mode=FaultMode.NONE,
            seed=42,
        ),
        decision_input=ExperimentDecisionInput(
            experiment_name="checkout-redesign",
            control_visitors=1000,
            control_conversions=100,
            treatment_visitors=1000,
            treatment_conversions=122,
            planned_n_per_arm=2500,
            looks_performed=7,
            nominal_alpha=0.05,
            reported_win_probability=0.96,
            simulations=2000,
            seed=42,
        ),
    ),
    "broken_pipeline_red": ScenarioPreset(
        id="broken_pipeline_red",
        title="Checkout Redesign — Event Case Mismatch 'Purchase' vs 'purchase' (RED)",
        subtitle=(
            "App sends 'Purchase' while Flagsmith metric expects 'purchase' "
            "-> 0 conversions attributed."
        ),
        expected_verdict=VerificationStatus.RED,
        canary_spec=CanarySpec(
            experiment_name="checkout-canary",
            feature_name="checkout_design_canary",
            expected_event_name="purchase",
            exposures_per_variant=1000,
            control_conversion_rate=0.10,
            treatment_conversion_rate=0.10,
            fault_mode=FaultMode.CASE_MISMATCH,
            seed=42,
        ),
        decision_input=ExperimentDecisionInput(
            experiment_name="checkout-redesign",
            control_visitors=1000,
            control_conversions=100,
            treatment_visitors=1000,
            treatment_conversions=122,
            planned_n_per_arm=2500,
            looks_performed=7,
            nominal_alpha=0.05,
            reported_win_probability=0.96,
            simulations=2000,
            seed=42,
        ),
    ),
    "cleared_rollout_green": ScenarioPreset(
        id="cleared_rollout_green",
        title="Checkout Redesign — Full Horizon & Verified Pipeline (GREEN)",
        subtitle=(
            "Canary passed 100%, planned 2,500 visitors/arm reached, "
            "and lift clears adjusted threshold."
        ),
        expected_verdict=VerificationStatus.GREEN,
        canary_spec=CanarySpec(
            experiment_name="checkout-canary",
            feature_name="checkout_design_canary",
            expected_event_name="purchase",
            exposures_per_variant=500,
            control_conversion_rate=0.10,
            treatment_conversion_rate=0.14,
            fault_mode=FaultMode.NONE,
            seed=42,
        ),
        decision_input=ExperimentDecisionInput(
            experiment_name="checkout-redesign",
            control_visitors=2500,
            control_conversions=250,
            treatment_visitors=2500,
            treatment_conversions=335,
            planned_n_per_arm=2500,
            looks_performed=5,
            nominal_alpha=0.05,
            reported_win_probability=0.994,
            simulations=2000,
            seed=42,
        ),
    ),
}


def evaluate_verity_verdict(
    *,
    canary_spec: CanarySpec,
    decision_input: ExperimentDecisionInput,
    mode: ExecutionMode,
    settings: Settings | None = None,
) -> VerityVerdictReport:
    """Run Canary (live or sandbox) + Peek Guard and produce a combined VerityVerdictReport."""
    if mode is ExecutionMode.LIVE_FLAGSMITH:
        if settings is None:
            from verity.config import load_settings

            settings = load_settings()
        canary_report = run_live_canary(settings, canary_spec)
    else:
        canary_report = run_sandbox_canary(canary_spec)

    peek_report = evaluate_experiment_decision(decision_input)
    return combine_verdict(canary_report, peek_report)
