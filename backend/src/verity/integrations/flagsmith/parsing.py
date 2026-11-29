"""Pure functions that turn Flagsmith JSON responses into Verity models."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from verity.integrations.flagsmith.errors import FlagsmithParseError
from verity.integrations.flagsmith.models import (
    EnvironmentInfo,
    ExperimentSummary,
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
    lowered = env.name.strip().lower()
    is_prod = any(
        lowered == kw
        or lowered.startswith(f"{kw} ")
        or lowered.startswith(f"{kw}-")
        or lowered.endswith(f"-{kw}")
        for kw in _PROD_KEYWORDS
    )
    return RedactedEnvironmentInfo(
        id=env.id,
        name=env.name,
        project=env.project,
        key_hint=f"…{tail}",
        looks_like_production=is_prod,
    )


def is_production_like_name(name: str) -> bool:
    lowered = name.strip().lower()
    return any(
        lowered == kw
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
