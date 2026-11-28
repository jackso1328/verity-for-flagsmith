"""Data models for Verity's Ground-Truth Canary pipeline verification."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from verity.models import CheckResult, VerificationStatus


class FaultMode(StrEnum):
    """Controlled instrumentation faults for testing whether Canary catches pipeline bugs."""

    NONE = "none"
    CASE_MISMATCH = "case_mismatch"
    MISSING_VARIANT_KEY = "missing_variant_key"
    UNIDENTIFIED_CONVERSION = "unidentified_conversion"
    DROPPED_EVENTS = "dropped_events"


class ExecutionMode(StrEnum):
    """Where Canary traffic was sent and verified.

    LIVE_FLAGSMITH      Sent to a configured self-hosted Flagsmith instance over HTTP.
    SANDBOX_SIMULATION  Evaluated locally against Flagsmith's verified ingestion/join contract
                        (never claims connectivity to a live Flagsmith server).
    """

    LIVE_FLAGSMITH = "live_flagsmith"
    SANDBOX_SIMULATION = "sandbox_simulation"


class CanarySpec(BaseModel):
    """Specification of a deterministic synthetic Canary experiment run."""

    experiment_name: str = Field(default="checkout-canary", min_length=1, max_length=200)
    feature_name: str = Field(default="checkout_design_canary", min_length=1, max_length=200)
    expected_event_name: str = Field(default="purchase", min_length=1, max_length=256)
    control_key: str = Field(default="control", min_length=1, max_length=100)
    treatment_key: str = Field(default="redesign", min_length=1, max_length=100)
    exposures_per_variant: int = Field(default=250, ge=10, le=10_000)
    control_conversion_rate: float = Field(default=0.10, gt=0.0, lt=1.0)
    treatment_conversion_rate: float = Field(default=0.14, gt=0.0, lt=1.0)
    fault_mode: FaultMode = FaultMode.NONE
    seed: int = 42

    @field_validator("exposures_per_variant", "seed", mode="before")
    @classmethod
    def _reject_bool_int(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("boolean values are not valid integers")
        return value

    @model_validator(mode="after")
    def _distinct_variants(self) -> CanarySpec:
        if self.control_key == self.treatment_key:
            raise ValueError("control_key and treatment_key must be distinct")
        return self


class SyntheticEvent(BaseModel):
    """Single SDK event matching Flagsmith's `/api/v1/events/` payload contract.

    Uses opaque synthetic identifiers (`verity_canary_...`) and contains zero personal data.
    """

    event: str = Field(min_length=1, max_length=256)
    timestamp: int = Field(ge=1_577_836_800_000)
    identifier: str | None = Field(default=None, max_length=2000)
    feature_name: str | None = Field(default=None, max_length=2000)
    value: str | None = None
    traits: dict[str, str] | None = None
    metadata: dict[str, str] | None = None


class CanaryDiscrepancy(BaseModel):
    """Structured mismatch between expected ground-truth telemetry and observed telemetry."""

    category: Literal[
        "event_name_mismatch",
        "exposure_loss",
        "conversion_loss",
        "identity_join_mismatch",
        "ingestion_rejection",
    ]
    expected: str
    observed: str
    likely_cause: str


class CanaryReport(BaseModel):
    """Diagnostic report from a Ground-Truth Canary run."""

    mode: ExecutionMode
    status: VerificationStatus
    spec: CanarySpec
    summary: str
    events_generated: int = Field(ge=0)
    events_accepted: int = Field(ge=0)
    events_rejected: int = Field(ge=0)
    expected_exposures: dict[str, int]
    observed_exposures: dict[str, int]
    expected_conversions: dict[str, int]
    observed_attributed_conversions: dict[str, int]
    observed_event_names: list[str] = Field(default_factory=list)
    discrepancies: list[CanaryDiscrepancy] = Field(default_factory=list)
    checks: list[CheckResult] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
