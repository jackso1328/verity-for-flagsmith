"""Ground-Truth Canary: synthetic pipeline health and live experiment evidence checks."""

from verity.canary.generator import (
    EXPOSURE_EVENT_NAME,
    GeneratedCanaryBatch,
    generate_canary_batch,
)
from verity.canary.models import (
    CanaryDiscrepancy,
    CanaryReport,
    CanarySpec,
    ExecutionMode,
    FaultMode,
    SyntheticEvent,
)
from verity.canary.verifier import (
    ObservedTelemetry,
    emulate_flagsmith_pipeline,
    evaluate_canary_observations,
    inspect_real_experiment_evidence,
    run_live_canary,
    run_sandbox_canary,
    send_events_to_flagsmith,
)

__all__ = [
    "EXPOSURE_EVENT_NAME",
    "CanaryDiscrepancy",
    "CanaryReport",
    "CanarySpec",
    "ExecutionMode",
    "FaultMode",
    "GeneratedCanaryBatch",
    "ObservedTelemetry",
    "SyntheticEvent",
    "emulate_flagsmith_pipeline",
    "evaluate_canary_observations",
    "generate_canary_batch",
    "inspect_real_experiment_evidence",
    "run_live_canary",
    "run_sandbox_canary",
    "send_events_to_flagsmith",
]
