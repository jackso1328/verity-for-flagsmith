"""Mocked and unit tests for Live Flagsmith connection, discovery, metrics, Canary, and sessions.

IMPORTANT: HTTP calls in this module use ``httpx.MockTransport`` and are NOT proof of a live
Flagsmith server (real containerised Flagsmith verification runs in ``flagsmith-live-smoke.yml``).
"""

from __future__ import annotations

import time
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from verity.api import create_app
from verity.canary import CanarySpec, run_live_canary, run_sandbox_canary
from verity.config import Settings
from verity.integrations.flagsmith.client import FlagsmithClient
from verity.live_session import LiveSessionStore
from verity.models import CheckResult, VerificationStatus
from verity.peek_guard import ExperimentDecisionInput, evaluate_experiment_decision
from verity.verdict import combine_verdict

pytestmark = pytest.mark.mocked_flagsmith


def _make_app(
    handler: object,
    *,
    settings: Settings | None = None,
    session_store: LiveSessionStore | None = None,
    ingest_handler: object | None = None,
) -> TestClient:
    transport = httpx.MockTransport(handler)  # type: ignore[arg-type]
    ingest_transport = (
        httpx.MockTransport(ingest_handler)  # type: ignore[arg-type]
        if ingest_handler is not None
        else transport
    )

    def client_factory(
        base_url: str, api_key: SecretStr, auth_scheme: str, timeout: float
    ) -> FlagsmithClient:
        return FlagsmithClient(
            base_url,
            api_key,
            auth_scheme=auth_scheme,
            timeout=timeout,
            transport=transport,
        )

    app = create_app(
        settings or Settings(_env_file=None),
        session_store=session_store,
        live_client_factory=client_factory,
        live_ingest_transport=ingest_transport,
        live_mgmt_transport=transport,
    )
    return TestClient(app)


def test_connect_missing_invalid_or_credential_embedded_url_rejected() -> None:
    client = _make_app(lambda r: httpx.Response(200, json=[]))
    assert (
        client.post("/api/v1/live/connect", json={"api_url": "", "admin_api_key": "k"}).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/live/connect", json={"api_url": "not-http", "admin_api_key": "k"}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/live/connect",
            json={"api_url": "http://user:pass@flagsmith.local:8000", "admin_api_key": "k"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/live/connect",
            json={"api_url": "http://flagsmith.local:8000", "admin_api_key": "  "},
        ).status_code
        == 400
    )


