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
    passed_checks: list[str] = Field(default_factory=list)
    failed_checks: list[str] = Field(default_factory=list)
    warning_checks: list[str] = Field(default_factory=list)
    unknown_checks: list[str] = Field(default_factory=list)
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
    """Combine independent Canary and Peek Guard findings into a single Verity verdict.

    Precedence: RED > UNKNOWN > YELLOW > GREEN.
    No required check is ever ignored, and optional warnings are surfaced explicitly.
    """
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
    all_checks = [*pillar_checks, *canary.checks, *peek_guard.checks]
    overall = aggregate_status(c.effective_status for c in all_checks)

    passed = [c.name for c in all_checks if c.status is VerificationStatus.GREEN]
    failed = [c.name for c in all_checks if c.status is VerificationStatus.RED]
    warnings = [c.name for c in all_checks if c.status is VerificationStatus.YELLOW]
    unknowns = [c.name for c in all_checks if c.status is VerificationStatus.UNKNOWN]
    optional_warnings = [
        f"{c.name}: {c.summary}"
        for c in all_checks
        if not c.required and c.effective_status is VerificationStatus.YELLOW
    ]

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
        headline = "UNVERIFIED — Required Flagsmith data source or policy could not be checked"
        explanation = (
            f"Required check(s) returned UNKNOWN ({', '.join(unknowns)}). "
            "Missing or unverified evidence never produces GREEN."
        )
        recommendation = (
            "Verify Flagsmith connectivity, ensure experiment results are computed, and supply "
            "your planned sample horizon and look schedule (or use Demo Mode offline)."
        )
    elif overall is VerificationStatus.YELLOW:
        if canary.status is VerificationStatus.YELLOW:
            headline = "PARTIAL VERIFICATION — Attribution or stopping criteria incomplete"
            explanation = (
                f"Pipeline status is YELLOW ({canary.summary}) and Peek Guard status is "
                f"{peek_guard.status.value} ({peek_guard.headline})."
            )
            recommendation = (
                "Verify per-variant exposure and conversion attribution (Mode 2 live experiment "
                f"evidence) and satisfy Peek Guard criteria: {peek_guard.recommendation}"
            )
        else:
            headline = "WAIT — Pipeline verified, but experiment is not cleared for rollout"
            explanation = (
                "Pipeline telemetry checks passed, "
                "but Peek Guard flagged decision-safety risk under repeated or premature "
                "inspection."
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

    if optional_warnings:
        recommendation = f"{recommendation} (Advisory warning: {'; '.join(optional_warnings)})"

    return VerityVerdictReport(
        experiment_name=peek_guard.experiment_name,
        mode=canary.mode,
        status=overall,
        headline=headline,
        explanation=explanation,
        recommendation=recommendation,
        passed_checks=passed,
        failed_checks=failed,
        warning_checks=warnings,
        unknown_checks=unknowns,
        canary=canary,
        peek_guard=peek_guard,
        checks=all_checks,
    )


class ScenarioPreset(BaseModel):
    """Named interactive scenario for CLI demos, CI gate examples, and the Demo workspace."""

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
