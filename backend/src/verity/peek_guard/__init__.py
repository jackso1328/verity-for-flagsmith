"""Peek Guard: offline Monte Carlo A/A simulation of repeated-testing false-positive risk."""

from verity.peek_guard.models import (
    PeekSimulationConfig,
    PeekSimulationResult,
    PolicyResult,
    WilsonInterval,
)
from verity.peek_guard.simulator import (
    TrajectoryEvaluation,
    evaluate_trajectory,
    generate_look_schedule,
    run_peek_simulation,
    sample_binomial,
    simulate_aa_trajectory,
)
from verity.peek_guard.stats import (
    MIN_EXPECTED_CELL_COUNT,
    ZTestOutcome,
    one_sided_two_proportion_z_test,
    wilson_confidence_interval,
)

__all__ = [
    "MIN_EXPECTED_CELL_COUNT",
    "PeekSimulationConfig",
    "PeekSimulationResult",
    "PolicyResult",
    "TrajectoryEvaluation",
    "WilsonInterval",
    "ZTestOutcome",
    "evaluate_trajectory",
    "generate_look_schedule",
    "one_sided_two_proportion_z_test",
    "run_peek_simulation",
    "sample_binomial",
    "simulate_aa_trajectory",
    "wilson_confidence_interval",
]