def test_connect_unreachable_server_returns_red_and_does_not_create_session() -> None:
    def down_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=req)

    client = _make_app(down_handler)
    resp = client.post(
        "/api/v1/live/connect",
        json={
            "api_url": "http://flagsmith.local:8000",
            "admin_api_key": "secret-master-key",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["connected"] is False
    assert body["connection_status"] == "RED"
    assert "secret-master-key" not in resp.text


def test_connect_permission_failure_and_path_redaction_never_leak_secrets() -> None:
    def deny_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(403, json={"detail": "Invalid key"})

    client = _make_app(deny_handler)
    resp = client.post(
        "/api/v1/live/connect",
        json={
            "api_url": "http://flagsmith.local:8000",
            "admin_api_key": "top-secret-token-xyz",
            "environment_key": "secret_env_key_in_url_path",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["connected"] is False
    assert body["connection_status"] == "RED"
    assert "top-secret-token-xyz" not in resp.text
    assert "secret_env_key_in_url_path" not in resp.text


def test_session_expiry_and_malformed_json_responses_handled_cleanly() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        p = req.url.path
        if p == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if p == "/api/v1/organisations/":
            return httpx.Response(200, json=[{"id": 1, "name": "Org"}])
        if p == "/api/v1/projects/":
            return httpx.Response(200, json=[{"id": 10, "name": "Proj", "organisation": 1}])
        if p == "/api/v1/environments/":
            return httpx.Response(
                200,
                json=[{"id": 100, "name": "Dev", "api_key": "env_sec_9999", "project": 10}],
            )
        if p.endswith("/warehouse-connections/"):
            return httpx.Response(200, content=b"NOT_VALID_JSON{{{")
        if p.endswith("/experiments/"):
            return httpx.Response(200, json={"unexpected_shape": 123})
        return httpx.Response(404)

    short_store = LiveSessionStore(ttl_seconds=0.05)
    client = _make_app(handler, session_store=short_store)

    conn = client.post(
        "/api/v1/live/connect",
        json={"api_url": "http://flagsmith.local:8000", "admin_api_key": "adm_k"},
    )
    assert conn.status_code == 200
    assert conn.json()["connected"] is True
    assert "env_sec_9999" not in conn.text
    # Malformed warehouse & experiment responses produce UNKNOWN checks, never crash or GREEN!
    checks_by_name = {c["name"]: c["status"] for c in conn.json()["connection_checks"]}
    assert checks_by_name["warehouse_readable"] == "UNKNOWN"
    assert checks_by_name["experiments_readable"] == "UNKNOWN"

    # Wait for TTL expiry -> session must expire cleanly with 401 on protected routes.
    time.sleep(0.08)
    expired_ov = client.get("/api/v1/live/overview")
    assert expired_ov.status_code == 401


def _multi_resource_flagsmith_handler() -> Any:
    """Representative Flagsmith handler with multiple projects, pagination, and metric types."""

    def handler(req: httpx.Request) -> httpx.Response:
        p = req.url.path
        page = req.url.params.get("page")
        if p == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if p == "/api/v1/organisations/":
            return httpx.Response(200, json={"results": [{"id": 1, "name": "Acme Org"}]})
        if p == "/api/v1/projects/":
            return httpx.Response(
                200,
                json=[
                    {"id": 10, "name": "Checkout Platform", "organisation": 1},
                    {"id": 20, "name": "Search Service", "organisation": 1},
                ],
            )
        if p == "/api/v1/environments/":
            proj = req.url.params.get("project")
            if proj == "10":
                return httpx.Response(
                    200,
                    json={
                        "results": [
                            {
                                "id": 100,
                                "name": "Development",
                                "api_key": "secret_dev_env_key_9876",
                                "project": 10,
                            },
                            {
                                "id": 101,
                                "name": "Production",
                                "api_key": "secret_prod_env_key_1111",
                                "project": 10,
                            },
                        ]
                    },
                )
            if proj == "20":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "id": 200,
                            "name": "Staging",
                            "api_key": "secret_stg_env_key_2222",
                            "project": 20,
                        }
                    ],
                )
            return httpx.Response(400, json=["Invalid or missing value for project parameter."])

        if p == "/api/v1/environments/secret_dev_env_key_9876/warehouse-connections/":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 5,
                        "warehouse_type": "postgres",
                        "status": "connected",
                        "name": "Flagsmith database - Development",
                        "total_events_received": 1620,
                    }
                ],
            )
        if p == "/api/v1/environments/secret_dev_env_key_9876/warehouse-connections/5/events/":
            return httpx.Response(
                200,
                json={
                    "events": ["$flag_exposure", "purchase", "purchase_revenue"],
                    "is_truncated": False,
                },
            )
        if p == "/api/v1/environments/secret_dev_env_key_9876/experiment-metrics/":
            return httpx.Response(
                200,
                json={
                    "count": 2,
                    "next": None,
                    "results": [
                        {
                            "id": 3,
                            "name": "Purchase Conversion",
                            "aggregation": "occurrence",
                            "direction": "up",
                            "definition": {"version": 1, "event": "purchase"},
                        },
                        {
                            "id": 4,
                            "name": "Order Revenue",
                            "aggregation": "sum",
                            "direction": "up",
                            "definition": {"version": 1, "event": "purchase_revenue"},
                        },
                    ],
                },
            )
        if p == "/api/v1/environments/secret_dev_env_key_9876/experiments/":
            if page == "2":
                return httpx.Response(
                    200,
                    json={
                        "count": 2,
                        "next": None,
                        "results": [
                            {
                                "id": 43,
                                "name": "missing_variant_exp",
                                "status": "running",
                                "hypothesis": "Missing treatment arm stats",
                                "feature": {
                                    "id": 78,
                                    "name": "search_ranker",
                                    "type": "MULTIVARIATE",
                                    "initial_value": "v1",
                                    "multivariate_options": [
                                        {"id": 2, "key": "v2", "string_value": "new"}
                                    ],
                                },
                                "metrics": [
                                    {
                                        "id": 10,
                                        "metric": 3,
                                        "metric_name": "Purchase Conversion",
                                        "aggregation": "occurrence",
                                        "direction": "up",
                                        "expected_direction": "increase",
                                    }
                                ],
                            }
                        ],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "count": 2,
                    "next": (
                        "http://flagsmith.local:8000"
                        "/api/v1/environments/secret_dev_env_key_9876/experiments/?page=2"
                    ),
                    "results": [
                        {
                            "id": 42,
                            "name": "checkout_redesign",
                            "status": "running",
                            "hypothesis": "Express checkout increases purchase rate",
                            "feature": {
                                "id": 77,
                                "name": "checkout_flow",
                                "type": "MULTIVARIATE",
                                "initial_value": "control",
                                "multivariate_options": [
                                    {"id": 1, "key": "redesign", "string_value": "v2"}
                                ],
                            },
                            "metrics": [
                                {
                                    "id": 1,
                                    "metric": 3,
                                    "metric_name": "Purchase Conversion",
                                    "aggregation": "occurrence",
                                    "direction": "up",
                                    "expected_direction": "increase",
                                },
                                {
                                    "id": 2,
                                    "metric": 4,
                                    "metric_name": "Order Revenue",
                                    "aggregation": "sum",
                                    "direction": "up",
                                    "expected_direction": "increase",
                                },
                            ],
                        }
                    ],
                },
            )
        if p == "/api/v1/environments/secret_dev_env_key_9876/experiments/42/":
            return httpx.Response(
                200,
                json={
                    "id": 42,
                    "name": "checkout_redesign",
                    "status": "running",
                    "hypothesis": "Express checkout increases purchase rate",
                    "feature": {
                        "id": 77,
                        "name": "checkout_flow",
                        "type": "MULTIVARIATE",
                        "initial_value": "control",
                        "multivariate_options": [
                            {"id": 1, "key": "redesign", "string_value": "v2"}
                        ],
                    },
                    "metrics": [
                        {
                            "id": 1,
                            "metric": 3,
                            "metric_name": "Purchase Conversion",
                            "aggregation": "occurrence",
                            "direction": "up",
                            "expected_direction": "increase",
                        },
                        {
                            "id": 2,
                            "metric": 4,
                            "metric_name": "Order Revenue",
                            "aggregation": "sum",
                            "direction": "up",
                            "expected_direction": "increase",
                        },
                    ],
                    "experiment_rollout": {
                        "enabled": True,
                        "rollout_percentage": 100.0,
                        "multivariate_feature_state_values": [
                            {"multivariate_feature_option": 1, "percentage_allocation": 50.0}
                        ],
                    },
                },
            )
        if p == "/api/v1/environments/secret_dev_env_key_9876/experiments/42/exposures/":
            return httpx.Response(
                200,
                json={
                    "exposures": {
                        "as_of": "2026-11-29T06:00:00Z",
                        "is_final": False,
                        "payload": {
                            "excluded_identities": 0,
                            "timeseries": {
                                "granularity": "hour",
                                "points": [
                                    {
                                        "bucket": "2026-11-29T05:00:00Z",
                                        "new_identities": {"control": 800, "redesign": 810},
                                    }
                                ],
                            },
                        },
                    }
                },
            )
        if p == "/api/v1/environments/secret_dev_env_key_9876/experiments/42/results/":
            return httpx.Response(
                200,
                json={
                    "results": {
                        "as_of": "2026-11-29T06:00:00Z",
                        "is_final": False,
                        "payload": {
                            "srm_p_value": 0.803,
                            "metrics": [
                                {
                                    "metric_id": 3,
                                    "variants": {
                                        "control": {"n": 800, "sum": 80.0, "sum_squares": 80.0},
                                        "redesign": {"n": 810, "sum": 98.0, "sum_squares": 98.0},
                                    },
                                    "inference": {
                                        "redesign": {
                                            "lift": 0.2098,
                                            "ci_low": -0.05,
                                            "ci_high": 0.47,
                                            "chance_to_win": 0.91,
                                        }
                                    },
                                },
                                {
                                    "metric_id": 4,
                                    "variants": {
                                        "control": {
                                            "n": 800,
                                            "sum": 240.0,
                                            "sum_squares": 9800.0,
                                        },
                                        "redesign": {
                                            "n": 810,
                                            "sum": 315.5,
                                            "sum_squares": 14200.0,
                                        },
                                    },
                                    "inference": {
                                        "redesign": {"lift": 0.298, "chance_to_win": 0.88}
                                    },
                                },
                            ],
                        },
                    }
                },
            )
        if p == "/api/v1/environments/secret_dev_env_key_9876/experiments/43/":
            return httpx.Response(
                200,
                json={
                    "id": 43,
                    "name": "missing_variant_exp",
                    "status": "running",
                    "hypothesis": "Missing treatment arm stats",
                    "feature": {
                        "id": 78,
                        "name": "search_ranker",
                        "type": "MULTIVARIATE",
                        "initial_value": "v1",
                        "multivariate_options": [{"id": 2, "key": "v2", "string_value": "new"}],
                    },
                    "metrics": [
                        {
                            "id": 10,
                            "metric": 3,
                            "metric_name": "Purchase Conversion",
                            "aggregation": "occurrence",
                            "direction": "up",
                            "expected_direction": "increase",
                        }
                    ],
                },
            )
        if p == "/api/v1/environments/secret_dev_env_key_9876/experiments/43/exposures/":
            return httpx.Response(200, json={"exposures": None})
        if p == "/api/v1/environments/secret_dev_env_key_9876/experiments/43/results/":
            # Only 'control' present; 'v2' is MISSING and must NOT become 0!
            return httpx.Response(
                200,
                json={
                    "results": {
                        "as_of": "2026-11-29T06:00:00Z",
                        "is_final": False,
                        "payload": {
                            "srm_p_value": None,
                            "metrics": [
                                {
                                    "metric_id": 3,
                                    "variants": {
                                        "control": {"n": 120, "sum": 12.0, "sum_squares": 12.0}
                                    },
                                    "inference": {},
                                }
                            ],
                        },
                    }
                },
            )
        if p.startswith("/api/v1/environments/secret_prod_env_key_1111/"):
            return httpx.Response(200, json=[])
        if p.startswith("/api/v1/environments/secret_stg_env_key_2222/"):
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    return handler


