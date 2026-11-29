"""Parsed Flagsmith concepts used by Verity.

Only fields confirmed in Flagsmith's serializers (see docs/FLAGSMITH_INTEGRATION.md) are modelled.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class OrganisationInfo(BaseModel):
    id: int
    name: str


class ProjectInfo(BaseModel):
    id: int
    name: str
    organisation: int | None = None


class EnvironmentInfo(BaseModel):
    """Internal representation of a discovered Flagsmith environment (includes secret api_key)."""

    id: int
    name: str
    api_key: str
    project: int | None = None


class RedactedEnvironmentInfo(BaseModel):
    """Safe representation returned to the frontend (never exposes the raw environment API key)."""

    id: int
    name: str
    project: int | None = None
    key_hint: str
    looks_like_production: bool


class WarehouseConnectionInfo(BaseModel):
    id: int
    warehouse_type: str  # flagsmith | clickhouse | databricks | postgres | snowflake
    status: str  # created | pending_connection | connected | errored
    status_detail: str | None = None
    name: str = ""
    total_events_received: int | None = None
    unique_events_count: int | None = None


class MultivariateOptionInfo(BaseModel):
    id: int | None = None
    key: str | None = None
    string_value: str | None = None
    default_percentage_allocation: float | None = None


class ExperimentFeatureInfo(BaseModel):
    id: int
    name: str
    type: str | None = None
    initial_value: Any = None
    multivariate_options: list[MultivariateOptionInfo] = Field(default_factory=list)


class ExperimentMetricInfo(BaseModel):
    id: int | None = None
    metric: int | None = None
    metric_name: str = ""
    aggregation: str = ""
    direction: str = ""
    expected_direction: str = ""


class ExperimentSummary(BaseModel):
    """Experiment representation returned by Flagsmith's list and detail serializers.

    ``feature`` is an ``int`` in base ``ExperimentSerializer`` and an ``ExperimentFeatureInfo``
    object in ``ExperimentListSerializer`` / ``ExperimentDetailSerializer``.
    """

    id: int
    name: str
    status: str  # created | running | paused | completed
    hypothesis: str = ""
    feature: int | ExperimentFeatureInfo | None = None
    metrics: list[ExperimentMetricInfo] = Field(default_factory=list)
    started_at: datetime | None = None
    ended_at: datetime | None = None

    @property
    def feature_id(self) -> int | None:
        if isinstance(self.feature, int):
            return self.feature
        if isinstance(self.feature, ExperimentFeatureInfo):
            return self.feature.id
        return None

    @property
    def feature_name(self) -> str | None:
        if isinstance(self.feature, ExperimentFeatureInfo):
            return self.feature.name
        return None


class ResultsEnvelope(BaseModel):
    """Wrapper around an experiment's stored results.

    ``payload`` is kept as raw JSON so Verity never fabricates or re-implements Flagsmith's
    Bayesian calculations.
    """

    as_of: datetime | None = None
    last_error_at: datetime | None = None
    refresh_requested_at: datetime | None = None
    is_final: bool = False
    payload: dict[str, Any] | None = None
