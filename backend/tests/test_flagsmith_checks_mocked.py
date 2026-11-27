"""Mocked end-to-end tests for Flagsmith checks.

IMPORTANT: Every test in this module uses ``httpx.MockTransport`` with hand-written
mock responses derived from Flagsmith's source code. These tests do NOT prove that
Verity can connect to or parse responses from a live Flagsmith server.
"""

from __future__ import annotations

import httpx
import pytest
from pydantic import SecretStr

from verity.config import Settings
from verity.integrations.flagsmith.checks import run_flagsmith_checks
from verity.integrations.flagsmith.client import FlagsmithClient
from verity.integrations.flagsmith.source import FlagsmithExperimentationSource
from verity.models import VerificationReport, VerificationStatus

pytestmark = pytest.mark.mocked_flagsmith


def _make_settings() -> Settings:
    return Settings(
        _env_file=None,
        flagsmith_api_url="http://mocked-flagsmith.local:8000",
        flagsmith_admin_api_key=SecretStr("mock-admin-key-do-not-leak"),
        flagsmith_environment_key=SecretStr("mock-env-key"),
    )


def _mock_factory(handler: object):
    def factory(settings: Settings) -> FlagsmithExperimentationSource:
        assert settings.flagsmith_api_url is not None
        assert settings.flagsmith_admin_api_key is not None
        assert settings.flagsmith_environment_key is not None
        client = FlagsmithClient(
            settings.flagsmith_api_url,
            settings.flagsmith_admin_api_key,
            auth_scheme=settings.flagsmith_auth_scheme,
            timeout=settings.flagsmith_request_timeout_seconds,
            transport=httpx.MockTransport(handler),  # type: ignore[arg-type]
        )
        return FlagsmithExperimentationSource(
            client, settings.flagsmith_environment_key.get_secret_value()
        )

    return factory


def test_mocked_full_check_pipeline_connected_remains_unknown_without_canary() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if request.url.path == "/api/v1/environments/mock-env-key/warehouse-connections/":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": 1,
                            "warehouse_type": "flagsmith",
                            "status": "connected",
                            "name": "Flagsmith DB",
                            "total_events_received": 10,
                            "unique_events_count": 2,
                        }
                    ]
                },
            )
        if request.url.path == "/api/v1/environments/mock-env-key/experiments/":
            return httpx.Response(
                200,
                json={"results": [{"id": 7, "name": "button_test", "status": "running"}]},
            )
        return httpx.Response(404)

    report = VerificationReport.from_checks(
        run_flagsmith_checks(_make_settings(), source_factory=_mock_factory(handler))
    )
    by_name = {c.name: c for c in report.checks}
    assert by_name["flagsmith_configuration"].status is VerificationStatus.GREEN
    assert by_name["flagsmith_api"].status is VerificationStatus.GREEN
    assert by_name["warehouse_connection"].status is VerificationStatus.GREEN
    assert by_name["experiments_readable"].status is VerificationStatus.GREEN
    # Canary is not implemented, so overall status must never be GREEN.
    assert by_name["canary_pipeline"].status is VerificationStatus.UNKNOWN
    assert report.status is VerificationStatus.UNKNOWN


def test_mocked_empty_experiments_list_is_yellow() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if request.url.path.endswith("/warehouse-connections/"):
            return httpx.Response(
                200,
                json=[{"id": 1, "warehouse_type": "flagsmith", "status": "connected"}],
            )
        if request.url.path.endswith("/experiments/"):
            return httpx.Response(200, json={"results": []})
        return httpx.Response(404)

    report = VerificationReport.from_checks(
        run_flagsmith_checks(_make_settings(), source_factory=_mock_factory(handler))
    )
    by_name = {c.name: c for c in report.checks}
    assert by_name["experiments_readable"].status is VerificationStatus.YELLOW
    assert report.status is VerificationStatus.UNKNOWN


@pytest.mark.parametrize("status_code", [401, 403, 404, 500])
def test_mocked_auth_or_missing_env_on_experiment_endpoints_is_unknown_and_hides_secret(
    status_code: int,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(status_code)

    report = VerificationReport.from_checks(
        run_flagsmith_checks(_make_settings(), source_factory=_mock_factory(handler))
    )
    by_name = {c.name: c for c in report.checks}
    assert by_name["flagsmith_api"].status is VerificationStatus.GREEN
    assert by_name["warehouse_connection"].status is VerificationStatus.UNKNOWN
    assert by_name["experiments_readable"].status is VerificationStatus.UNKNOWN
    assert report.status is VerificationStatus.UNKNOWN
    for check in report.checks:
        assert "mock-admin-key-do-not-leak" not in check.summary


def test_mocked_malformed_json_payload_is_unknown() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(200, json={"unexpected": "shape"})

    report = VerificationReport.from_checks(
        run_flagsmith_checks(_make_settings(), source_factory=_mock_factory(handler))
    )
    by_name = {c.name: c for c in report.checks}
    assert by_name["warehouse_connection"].status is VerificationStatus.UNKNOWN
    assert by_name["experiments_readable"].status is VerificationStatus.UNKNOWN
    assert report.status is VerificationStatus.UNKNOWN


def test_mocked_timeout_during_ping_is_unknown() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    report = VerificationReport.from_checks(
        run_flagsmith_checks(_make_settings(), source_factory=_mock_factory(handler))
    )
    by_name = {c.name: c for c in report.checks}
    assert by_name["flagsmith_api"].status is VerificationStatus.UNKNOWN
    assert by_name["warehouse_connection"].status is VerificationStatus.UNKNOWN
    assert by_name["experiments_readable"].status is VerificationStatus.UNKNOWN
    assert report.status is VerificationStatus.UNKNOWN
