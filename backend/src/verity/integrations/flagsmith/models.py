"""Parsed Flagsmith concepts used by Verity.

Only fields confirmed in Flagsmith's serializers (`api/experimentation/serializers.py`,
`api/organisations/serializers.py`, `api/projects/serializers.py`, and
`api/environments/serializers.py`) are modelled.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class DataProvenance(StrEnum):
    """Explicit origin of every live value displayed or analysed by Verity."""

    FLAGSMITH_API = "flagsmith_api"
    WAREHOUSE = "warehouse"
    VERITY_CALCULATED = "verity_calculated"
    USER_SUPPLIED = "user_supplied"
    UNAVAILABLE = "unavailable"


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
    last_event_received_at: datetime | None = None


class MultivariateOptionInfo(BaseModel):
    id: int | None = None
    key: str | None = None
    string_value: str | None = None
    integer_value: int | None = None
    boolean_value: bool | None = None
    default_percentage_allocation: float | None = None


class ExperimentFeatureInfo(BaseModel):
    id: int
    name: str
    type: str | None = None
    initial_value: Any = None
    multivariate_options: list[MultivariateOptionInfo] = Field(default_factory=list)


class ExperimentMetricInfo(BaseModel):
    """Metric attachment serialized inside ``ExperimentListSerializer`` / ``DetailSerializer``."""

    id: int | None = None
    metric: int | None = None
    metric_name: str = ""
    aggregation: str = ""
    direction: str = ""
    expected_direction: str = ""


class EnvironmentMetricDefinition(BaseModel):
    """Full metric definition returned by ``GET /api/v1/environments/<key>/experiment-metrics/``."""

    id: int
    name: str
    description: str = ""
    aggregation: str = ""  # occurrence | count | sum | mean
    direction: str = ""  # up | down | informational
    event_name: str | None = None


class RolloutVariantAllocation(BaseModel):
    multivariate_feature_option: int
    percentage_allocation: float


class ExperimentRolloutInfo(BaseModel):
    """Rollout override returned on ``ExperimentDetailSerializer.experiment_rollout``."""

    enabled: bool = False
    rollout_percentage: float = 0.0
    multivariate_feature_state_values: list[RolloutVariantAllocation] = Field(default_factory=list)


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
    experiment_rollout: ExperimentRolloutInfo | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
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


class ExposuresEnvelope(BaseModel):
    """Wrapper around ``GET /api/v1/environments/<key>/experiments/<id>/exposures/``."""

    as_of: datetime | None = None
    last_error_at: datetime | None = None
    refresh_requested_at: datetime | None = None
    is_final: bool = False
    excluded_identities: int | None = None
    exposures_by_variant: dict[str, int] = Field(default_factory=dict)
    has_payload: bool = False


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
