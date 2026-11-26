"""Health and verification report models."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime

from pydantic import BaseModel, Field

from verity import __version__
from verity.models.status import VerificationStatus, aggregate_status


class CheckResult(BaseModel):
    """The result of one verification check."""

    name: str = Field(min_length=1)
    status: VerificationStatus
    summary: str = Field(min_length=1)
    required: bool = True
    details: dict[str, str] = Field(default_factory=dict)

    @property
    def effective_status(self) -> VerificationStatus:
        """Status used for aggregation.

        A failed or unknown *optional* check is capped at YELLOW so it can warn but not block.
        """
        if not self.required and self.status in (
            VerificationStatus.RED,
            VerificationStatus.UNKNOWN,
        ):
            return VerificationStatus.YELLOW
        return self.status


class VerificationReport(BaseModel):
    """A set of checks and their combined status."""

    status: VerificationStatus
    checks: list[CheckResult]
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def from_checks(cls, checks: Iterable[CheckResult]) -> VerificationReport:
        check_list = list(checks)
        return cls(
            status=aggregate_status(c.effective_status for c in check_list),
            checks=check_list,
        )


class HealthReport(VerificationReport):
    """Response of the ``/health`` endpoint."""

    service: str = "verity"
    version: str = __version__

    @classmethod
    def from_checks(cls, checks: Iterable[CheckResult]) -> HealthReport:
        check_list = list(checks)
        return cls(
            status=aggregate_status(c.effective_status for c in check_list),
            checks=check_list,
        )
