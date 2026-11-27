import httpx
import pytest
from pydantic import SecretStr

from verity.integrations.flagsmith.client import FlagsmithClient
from verity.integrations.flagsmith.errors import (
    FlagsmithAPIError,
    FlagsmithAuthError,
    FlagsmithNotFound,
    FlagsmithParseError,
    FlagsmithUnreachable,
)
from verity.integrations.flagsmith.parsing import (
    parse_experiments,
    parse_results,
    parse_warehouse_connections,
)
from verity.integrations.flagsmith.source import FlagsmithExperimentationSource

# NOTE: All tests in this file use ``httpx.MockTransport`` with hand-written test doubles built
# from Flagsmith's serializers. They are mocked tests and are NOT captured from or proof of a
# running Flagsmith instance.

pytestmark = pytest.mark.mocked_flagsmith


def make_client(handler: httpx.MockTransport | None = None, **kwargs: object) -> FlagsmithClient:
    return FlagsmithClient(
        "http://flagsmith.test:8000",
        SecretStr("the-key"),
        transport=handler,
        **kwargs,  # type: ignore[arg-type]
    )


def test_only_get_requests_are_sent_and_auth_header_is_used() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[])

    client = make_client(httpx.MockTransport(handler))
    client.get_json("/api/v1/environments/abc/experiments/")
    assert [r.method for r in seen] == ["GET"]
    assert seen[0].headers["Authorization"] == "Api-Key the-key"
    assert not hasattr(client, "post")


def test_ping_does_not_send_credentials() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"status": "ok"})

    make_client(httpx.MockTransport(handler)).ping()
    assert seen[0].url.path == "/health"
    assert "Authorization" not in seen[0].headers


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, FlagsmithAuthError),
        (403, FlagsmithAuthError),
        (404, FlagsmithNotFound),
        (500, FlagsmithAPIError),
    ],
)
def test_http_errors_are_translated_without_leaking_the_key(status: int, error: type) -> None:
    client = make_client(httpx.MockTransport(lambda r: httpx.Response(status)))
    with pytest.raises(error) as info:
        client.get_json("/api/v1/x/")
    assert "the-key" not in str(info.value)


def test_connection_failure_is_unreachable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(FlagsmithUnreachable):
        make_client(httpx.MockTransport(handler)).ping()


def test_non_json_body_is_an_api_error() -> None:
    client = make_client(httpx.MockTransport(lambda r: httpx.Response(200, text="<html>")))
    with pytest.raises(FlagsmithAPIError):
        client.get_json("/api/v1/x/")


def test_parse_warehouse_connections_accepts_list_and_paginated() -> None:
    item = {"id": 1, "warehouse_type": "flagsmith", "status": "connected", "name": "db"}
    assert parse_warehouse_connections([item])[0].status == "connected"
    assert parse_warehouse_connections({"results": [item]})[0].id == 1


def test_parse_experiments_and_errors() -> None:
    exps = parse_experiments(
        {"results": [{"id": 3, "name": "e", "status": "running", "feature": 9}]}
    )
    assert exps[0].status == "running"
    with pytest.raises(FlagsmithParseError):
        parse_experiments({"unexpected": True})
    with pytest.raises(FlagsmithParseError):
        parse_experiments([{"id": "not-an-int"}])


def test_parse_results_keeps_payload_raw() -> None:
    env = parse_results({"as_of": "2026-01-01T00:00:00Z", "is_final": False, "payload": {"a": 1}})
    assert env.payload == {"a": 1}
    assert env.as_of is not None
    with pytest.raises(FlagsmithParseError):
        parse_results([])


def test_source_builds_expected_paths() -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(200, json={"results": []})

    source = FlagsmithExperimentationSource(make_client(httpx.MockTransport(handler)), "envkey")
    source.list_warehouse_connections()
    source.list_experiments()
    assert paths == [
        "/api/v1/environments/envkey/warehouse-connections/",
        "/api/v1/environments/envkey/experiments/",
    ]


def test_source_get_results_builds_expected_path() -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(200, json={"as_of": None, "is_final": False, "payload": None})

    with make_client(httpx.MockTransport(handler)) as client:
        source = FlagsmithExperimentationSource(client, "envkey")
        envelope = source.get_results(42)

    assert paths == ["/api/v1/environments/envkey/experiments/42/results/"]
    assert envelope.is_final is False
    assert envelope.payload is None


def test_token_auth_scheme_and_query_params_are_sent() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[])

    client = make_client(httpx.MockTransport(handler), auth_scheme="Token")
    client.get_json("/api/v1/environments/abc/experiments/", params={"status": "running"})
    assert seen[0].headers["Authorization"] == "Token the-key"
    assert seen[0].url.params["status"] == "running"


def test_timeout_is_translated_to_unreachable_without_leaking_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow server", request=request)

    with pytest.raises(FlagsmithUnreachable) as info:
        make_client(httpx.MockTransport(handler)).get_json("/api/v1/x/")
    assert "the-key" not in str(info.value)


def test_parse_warehouse_connections_rejects_malformed_items() -> None:
    with pytest.raises(FlagsmithParseError):
        parse_warehouse_connections({"unexpected": True})
    with pytest.raises(FlagsmithParseError):
        parse_warehouse_connections([{"id": "bad-id", "warehouse_type": "flagsmith"}])