def test_discovery_pagination_metric_validation_provenance_and_missing_variants() -> None:
    client = _make_app(_multi_resource_flagsmith_handler())

    # 1. Connect discovers 2 projects and all 3 environments across both projects
    conn = client.post(
        "/api/v1/live/connect",
        json={"api_url": "http://flagsmith.local:8000", "admin_api_key": "master-secret"},
    )
    assert conn.status_code == 200
    assert "master-secret" not in conn.text
    assert "secret_dev_env_key_9876" not in conn.text
    assert len(conn.json()["projects"]) == 2
    assert len(conn.json()["environments"]) == 3

    # 2. Select Development (#100) -> follows DRF pagination to discover BOTH experiments (#42, #43)
    sel = client.post("/api/v1/live/select", json={"environment_id": 100, "experiment_id": 42})
    assert sel.status_code == 200
    assert [e["id"] for e in sel.json()["experiments"]] == [42, 43]

    # 3. Experiment #42 with Metric #3 (occurrence) -> compatible, exact counts & provenance
    exp_occ = client.get("/api/v1/live/experiments/42?metric_id=3")
    assert exp_occ.status_code == 200
    occ_body = exp_occ.json()
    assert occ_body["can_populate_peek_guard"] is True
    assert occ_body["selected_metric"]["event_name"] == "purchase"
    assert occ_body["selected_metric"]["peek_guard_compatible"] is True
    assert occ_body["mapped_control_visitors"] == 800
    assert occ_body["mapped_control_conversions"] == 80
    assert occ_body["mapped_treatment_visitors"] == 810
    assert occ_body["mapped_treatment_conversions"] == 98
    assert occ_body["expected_treatment_traffic_share"] == pytest.approx(0.5)
    assert occ_body["provenance_summary"]["experiment_results"] == "flagsmith_api"
    assert occ_body["provenance_summary"]["planned_sample_horizon"] == "unavailable"

    # 4. Experiment #42 with Metric #4 (Order Revenue 'sum' = 240.0 on n=800):
    # MUST NOT interpret 240.0 < 800 as 240 binary conversions!
    exp_rev = client.get("/api/v1/live/experiments/42?metric_id=4")
    assert exp_rev.status_code == 200
    rev_body = exp_rev.json()
    assert rev_body["results_accessible"] is True
    assert rev_body["can_populate_peek_guard"] is False
    assert rev_body["selected_metric"]["peek_guard_compatible"] is False
    assert rev_body["selected_metric"]["compatibility_status"] == "unsupported_aggregation"
    assert rev_body["selected_metric"]["variants"][0]["raw_metric_sum"] == 240.0
    assert rev_body["selected_metric"]["variants"][0]["conversion_count"] is None

    # Calling /api/v1/live/peek/evaluate when revenue metric #4 is selected must be rejected!
    client.post("/api/v1/live/select", json={"metric_id": 4})
    bad_peek = client.post(
        "/api/v1/live/peek/evaluate",
        json={"planned_n_per_arm": 1000, "looks_performed": 5},
    )
    assert bad_peek.status_code == 400
    assert "sum" in bad_peek.json()["detail"].lower()

    # 5. Experiment #43 has missing 'v2' variant in results -> kept missing, NEVER coerced to 0!
    exp_missing = client.get("/api/v1/live/experiments/43")
    assert exp_missing.status_code == 200
    miss_body = exp_missing.json()
    assert miss_body["can_populate_peek_guard"] is False
    v2_row = next(v for v in miss_body["selected_metric"]["variants"] if v["variant_key"] == "v2")
    assert v2_row["has_source_stats"] is False
    assert v2_row["exposures_n"] is None
    assert v2_row["raw_metric_sum"] is None
    assert v2_row["provenance"] == "unavailable"


