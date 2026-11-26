"""Parsed Flagsmith concepts used by Verity.

Only fields confirmed in Flagsmith's serializers (see docs/FLAGSMITH_INTEGRATION.md) are modelled.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class WarehouseConnectionInfo(BaseModel):
    id: int
    warehouse_type: str  # flagsmith | clickhouse | databricks | postgres | snowflake
    status: str  # created | pending_connection | connected | errored
    status_detail: str | None = None
    name: str = ""
    total_events_received: int | None = None
    unique_events_count: int | None = None


class ExperimentSummary(BaseModel):
    id: int
    name: str
    status: str  # created | running | paused | completed
    feature: int | None = None


class ResultsEnvelope(BaseModel):
    """Wrapper around an experiment's stored results.

    ``payload`` is kept as raw JSON: its exact shape has not been verified against a running
    instance, and Verity must not re-implement Flagsmith's calculations.
    """

    as_of: datetime | None = None
    last_error_at: datetime | None = None
    is_final: bool = False
    payload: dict[str, Any] | None = None
