"""Deterministic checkout experiment traffic generator with fault-injection switches."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass

from verity.canary.models import CanarySpec, FaultMode, SyntheticEvent

EXPOSURE_EVENT_NAME = "$flag_exposure"


@dataclass(frozen=True)
class GeneratedCanaryBatch:
    """Ground-truth counts paired with the actual emitted SDK event payload."""

    spec: CanarySpec
    events: list[SyntheticEvent]
    expected_exposures: dict[str, int]
    expected_conversions: dict[str, int]
    emitted_conversion_event_name: str


def _alternate_case(event_name: str) -> str:
    """Flip initial character case to simulate an SDK typo (e.g. purchase -> Purchase)."""
    first = event_name[0]
    if first.islower():
        return first.upper() + event_name[1:]
    if first.isupper():
        return first.lower() + event_name[1:]
    return f"{event_name}_Mismatch"


def generate_canary_batch(
    spec: CanarySpec,
    *,
    now_ms: int | None = None,
) -> GeneratedCanaryBatch:
    """Generate deterministic checkout exposures and conversions with optional fault injection.

    Ground-truth expectations always reflect what a healthy pipeline SHOULD record for ``spec``,
    while ``events`` carry any injected instrumentation fault so Canary can detect the discrepancy.
    """
    rng = random.Random(spec.seed)
    base_ts = now_ms if now_ms is not None else int(time.time() * 1000)

    expected_exposures = {
        spec.control_key: spec.exposures_per_variant,
        spec.treatment_key: spec.exposures_per_variant,
    }
    expected_conversions = {
        spec.control_key: round(spec.exposures_per_variant * spec.control_conversion_rate),
        spec.treatment_key: round(spec.exposures_per_variant * spec.treatment_conversion_rate),
    }

    emitted_event_name = (
        _alternate_case(spec.expected_event_name)
        if spec.fault_mode is FaultMode.CASE_MISMATCH
        else spec.expected_event_name
    )

    events: list[SyntheticEvent] = []
    offset_ms = 0

    for variant_key in (spec.control_key, spec.treatment_key):
        n_visitors = expected_exposures[variant_key]
        n_conversions = expected_conversions[variant_key]
        converting_indices = set(rng.sample(range(n_visitors), k=n_conversions))

        for visitor_idx in range(n_visitors):
            offset_ms += 10
            exposure_id = f"verity_canary_{spec.seed}_{variant_key}_{visitor_idx:04d}"

            # Fault: missing variation key on exposure -> Flagsmith skips unlabelled exposures.
            exposure_value: str | None = (
                "" if spec.fault_mode is FaultMode.MISSING_VARIANT_KEY else variant_key
            )

            events.append(
                SyntheticEvent(
                    event=EXPOSURE_EVENT_NAME,
                    timestamp=base_ts + offset_ms,
                    identifier=exposure_id,
                    feature_name=spec.feature_name,
                    value=exposure_value,
                    metadata={"source": "verity_canary", "synthetic": "true"},
                )
            )

            if visitor_idx in converting_indices:
                # Fault: dropped conversion events (keep only every 5th conversion = 80% drop).
                if spec.fault_mode is FaultMode.DROPPED_EVENTS and (visitor_idx % 5 != 0):
                    continue

                # Fault: conversion sent under anonymous session ID instead of exposure user ID.
                conversion_id = (
                    f"verity_anon_session_{spec.seed}_{variant_key}_{visitor_idx:04d}"
                    if spec.fault_mode is FaultMode.UNIDENTIFIED_CONVERSION
                    else exposure_id
                )
                offset_ms += 5
                events.append(
                    SyntheticEvent(
                        event=emitted_event_name,
                        timestamp=base_ts + offset_ms,
                        identifier=conversion_id,
                        metadata={"source": "verity_canary", "synthetic": "true"},
                    )
                )

    return GeneratedCanaryBatch(
        spec=spec,
        events=events,
        expected_exposures=expected_exposures,
        expected_conversions=expected_conversions,
        emitted_conversion_event_name=emitted_event_name,
    )