def test_session_persistence_stale_invalidation_and_session_isolation() -> None:
    store = LiveSessionStore()
    handler = _multi_resource_flagsmith_handler()
    client_a = _make_app(handler, session_store=store)
    client_b = _make_app(handler, session_store=store)

    # Session A connects and selects Development + Experiment #42 + Metric #3
    client_a.post(
        "/api/v1/live/connect",
        json={"api_url": "http://flagsmith.local:8000", "admin_api_key": "key-a"},
    )
    client_a.post(
        "/api/v1/live/select",
        json={"environment_id": 100, "experiment_id": 42, "metric_id": 3},
    )

    # Before running Canary or Peek Guard, Overview MUST be UNKNOWN (never invents horizon/looks!)
    ov_initial = client_a.get("/api/v1/live/overview").json()
    assert ov_initial["overall_status"] == "UNKNOWN"
    assert "peek_planned_sample_horizon" in ov_initial["unknown_checks"]
    assert "live_canary_attribution" in ov_initial["unknown_checks"]

    # Run Mode 2 observational inspection + Live Peek Guard with explicit policy
    obs_res = client_a.post("/api/v1/live/canary/inspect")
    assert obs_res.status_code == 200
    assert obs_res.json()["status"] == "GREEN"
    assert obs_res.json()["writes_synthetic_events"] is False

    peek_res = client_a.post(
        "/api/v1/live/peek/evaluate",
        json={"planned_n_per_arm": 1500, "looks_performed": 5, "simulations": 400},
    )
    assert peek_res.status_code == 200
    assert peek_res.json()["status"] == "YELLOW"  # 800 < 1500 planned horizon

    # Overview now remembers both non-stale records -> overall status is YELLOW!
    ov_after = client_a.get("/api/v1/live/overview").json()
    assert ov_after["overall_status"] == "YELLOW"
    assert len(ov_after["verification_records"]) == 2
    assert all(r["stale"] is False for r in ov_after["verification_records"])

    # Session B connects independently -> MUST NOT inherit Session A's verification records!
    client_b.post(
        "/api/v1/live/connect",
        json={"api_url": "http://flagsmith.local:8000", "admin_api_key": "key-b"},
    )
    client_b.post(
        "/api/v1/live/select",
        json={"environment_id": 100, "experiment_id": 42, "metric_id": 3},
    )
    ov_b = client_b.get("/api/v1/live/overview").json()
    assert ov_b["verification_records"] == []
    assert ov_b["overall_status"] == "UNKNOWN"

    # Changing experiment in Session A marks prior observational & Peek Guard records STALE!
    client_a.post("/api/v1/live/select", json={"experiment_id": 43})
    ov_stale = client_a.get("/api/v1/live/overview").json()
    assert all(r["stale"] is True for r in ov_stale["verification_records"])
    assert ov_stale["overall_status"] == "UNKNOWN"


