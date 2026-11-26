"""Phase 1 checks of the Flagsmith integration.

These checks only establish whether Verity can *reach and read* Flagsmith's experimentation API.
They do not establish that experiment data is trustworthy: the Canary check that would do so is
not implemented yet and is always reported as UNKNOWN.
"""

from __future__ import annotations

from collections.abc import Callable

from verity.config import Settings
from verity.integrations.flagsmith.client import FlagsmithClient
from verity.integrations.flagsmith.errors import FlagsmithError
from verity.integrations.flagsmith.source import (
    ExperimentationSource,
    FlagsmithExperimentationSource,
)
from verity.models import CheckResult, VerificationStatus

SourceFactory = Callable[[Settings], ExperimentationSource]


def default_source_factory(settings: Settings) -> ExperimentationSource:
    settings.require_flagsmith()
    assert settings.flagsmith_api_url and settings.flagsmith_admin_api_key  # for type checkers
    assert settings.flagsmith_environment_key
    client = FlagsmithClient(
        settings.flagsmith_api_url,
        settings.flagsmith_admin_api_key,
        auth_scheme=settings.flagsmith_auth_scheme,
        timeout=settings.flagsmith_request_timeout_seconds,
    )
    return FlagsmithExperimentationSource(
        client, settings.flagsmith_environment_key.get_secret_value()
    )


CANARY_NOT_IMPLEMENTED = CheckResult(
    name="canary_pipeline",
    status=VerificationStatus.UNKNOWN,
    summary="Canary is not implemented yet (Phase 1); event-pipeline correctness is not verified.",
)


def _skipped(name: str, reason: str) -> CheckResult:
    return CheckResult(
        name=name, status=VerificationStatus.UNKNOWN, summary=f"Not checked: {reason}"
    )


def configuration_check(settings: Settings) -> CheckResult:
    missing = settings.missing_for_flagsmith()
    if missing:
        return CheckResult(
            name="flagsmith_configuration",
            status=VerificationStatus.UNKNOWN,
            summary="Flagsmith is not configured.",
            details={"missing": ", ".join(missing)},
        )
    return CheckResult(
        name="flagsmith_configuration",
        status=VerificationStatus.GREEN,
        summary="All required Flagsmith settings are present (not validated against Flagsmith).",
    )


def not_verified_checks() -> list[CheckResult]:
    """Checks for the cheap ``/health`` response, which performs no network calls."""
    return [
        _skipped("flagsmith_api", "live checks were not requested (use /health?deep=true)"),
        CANARY_NOT_IMPLEMENTED,
    ]


def run_flagsmith_checks(
    settings: Settings, source_factory: SourceFactory = default_source_factory
) -> list[CheckResult]:
    """Run the live, read-only checks against Flagsmith."""
    config = configuration_check(settings)
    if config.status is not VerificationStatus.GREEN:
        reason = "configuration incomplete"
        return [
            config,
            _skipped("flagsmith_api", reason),
            _skipped("warehouse_connection", reason),
            _skipped("experiments_readable", reason),
            CANARY_NOT_IMPLEMENTED,
        ]

    checks = [config]
    source = source_factory(settings)
    try:
        try:
            source.ping()
        except FlagsmithError as exc:
            checks.append(
                CheckResult(
                    name="flagsmith_api",
                    status=VerificationStatus.UNKNOWN,
                    summary=f"Flagsmith could not be reached: {exc}",
                )
            )
            reason = "Flagsmith unreachable"
            checks += [
                _skipped("warehouse_connection", reason),
                _skipped("experiments_readable", reason),
                CANARY_NOT_IMPLEMENTED,
            ]
            return checks
        checks.append(
            CheckResult(
                name="flagsmith_api",
                status=VerificationStatus.GREEN,
                summary="Flagsmith answered its /health endpoint (liveness only).",
            )
        )
        checks.append(_warehouse_check(source))
        checks.append(_experiments_check(source))
        checks.append(CANARY_NOT_IMPLEMENTED)
        return checks
    finally:
        close = getattr(source, "close", None)
        if callable(close):
            close()


def _warehouse_check(source: ExperimentationSource) -> CheckResult:
    name = "warehouse_connection"
    try:
        connections = source.list_warehouse_connections()
    except FlagsmithError as exc:
        return CheckResult(
            name=name,
            status=VerificationStatus.UNKNOWN,
            summary=f"Warehouse connections could not be read: {exc}",
        )
    if not connections:
        return CheckResult(
            name=name,
            status=VerificationStatus.RED,
            summary="The environment has no warehouse connection; experiments cannot collect data.",
        )
    connection = connections[0]
    details = {"warehouse_type": connection.warehouse_type, "flagsmith_status": connection.status}
    if connection.status_detail:
        details["status_detail"] = connection.status_detail
    if connection.status == "connected":
        return CheckResult(
            name=name,
            status=VerificationStatus.GREEN,
            summary="Flagsmith reports the warehouse connection as connected "
            "(this alone does not prove events flow correctly).",
            details=details,
        )
    if connection.status == "errored":
        return CheckResult(
            name=name,
            status=VerificationStatus.RED,
            summary="Flagsmith reports the warehouse connection as errored.",
            details=details,
        )
    return CheckResult(
        name=name,
        status=VerificationStatus.YELLOW,
        summary=f"Warehouse connection is '{connection.status}'; no first event confirmed yet.",
        details=details,
    )


def _experiments_check(source: ExperimentationSource) -> CheckResult:
    name = "experiments_readable"
    try:
        experiments = source.list_experiments()
    except FlagsmithError as exc:
        return CheckResult(
            name=name,
            status=VerificationStatus.UNKNOWN,
            summary=f"Experiments could not be read: {exc}",
        )
    if not experiments:
        return CheckResult(
            name=name,
            status=VerificationStatus.YELLOW,
            summary="The experiments endpoint is readable but the environment has no experiments.",
        )
    return CheckResult(
        name=name,
        status=VerificationStatus.GREEN,
        summary=f"The experiments endpoint is readable ({len(experiments)} experiment(s)).",
    )
