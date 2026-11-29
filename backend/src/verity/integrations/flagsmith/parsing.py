"""Pure functions that turn Flagsmith JSON responses into Verity models."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from verity.integrations.flagsmith.errors import FlagsmithParseError
from verity.integrations.flagsmith.models import (
    EnvironmentInfo,
    EnvironmentMetricDefinition,
    ExperimentSummary,
    ExposuresEnvelope,
    OrganisationInfo,
    ProjectInfo,
    RedactedEnvironmentInfo,
    ResultsEnvelope,
    WarehouseConnectionInfo,
)

_PROD_KEYWORDS = ("prod", "production", "live")


def _items(payload: Any, what: str) -> list[Any]:
    """Accept a bare list or a DRF-style paginated ``{"results": [...]}`` object."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("results"), list):
        results: list[Any] = payload["results"]
        return results
    raise FlagsmithParseError(f"Unexpected {what} response shape")


def parse_organisations(payload: Any) -> list[OrganisationInfo]:
    try:
        return [OrganisationInfo.model_validate(item) for item in _items(payload, "organisations")]
    except ValidationError as exc:
        raise FlagsmithParseError(f"Invalid organisation: {exc.error_count()} error(s)") from exc


def parse_projects(payload: Any) -> list[ProjectInfo]:
    try:
        return [ProjectInfo.model_validate(item) for item in _items(payload, "projects")]
    except ValidationError as exc:
        raise FlagsmithParseError(f"Invalid project: {exc.error_count()} error(s)") from exc


def parse_environments(payload: Any) -> list[EnvironmentInfo]:
    try:
        return [EnvironmentInfo.model_validate(item) for item in _items(payload, "environments")]
    except ValidationError as exc:
        raise FlagsmithParseError(f"Invalid environment: {exc.error_count()} error(s)") from exc


def redact_environment(env: EnvironmentInfo) -> RedactedEnvironmentInfo:
    """Strip the secret ``api_key`` before returning environment metadata to clients."""
    tail = env.api_key[-4:] if len(env.api_key) >= 4 else "****"
    is_prod = is_production_like_name(env.name)
    return RedactedEnvironmentInfo(
        id=env.id,
        name=env.name,
        project=env.project,
        key_hint=f"…{tail}",
        looks_like_production=is_prod,
    )


def is_production_like_name(name: str) -> bool:
    lowered = name.strip().lower()
    tokens = lowered.replace("_", "-").replace("/", "-").split("-")
    space_tokens = lowered.split()
    all_tokens = set(tokens) | set(space_tokens)
    return any(
        lowered == kw
        or kw in all_tokens
        or lowered.startswith(f"{kw} ")
        or lowered.startswith(f"{kw}-")
        or lowered.endswith(f"-{kw}")
        for kw in _PROD_KEYWORDS
    )


def parse_warehouse_connections(payload: Any) -> list[WarehouseConnectionInfo]:
    try:
        return [
            WarehouseConnectionInfo.model_validate(item)
            for item in _items(payload, "warehouse connections")
        ]
    except ValidationError as exc:
        raise FlagsmithParseError(
            f"Invalid warehouse connection: {exc.error_count()} error(s)"
        ) from exc


def parse_environment_metrics(payload: Any) -> list[EnvironmentMetricDefinition]:
    """Parse ``GET /api/v1/environments/<key>/experiment-metrics/`` items."""
    raw_items = _items(payload, "experiment metrics")
    parsed: list[EnvironmentMetricDefinition] = []
    for item in raw_items:
        if not isinstance(item, dict):
            raise FlagsmithParseError("Invalid experiment metric entry (expected object)")
        definition = item.get("definition")
        event_name: str | None = None
        if isinstance(definition, dict):
            raw_ev = definition.get("event")
            if isinstance(raw_ev, str) and raw_ev.strip():
                event_name = raw_ev
        try:
            parsed.append(
                EnvironmentMetricDefinition(
                    id=item["id"],
                    name=item.get("name", ""),
                    description=item.get("description") or "",
                    aggregation=item.get("aggregation") or "",
                    direction=item.get("direction") or "",
                    event_name=event_name,
                )
            )
        except (KeyError, ValidationError) as exc:
            raise FlagsmithParseError(f"Invalid experiment metric definition: {exc}") from exc
    return parsed


