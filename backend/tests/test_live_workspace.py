"""Mocked and unit tests for Live Flagsmith connection, discovery, results, and Canary safety.

IMPORTANT: HTTP calls in this module use ``httpx.MockTransport`` and are NOT proof of a live
Flagsmith server (live verification runs separately in ``flagsmith-live-smoke.yml``).
"""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from verity.api import create_app
from verity.config import Settings
from verity.integrations.flagsmith.client import FlagsmithClient

pytestmark = pytest.mark.mocked_flagsmith


def _make_app(
    handler: object,
    *,
    settings: Settings | None = None,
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
        live_client_factory=client_factory,
        live_ingest_transport=ingest_transport,
        live_mgmt_transport=transport,
    )
    return TestClient(app)


def test_connect_missing_or_invalid_url_rejected() -> None:
    client = _make_app(lambda r: httpx.Response(200, json=[]))
    r1 = client.post("/api/v1/live/connect", json={"api_url": "", "admin_api_key": "k"})
    assert r1.status_code == 400
    r2 = client.post("/api/v1/live/connect", json={"api_url": "not-http", "admin_api_key": "k"})
    assert r2.status_code == 400
    r3 = client.post(
        "/api/v1/live/connect",
        json={"api_url": "http://flagsmith.local:8000", "admin_api_key": "  "},
    )
    assert r3.status_code == 400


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


def test_connect_permission_failure_returns_red_without_leaking_credentials() -> None:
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
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["connected"] is False
    assert body["connection_status"] == "RED"
    assert "top-secret-token-xyz" not in resp.text


def test_connect_discovers_resources_redacts_env_keys_and_handles_results() -> None:
    def full_handler(req: httpx.Request) -> httpx.Response:
        p = req.url.path
        if p == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if p == "/api/v1/organisations/":
            return httpx.Response(200, json={"results": [{"id": 1, "name": "Acme Org"}]})
        if p == "/api/v1/projects/":
            return httpx.Response(
                200, json=[{"id": 10, "name": "Checkout Platform", "organisation": 1}]
            )
        if p == "/api/v1/environments/":
            if req.url.params.get("project") != "10":
                return httpx.Response(400, json=["Invalid or missing value for project parameter."])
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
        if p == "/api/v1/environments/secret_dev_env_key_9876/warehouse-connections/":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 5,
                        "warehouse_type": "postgres",
                        "status": "connected",
                        "name": "Flagsmith database - Development",
                        "total_events_received": 120,
                    }
                ],
            )
        if p == "/api/v1/environments/secret_dev_env_key_9876/experiments/":
            return httpx.Response(
                200,
                json={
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
                                }
                            ],
                        },
                        {
                            "id": 43,
                            "name": "uncomputed_exp",
                            "status": "created",
                            "hypothesis": "No data yet",
                            "feature": 78,
                            "metrics": [],
                        },
                    ]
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
                    "metrics": [],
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
                            "srm_p_value": 0.82,
                            "metrics": [
                                {
                                    "metric_id": 3,
                                    "variants": {
                                        "control": {"n": 800, "sum": 80.0, "sum_squares": 80.0},
                                        "redesign": {"n": 810, "sum": 98.0, "sum_squares": 98.0},
                                    },
                                    "inference": {
                                        "redesign": {"lift": 0.21, "chance_to_win": 0.91}
                                    },
                                }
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
                    "name": "uncomputed_exp",
                    "status": "created",
                    "hypothesis": "No data yet",
                    "feature": 78,
                    "metrics": [],
                },
            )
        if p == "/api/v1/environments/secret_dev_env_key_9876/experiments/43/results/":
            return httpx.Response(200, json={"results": None})
        if p.startswith("/api/v1/environments/secret_prod_env_key_1111/"):
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    def ingest_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(202, json={"accepted": 40, "rejected": []})

    client = _make_app(full_handler, ingest_handler=ingest_handler)

    # 1. Connect without specifying an environment key (discovers 2 envs, redacts keys)
    conn = client.post(
        "/api/v1/live/connect",
        json={
            "api_url": "http://flagsmith.local:8000",
            "admin_api_key": "super-secret-master-key",
        },
    )
    assert conn.status_code == 200
    assert "super-secret-master-key" not in conn.text
    assert "secret_dev_env_key_9876" not in conn.text
    assert "secret_prod_env_key_1111" not in conn.text
    data = conn.json()
    assert data["connected"] is True
    assert len(data["organisations"]) == 1
    assert len(data["projects"]) == 1
    assert len(data["environments"]) == 2
    assert data["environments"][1]["looks_like_production"] is True

    # 2. Select Development environment (#100) and experiment #42
    sel = client.post("/api/v1/live/select", json={"environment_id": 100, "experiment_id": 42})
    assert sel.status_code == 200
    assert len(sel.json()["experiments"]) == 2

    # 3. Inspect #42 (accessible real counts) vs #43 (results: null -> not accessible)
    exp42 = client.get("/api/v1/live/experiments/42")
    assert exp42.status_code == 200
    assert exp42.json()["results_accessible"] is True
    assert exp42.json()["can_populate_peek_guard"] is True
    assert exp42.json()["mapped_control_visitors"] == 800
    assert exp42.json()["mapped_treatment_conversions"] == 98

    exp43 = client.get("/api/v1/live/experiments/43")
    assert exp43.status_code == 200
    assert exp43.json()["results_accessible"] is False
    assert "not accessible" in exp43.json()["results_unavailable_reason"].lower()
    assert exp43.json()["variant_counts"] == []

    # 4. Live Overview returns honest non-GREEN status while Live Canary has not been verified
    ov = client.get("/api/v1/live/overview")
    assert ov.status_code == 200
    assert ov.json()["overall_status"] == "UNKNOWN"

    # 5. Guarded Live Canary blocks when confirmation flags are missing
    unconfirmed = client.post(
        "/api/v1/live/canary/run",
        json={"confirm_synthetic_ingestion": False, "confirm_non_production_target": False},
    )
    assert unconfirmed.status_code == 400

    # 6. Guarded Live Canary blocks on Production environment (#101) even if flags are True!
    client.post("/api/v1/live/select", json={"environment_id": 101})
    prod_blocked = client.post(
        "/api/v1/live/canary/run",
        json={"confirm_synthetic_ingestion": True, "confirm_non_production_target": True},
    )
    assert prod_blocked.status_code == 400
    assert "Production" in prod_blocked.json()["detail"]

    # 7. Disconnect wipes session
    disc_resp = client.delete("/api/v1/live/session")
    assert disc_resp.status_code == 200
    assert disc_resp.json()["connected"] is False
