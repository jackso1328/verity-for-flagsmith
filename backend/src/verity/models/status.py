"""Shared verification status model."""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum


class VerificationStatus(StrEnum):
    """Outcome of a verification check.

    GREEN   All required checks ran successfully and passed their configured criteria.
    YELLOW  A warning exists, or evidence is insufficient for a definitive decision.
    RED     A required check identified a material failure.
    UNKNOWN A required data source or integration could not be checked.
    """

    GREEN = "GREEN"
    YELLOW = "YELLOW"
    RED = "RED"
    UNKNOWN = "UNKNOWN"


def aggregate_status(statuses: Iterable[VerificationStatus]) -> VerificationStatus:
    """Combine several statuses into one, never producing GREEN from missing evidence.

    Precedence: RED > UNKNOWN > YELLOW > GREEN. An empty input is UNKNOWN, because
    "nothing was checked" is not evidence of health.
    """
    collected = set(statuses)
    if not collected:
        return VerificationStatus.UNKNOWN
    for status in (
        VerificationStatus.RED,
        VerificationStatus.UNKNOWN,
        VerificationStatus.YELLOW,
    ):
        if status in collected:
            return status
    return VerificationStatus.GREEN
