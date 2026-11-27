import pytest
from fastapi.testclient import TestClient

from verity.api import create_app
from verity.config import Settings
from verity.integrations.flagsmith.errors import FlagsmithUnreachable
from verity.integrations.flagsmith.models import ExperimentSummary, WarehouseConnectionInfo

pytestmark = pytest.mark.mocked_flagsmith


class FakeSource:
    """In-memory test double. It is not evidence that a real Flagsmith works."""

    def __init__(self, status: str = "connected", unreachable: bool = False) -> None:
        self.status = status
        self.unreachable = unreachable

    def ping(self) -> None:
        if self.unreachable:
            raise FlagsmithUnreachable("down")

    def list_warehouse_connections(self) -> list[WarehouseConnectionInfo]:
        if self.status == "none":
            return []
        return [WarehouseConnectionInfo(id=1, warehouse_type="flagsmith", status=self.status)]

    def list_experiments(self) -> list[ExperimentSummary]:
        return [ExperimentSummary(id=1, name="e", status="running")]


def by_name(body: dict[str, object]) -> dict[str, str]:
    return {c["name"]: c["status"] for c in body["checks"]}  # type: ignore[index, union-attr]


def test_health_without_configuration_is_unknown_not_green() -> None:
    client = TestClient(create_app(Settings(_env_file=None)))
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "verity"
    assert body["status"] == "UNKNOWN"
    assert by_name(body)["verity_process"] == "GREEN"
    assert by_name(body)["flagsmith_configuration"] == "UNKNOWN"
    assert by_name(body)["canary_pipeline"] == "UNKNOWN"


def test_shallow_health_makes_no_flagsmith_call(complete_settings: Settings) -> None:
    def explode(_: Settings) -> FakeSource:
        raise AssertionError("shallow /health must not contact Flagsmith")

    body = TestClient(create_app(complete_settings, explode)).get("/health").json()
    assert body["status"] == "UNKNOWN"
    assert by_name(body)["flagsmith_api"] == "UNKNOWN"


def test_deep_health_never_green_while_canary_is_unimplemented(complete_settings: Settings) -> None:
    client = TestClient(create_app(complete_settings, lambda _: FakeSource()))
    body = client.get("/health", params={"deep": "true"}).json()
    statuses = by_name(body)
    assert statuses["flagsmith_api"] == "GREEN"
    assert statuses["warehouse_connection"] == "GREEN"
    assert statuses["experiments_readable"] == "GREEN"
    assert body["status"] == "UNKNOWN"


def test_deep_health_unreachable_flagsmith_is_unknown(complete_settings: Settings) -> None:
    client = TestClient(create_app(complete_settings, lambda _: FakeSource(unreachable=True)))
    statuses = by_name(client.get("/health", params={"deep": "true"}).json())
    assert statuses["flagsmith_api"] == "UNKNOWN"
    assert statuses["warehouse_connection"] == "UNKNOWN"


def test_deep_health_missing_warehouse_is_red(complete_settings: Settings) -> None:
    client = TestClient(create_app(complete_settings, lambda _: FakeSource(status="none")))
    body = client.get("/health", params={"deep": "true"}).json()
    assert by_name(body)["warehouse_connection"] == "RED"
    assert body["status"] == "RED"


def test_deep_health_errored_and_pending_warehouse(complete_settings: Settings) -> None:
    errored = TestClient(create_app(complete_settings, lambda _: FakeSource(status="errored")))
    assert (
        by_name(errored.get("/health", params={"deep": "true"}).json())["warehouse_connection"]
        == "RED"
    )
    pending = TestClient(
        create_app(complete_settings, lambda _: FakeSource(status="pending_connection"))
    )
    assert (
        by_name(pending.get("/health", params={"deep": "true"}).json())["warehouse_connection"]
        == "YELLOW"
    )


def test_deep_health_without_config_skips_live_checks() -> None:
    def explode(_: Settings) -> FakeSource:
        raise AssertionError("must not build a client without configuration")

    body = (
        TestClient(create_app(Settings(_env_file=None), explode))
        .get("/health", params={"deep": "true"})
        .json()
    )
    assert by_name(body)["flagsmith_api"] == "UNKNOWN"
    assert body["status"] == "UNKNOWN"