def test_live_canary_unverified_attribution_cannot_produce_green_and_blocks_prod() -> None:
    spec = CanarySpec(exposures_per_variant=15)
    from verity.canary import generate_canary_batch

    expected_len = len(generate_canary_batch(spec).events)

    def ingest_ok(req: httpx.Request) -> httpx.Response:
        return httpx.Response(202, json={"accepted": expected_len, "rejected": []})

    client = _make_app(_multi_resource_flagsmith_handler(), ingest_handler=ingest_ok)
    client.post(
        "/api/v1/live/connect",
        json={"api_url": "http://flagsmith.local:8000", "admin_api_key": "adm"},
    )
    client.post("/api/v1/live/select", json={"environment_id": 100})

    # 1. Missing explicit confirmation -> HTTP 400
    assert (
        client.post(
            "/api/v1/live/canary/run",
            json={"confirm_synthetic_ingestion": True, "confirm_non_production_target": False},
        ).status_code
        == 400
    )

    # 2. Confirmed in Development -> ingestion & warehouse events pass, attribution -> YELLOW!
    can_resp = client.post(
        "/api/v1/live/canary/run",
        json={
            "spec": spec.model_dump(),
            "confirm_synthetic_ingestion": True,
            "confirm_non_production_target": True,
        },
    )
    assert can_resp.status_code == 200
    can_body = can_resp.json()
    assert can_body["status"] == "YELLOW"
    assert can_body["attribution_verified"] is False
    assert (
        can_body["summary"] == "Event ingestion verified; variant-level attribution not verified."
    )
    assert all(c["required"] is True for c in can_body["checks"])

    # 3. Switch to Production (#101) -> blocked even with confirmation flags!
    client.post("/api/v1/live/select", json={"environment_id": 101})
    prod_resp = client.post(
        "/api/v1/live/canary/run",
        json={"confirm_synthetic_ingestion": True, "confirm_non_production_target": True},
    )
    assert prod_resp.status_code == 400

    # Direct Python call to run_live_canary with production-like name also raises ValueError!
    with pytest.raises(ValueError, match="production-like"):
        run_live_canary(
            Settings(_env_file=None),
            spec,
            environment_name="prod-eu-west",
        )


