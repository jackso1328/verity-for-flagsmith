"""Pydantic configuration and result models for Peek Guard simulations."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


class PeekSimulationConfig(BaseModel):
    """Validated parameters for a reproducible Monte Carlo A/A simulation."""

    simulations: int = Field(default=5000, ge=1, le=1_000_000)
    baseline_rate: float = Field(default=0.10, gt=0.0, lt=1.0)
    max_n_per_arm: int = Field(default=1000, ge=2, le=10_000_000)
    looks: int = Field(default=10, ge=1, le=10_000)
    alpha: float = Field(default=0.05, gt=0.0, lt=1.0)
    seed: int = Field(default=42)

    @field_validator("simulations", "max_n_per_arm", "looks", "seed", mode="before")
    @classmethod
    def _reject_bool_for_int(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("boolean values are not valid integers")
        return value

    @field_validator("baseline_rate", "alpha", mode="before")
    @classmethod
    def _reject_bool_for_float(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("boolean values are not valid floats")
        return value

    @model_validator(mode="after")
    def _validate_looks_against_sample_size(self) -> PeekSimulationConfig:
        if self.looks > self.max_n_per_arm:
            raise ValueError(
                f"looks ({self.looks}) must not exceed max_n_per_arm ({self.max_n_per_arm})"
            )
        return self


class WilsonInterval(BaseModel):
    """Two-sided Wilson score confidence interval for a binomial proportion."""

    lower: float = Field(ge=0.0, le=1.0)
    upper: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(default=0.95, gt=0.0, lt=1.0)


class PolicyResult(BaseModel):
    """Empirical false-positive summary for one decision policy across all A/A runs."""

    key: str
    label: str
    evaluated_looks: int = Field(ge=1)
    per_look_alpha: float = Field(gt=0.0, lt=1.0)
    false_positives: int = Field(ge=0)
    simulations: int = Field(ge=1)
    empirical_false_positive_rate: float = Field(ge=0.0, le=1.0)
    wilson_95_ci: WilsonInterval


class PeekSimulationResult(BaseModel):
    """Complete output of a Peek Guard Monte Carlo A/A simulation."""

    config: PeekSimulationConfig
    look_schedule: list[int]
    min_expected_cell_count: float
    insufficient_sample_looks: int = Field(ge=0)
    fixed_horizon: PolicyResult
    repeated_peeking: PolicyResult
    bonferroni_peeking: PolicyResult

    @property
    def policies(self) -> tuple[PolicyResult, PolicyResult, PolicyResult]:
        return (self.fixed_horizon, self.repeated_peeking, self.bonferroni_peeking)