def parse_experiments(payload: Any) -> list[ExperimentSummary]:
    try:
        return [ExperimentSummary.model_validate(item) for item in _items(payload, "experiments")]
    except ValidationError as exc:
        raise FlagsmithParseError(f"Invalid experiment: {exc.error_count()} error(s)") from exc


def parse_experiment_detail(payload: Any) -> ExperimentSummary:
    if not isinstance(payload, dict):
        raise FlagsmithParseError("Unexpected experiment detail response shape")
    try:
        return ExperimentSummary.model_validate(payload)
    except ValidationError as exc:
        raise FlagsmithParseError(
            f"Invalid experiment detail: {exc.error_count()} error(s)"
        ) from exc


def parse_exposures(payload: Any) -> ExposuresEnvelope:
    """Parse ``GET /api/v1/environments/<key>/experiments/<id>/exposures/``."""
    if not isinstance(payload, dict):
        raise FlagsmithParseError("Unexpected exposures response shape")
    inner: Any = (
        payload["exposures"]
        if "exposures" in payload
        and (payload["exposures"] is None or isinstance(payload["exposures"], dict))
        else payload
    )
    if inner is None:
        return ExposuresEnvelope(has_payload=False)
    if not isinstance(inner, dict):
        raise FlagsmithParseError("Unexpected exposures inner shape")

    raw_payload = inner.get("payload")
    excluded: int | None = None
    totals: dict[str, int] = {}
    has_payload = isinstance(raw_payload, dict)

    if isinstance(raw_payload, dict):
        raw_excl = raw_payload.get("excluded_identities")
        if isinstance(raw_excl, int) and not isinstance(raw_excl, bool):
            excluded = raw_excl
        ts = raw_payload.get("timeseries")
        if isinstance(ts, dict) and isinstance(ts.get("points"), list):
            for pt in ts["points"]:
                if isinstance(pt, dict) and isinstance(pt.get("new_identities"), dict):
                    for v_key, count in pt["new_identities"].items():
                        if isinstance(count, int) and not isinstance(count, bool):
                            totals[str(v_key)] = totals.get(str(v_key), 0) + count

    try:
        return ExposuresEnvelope(
            as_of=inner.get("as_of"),
            last_error_at=inner.get("last_error_at"),
            refresh_requested_at=inner.get("refresh_requested_at"),
            is_final=bool(inner.get("is_final", False)),
            excluded_identities=excluded,
            exposures_by_variant=totals,
            has_payload=has_payload,
        )
    except ValidationError as exc:
        raise FlagsmithParseError(
            f"Invalid exposures envelope: {exc.error_count()} error(s)"
        ) from exc


def parse_results(payload: Any) -> ResultsEnvelope:
    """Parse Flagsmith's results endpoint response.

    Accepts both Flagsmith's live ``{"results": {...} | null}`` wrapper from
    ``ExperimentViewSet.results`` and bare ``{"as_of": ..., "payload": ...}`` objects.
    """
    if not isinstance(payload, dict):
        raise FlagsmithParseError("Unexpected results response shape")
    inner: Any = (
        payload["results"]
        if "results" in payload
        and (payload["results"] is None or isinstance(payload["results"], dict))
        else payload
    )
    if inner is None:
        return ResultsEnvelope(as_of=None, is_final=False, payload=None)
    try:
        return ResultsEnvelope.model_validate(inner)
    except ValidationError as exc:
        raise FlagsmithParseError(
            f"Invalid results envelope: {exc.error_count()} error(s)"
        ) from exc
