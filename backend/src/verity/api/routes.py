"""HTTP routes for Verity health, Canary, Peek Guard, and combined Verdict."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from verity.canary import (
    CanaryReport,
    CanarySpec,
    ExecutionMode,
    run_live_canary,
    run_sandbox_canary,
)
from verity.config import Settings
from verity.integrations.flagsmith.checks import (
    SourceFactory,
    configuration_check,
    not_verified_checks,
    run_flagsmith_checks,
)
from verity.models import CheckResult, HealthReport, VerificationStatus
from verity.peek_guard import (
    ExperimentDecisionInput,
    PeekDecisionReport,
    PeekSimulationConfig,
    PeekSimulationResult,
    evaluate_experiment_decision,
    run_peek_simulation,
)
from verity.verdict import (
    SCENARIO_PRESETS,
    ScenarioPreset,
    VerityVerdictReport,
    evaluate_verity_verdict,
)


class CanaryRunRequest(BaseModel):
    mode: ExecutionMode = ExecutionMode.SANDBOX_SIMULATION
    spec: CanarySpec = CanarySpec()


class VerdictEvaluateRequest(BaseModel):
    mode: ExecutionMode = ExecutionMode.SANDBOX_SIMULATION
    canary_spec: CanarySpec = CanarySpec()
    decision_input: ExperimentDecisionInput = ExperimentDecisionInput()


class PresetsResponse(BaseModel):
    flagsmith_configured: bool
    missing_flagsmith_vars: list[str]
    presets: list[ScenarioPreset]


def build_router(settings: Settings, source_factory: SourceFactory) -> APIRouter:
    router = APIRouter()

    @router.get("/health", response_model=HealthReport)
    def health(deep: bool = False) -> HealthReport:
        """Report Verity's own liveness plus the verification status of its integrations.

        Without ``deep`` no network call is made and the Flagsmith integration is reported as
        not verified. Overall ``status`` is never GREEN while any required live check is unknown.
        """
        process = CheckResult(
            name="verity_process",
            status=VerificationStatus.GREEN,
            summary="Verity API is running.",
        )
        if deep:
            checks = run_flagsmith_checks(settings, source_factory)
        else:
            checks = [configuration_check(settings), *not_verified_checks()]
        return HealthReport.from_checks([process, *checks])

    @router.get("/api/v1/presets", response_model=PresetsResponse)
    def list_presets() -> PresetsResponse:
        missing = settings.missing_for_flagsmith()
        return PresetsResponse(
            flagsmith_configured=len(missing) == 0,
            missing_flagsmith_vars=missing,
            presets=list(SCENARIO_PRESETS.values()),
        )

    @router.post("/api/v1/canary/run", response_model=CanaryReport)
    def api_canary_run(req: CanaryRunRequest) -> CanaryReport:
        if req.mode is ExecutionMode.LIVE_FLAGSMITH:
            return run_live_canary(settings, req.spec)
        return run_sandbox_canary(req.spec)

    @router.post("/api/v1/peek/simulate", response_model=PeekSimulationResult)
    def api_peek_simulate(config: PeekSimulationConfig) -> PeekSimulationResult:
        return run_peek_simulation(config)

    @router.post("/api/v1/peek/analyze", response_model=PeekDecisionReport)
    def api_peek_analyze(inp: ExperimentDecisionInput) -> PeekDecisionReport:
        return evaluate_experiment_decision(inp)

    @router.post("/api/v1/verdict/evaluate", response_model=VerityVerdictReport)
    def api_verdict_evaluate(req: VerdictEvaluateRequest) -> VerityVerdictReport:
        return evaluate_verity_verdict(
            canary_spec=req.canary_spec,
            decision_input=req.decision_input,
            mode=req.mode,
            settings=settings,
        )

    return router
