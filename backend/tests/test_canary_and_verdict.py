"""Tests for Ground-Truth Canary, Peek Guard Decision Evaluator, Verdict Engine, API, and CLI."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from typer.testing import CliRunner

from verity.api import create_app
from verity.canary import (
    CanarySpec,
    ExecutionMode,
    FaultMode,
    run_live_canary,
    run_sandbox_canary,
)
from verity.cli.main import app
from verity.config import Settings
from verity.models import VerificationStatus
from verity.peek_guard import ExperimentDecisionInput, evaluate_experiment_decision
from verity.verdict import SCENARIO_PRESETS, evaluate_verity_verdict

runner = CliRunner()


# --- Ground-Truth Canary unit tests ------------------------------------------------------------


@pytest.mark.unit
def test_sandbox_canary_healthy_passes_green() -> None:
    spec = CanarySpec(exposures_per_variant=200, fault_mode=FaultMode.NONE, seed=42)
    report = run_sandbox_canary(spec)
    assert report.mode is ExecutionMode.SANDBOX_SIMULATION
    assert report.status is VerificationStatus.GREEN
    assert report.discrepancies == []
    assert report.observed_exposures == report.expected_exposures
    assert report.observed_attributed_conversions == report.expected_conversions


@pytest.mark.unit
@pytest.mark.parametrize(
    ("fault", "expected_category"),
    [
        (FaultMode.CASE_MISMATCH, "event_name_mismatch"),
        (FaultMode.MISSING_VARIANT_KEY, "exposure_loss"),
        (FaultMode.UNIDENTIFIED_CONVERSION, "identity_join_mismatch"),
        (FaultMode.DROPPED_EVENTS, "conversion_loss"),
    ],
)
def test_sandbox_canary_detects_each_injected_fault(
    fault: FaultMode, expected_category: str
) -> None:
    spec = CanarySpec(exposures_per_variant=200, fault_mode=fault, seed=42)
    report = run_sandbox_canary(spec)
    assert report.status is VerificationStatus.RED
    categories = [d.category for d in report.discrepancies]
    assert expected_category in categories


@pytest.mark.unit
def test_canary_spec_rejects_duplicate_variant_keys() -> None:
    with pytest.raises(ValueError):
        CanarySpec(control_key="same", treatment_key="same")


@pytest.mark.mocked_flagsmith
def test_live_canary_without_config_is_unknown_never_green() -> None:
    report = run_live_canary(Settings(_env_file=None), CanarySpec())
    assert report.mode is ExecutionMode.LIVE_FLAGSMITH
    assert report.status is VerificationStatus.UNKNOWN


@pytest.mark.mocked_flagsmith
def test_live_canary_mocked_http_ingest_and_warehouse_observation() -> None:
    # NOTE: Mocked HTTP transport only — not proof of a running Flagsmith server.
    settings = Settings(
        _env_file=None,
        flagsmith_api_url="http://mocked-flagsmith.local:8000",
        flagsmith_admin_api_key=SecretStr("mock-admin-secret"),
        flagsmith_environment_key=SecretStr("mock-env-secret"),
    )
    spec = CanarySpec(exposures_per_variant=20, fault_mode=FaultMode.NONE)

    def ingest_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/events/"
        assert request.headers["X-Environment-Key"] == "mock-env-secret"
        return httpx.Response(202, json={"accepted": 45, "rejected": []})

    def mgmt_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/warehouse-connections/"):
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 9,
                        "warehouse_type": "postgres",
                        "status": "connected",
                        "total_events_received": 45,
                    }
                ],
            )
        if request.url.path.endswith("/warehouse-connections/9/events/"):
            return httpx.Response(
                200, json={"events": ["$flag_exposure", "purchase"], "is_truncated": False}
            )
        return httpx.Response(404)

    # Match accepted count to exact generated count.
    from verity.canary import generate_canary_batch

    gen_len = len(generate_canary_batch(spec).events)

    def exact_ingest(request: httpx.Request) -> httpx.Response:
        ingest_handler(request)
        return httpx.Response(202, json={"accepted": gen_len, "rejected": []})

    report = run_live_canary(
        settings,
        spec,
        ingest_transport=httpx.MockTransport(exact_ingest),
        mgmt_transport=httpx.MockTransport(mgmt_handler),
    )
    # YELLOW because per-variant SQL join requires read-only warehouse SQL (honest reporting).
    assert report.status is VerificationStatus.YELLOW
    assert "purchase" in report.observed_event_names


# --- Peek Guard Decision Evaluator & Combined Verdict ------------------------------------------


@pytest.mark.unit
def test_decision_evaluator_flags_premature_peeking_as_yellow() -> None:
    report = evaluate_experiment_decision(
        ExperimentDecisionInput(
            control_visitors=1000,
            control_conversions=100,
            treatment_visitors=1000,
            treatment_conversions=101,
            planned_n_per_arm=2500,
            looks_performed=7,
            reported_win_probability=0.96,
            simulations=500,
        )
    )
    assert report.status is VerificationStatus.YELLOW
    assert report.sample_progress_pct == pytest.approx(40.0)


@pytest.mark.unit
def test_decision_evaluator_flags_severe_srm_as_red() -> None:
    report = evaluate_experiment_decision(
        ExperimentDecisionInput(
            control_visitors=3000,
            control_conversions=300,
            treatment_visitors=1500,
            treatment_conversions=250,
            planned_n_per_arm=1500,
            looks_performed=2,
            simulations=300,
        )
    )
    assert report.status is VerificationStatus.RED
    assert report.srm_p_value < 0.001


@pytest.mark.unit
def test_all_builtin_presets_match_expected_verdict() -> None:
    for preset in SCENARIO_PRESETS.values():
        verdict = evaluate_verity_verdict(
            canary_spec=preset.canary_spec,
            decision_input=preset.decision_input,
            mode=ExecutionMode.SANDBOX_SIMULATION,
        )
        assert verdict.status is preset.expected_verdict


# --- API & CLI integration for new endpoints/commands ------------------------------------------


@pytest.mark.unit
def test_api_v1_endpoints_return_typed_reports() -> None:
    client = TestClient(create_app(Settings(_env_file=None)))

    presets_resp = client.get("/api/v1/presets")
    assert presets_resp.status_code == 200
    assert len(presets_resp.json()["presets"]) == 3

    canary_resp = client.post(
        "/api/v1/canary/run",
        json={
            "mode": "sandbox_simulation",
            "spec": {"exposures_per_variant": 100, "fault_mode": "case_mismatch"},
        },
    )
    assert canary_resp.status_code == 200
    assert canary_resp.json()["status"] == "RED"

    verdict_resp = client.post("/api/v1/verdict/evaluate", json={"mode": "sandbox_simulation"})
    assert verdict_resp.status_code == 200
    assert verdict_resp.json()["status"] in ("GREEN", "YELLOW", "RED")


@pytest.mark.unit
def test_cli_canary_peek_analyze_and_gate_exit_codes() -> None:
    ok_canary = runner.invoke(app, ["canary", "run", "--exposures-per-arm", "100"])
    assert ok_canary.exit_code == 0

    bad_canary = runner.invoke(
        app, ["canary", "run", "--exposures-per-arm", "100", "--fault", "case_mismatch"]
    )
    assert bad_canary.exit_code == 2
    assert "case-sensitive" in bad_canary.output.lower()

    green_gate = runner.invoke(
        app, ["gate", "checkout-redesign", "--preset", "cleared_rollout_green"]
    )
    assert green_gate.exit_code == 0

    yellow_gate = runner.invoke(
        app, ["gate", "checkout-redesign", "--preset", "checkout_peeking_yellow"]
    )
    assert yellow_gate.exit_code == 1

    red_gate = runner.invoke(app, ["gate", "checkout-redesign", "--preset", "broken_pipeline_red"])
    assert red_gate.exit_code == 2
