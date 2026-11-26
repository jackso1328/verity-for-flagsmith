"""Pure functions that turn Flagsmith JSON responses into Verity models."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from verity.integrations.flagsmith.errors import FlagsmithParseError
from verity.integrations.flagsmith.models import (
    ExperimentSummary,
    ResultsEnvelope,
    WarehouseConnectionInfo,
)


def _items(payload: Any, what: str) -> list[Any]:
    """Accept a bare list or a DRF-style paginated ``{"results": [...]}`` object."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("results"), list):
        results: list[Any] = payload["results"]
        return results
    raise FlagsmithParseError(f"Unexpected {what} response shape")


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


def parse_results(payload: Any) -> ResultsEnvelope:
    if not isinstance(payload, dict):
        raise FlagsmithParseError("Unexpected results response shape")
    try:
        return ResultsEnvelope.model_validate(payload)
    except ValidationError as exc:
        raise FlagsmithParseError(
            f"Invalid results envelope: {exc.error_count()} error(s)"
        ) from exc