def test_verdict_fails_closed_on_required_unknown_and_surfaces_optional_warnings() -> None:
    sandbox_green_canary = run_sandbox_canary(CanarySpec(exposures_per_variant=100))
    green_peek = evaluate_experiment_decision(
        ExperimentDecisionInput(
            control_visitors=2500,
            control_conversions=250,
            treatment_visitors=2500,
            treatment_conversions=340,
            planned_n_per_arm=2500,
            looks_performed=5,
            simulations=300,
        )
    )
    assert green_peek.status is VerificationStatus.GREEN

    # Inject a required UNKNOWN check -> overall MUST fail closed to UNKNOWN!
    unknown_verdict = combine_verdict(
        sandbox_green_canary,
        green_peek,
        extra_checks=[
            CheckResult(
                name="required_source_missing",
                status=VerificationStatus.UNKNOWN,
                summary="Warehouse unreachable.",
                required=True,
            )
        ],
    )
    assert unknown_verdict.status is VerificationStatus.UNKNOWN
    assert "required_source_missing" in unknown_verdict.unknown_checks

    # Inject an optional YELLOW warning -> overall is YELLOW & surfaces warning in recommendation!
    opt_warn_verdict = combine_verdict(
        sandbox_green_canary,
        green_peek,
        extra_checks=[
            CheckResult(
                name="advisory_drift_note",
                status=VerificationStatus.YELLOW,
                summary="Clock skew warning.",
                required=False,
            )
        ],
    )
    assert opt_warn_verdict.status is VerificationStatus.YELLOW
    assert "Clock skew warning" in opt_warn_verdict.recommendation
