"""HTTP routes."""

from __future__ import annotations

from fastapi import APIRouter

from verity.config import Settings
from verity.integrations.flagsmith.checks import (
    SourceFactory,
    configuration_check,
    not_verified_checks,
    run_flagsmith_checks,
)
from verity.models import CheckResult, HealthReport, VerificationStatus


def build_router(settings: Settings, source_factory: SourceFactory) -> APIRouter:
    router = APIRouter()

    @router.get("/health", response_model=HealthReport)
    def health(deep: bool = False) -> HealthReport:
        """Report Verity's own liveness plus the verification status of its integrations.

        Without ``deep`` no network call is made and the Flagsmith integration is reported as
        not verified. The overall ``status`` is never GREEN while any required check is unknown.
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

    return router
