"""Reproducible Monte Carlo A/A simulator for Peek Guard."""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from verity.peek_guard.models import (
    PeekSimulationConfig,
    PeekSimulationResult,
    PolicyResult,
)
from verity.peek_guard.stats import (
    MIN_EXPECTED_CELL_COUNT,
    one_sided_two_proportion_z_test,
    wilson_confidence_interval,
)

# Chunk size for exact binomial inversion sampling: for q <= 0.5 and m <= 64,
# (1 - q)**m >= 0.5**64 (~5.42e-20), avoiding IEEE-754 float64 underflow.
_BINV_CHUNK_SIZE = 64

BinomialSampler = Callable[[random.Random, int, float], int]


@dataclass(frozen=True)
class TrajectoryEvaluation:
    """Decision outcomes for one cumulative A/A trajectory across all three policies."""

    fixed_horizon_fp: bool
    repeated_peeking_fp: bool
    bonferroni_peeking_fp: bool
    insufficient_looks: int


def generate_look_schedule(max_n_per_arm: int, looks: int) -> list[int]:
    """Generate ``looks`` strictly increasing per-arm sample sizes ending at ``max_n_per_arm``."""
    if max_n_per_arm < 2:
        raise ValueError("max_n_per_arm must be at least 2")
    if looks < 1:
        raise ValueError("looks must be at least 1")
    if looks > max_n_per_arm:
        raise ValueError("looks must not exceed max_n_per_arm")
    return [(k * max_n_per_arm) // looks for k in range(1, looks + 1)]


def _binv_chunk(rng: random.Random, m: int, p: float) -> int:
    """Exact Binomial(m, p) draw via CDF inversion for 0 < m <= 64 and 0 < p < 1."""
    q = p if p <= 0.5 else 1.0 - p
    u = rng.random()
    p0 = (1.0 - q) ** m
    ratio = q / (1.0 - q)
    cdf = p0
    prob = p0
    k = 0
    while u > cdf and k < m:
        k += 1
        prob *= (m - k + 1) * ratio / k
        cdf += prob
    return k if p <= 0.5 else m - k


def sample_binomial(rng: random.Random, n: int, p: float) -> int:
    """Exact Binomial(n, p) draw using only ``random.Random`` from the standard library."""
    if n < 0:
        raise ValueError("n must be non-negative")
    if not (0.0 <= p <= 1.0):
        raise ValueError("p must lie in [0, 1]")
    if n == 0 or p == 0.0:
        return 0
    if p == 1.0:
        return n

    full_chunks, remainder = divmod(n, _BINV_CHUNK_SIZE)
    total = 0
    for _ in range(full_chunks):
        total += _binv_chunk(rng, _BINV_CHUNK_SIZE, p)
    if remainder:
        total += _binv_chunk(rng, remainder, p)
    return total


def simulate_aa_trajectory(
    rng: random.Random,
    look_schedule: Sequence[int],
    baseline_rate: float,
    *,
    sampler: BinomialSampler = sample_binomial,
) -> tuple[list[int], list[int]]:
    """Simulate cumulative conversions for Control and Treatment with identical conversion rate.

    Each scheduled look adds ``delta_n = n_k - n_{k-1}`` new observations per arm, accumulated
    into running totals so successive looks examine cumulative data from the same experiment.
    """
    control_cumulative: list[int] = []
    treatment_cumulative: list[int] = []
    prev_n = 0
    control_total = 0
    treatment_total = 0

    for target_n in look_schedule:
        delta_n = target_n - prev_n
        if delta_n <= 0:
            raise ValueError("look_schedule must be strictly increasing and positive")
        # Both arms use the exact same underlying baseline conversion probability.
        control_total += sampler(rng, delta_n, baseline_rate)
        treatment_total += sampler(rng, delta_n, baseline_rate)
        control_cumulative.append(control_total)
        treatment_cumulative.append(treatment_total)
        prev_n = target_n

    return control_cumulative, treatment_cumulative


def evaluate_trajectory(
    control_cumulative: Sequence[int],
    treatment_cumulative: Sequence[int],
    look_schedule: Sequence[int],
    alpha: float,
    *,
    min_expected_count: float = MIN_EXPECTED_CELL_COUNT,
) -> TrajectoryEvaluation:
    """Evaluate Policy A (final look), Policy B (unadjusted peeking), and Policy C (Bonferroni)."""
    num_looks = len(look_schedule)
    if (
        num_looks == 0
        or len(control_cumulative) != num_looks
        or len(treatment_cumulative) != num_looks
    ):
        raise ValueError("cumulative trajectories must be non-empty and match look_schedule length")

    bonferroni_alpha = alpha / num_looks
    repeated_fp = False
    bonferroni_fp = False
    fixed_fp = False
    insufficient_looks = 0

    for idx, (c_conv, t_conv, n_arm) in enumerate(
        zip(control_cumulative, treatment_cumulative, look_schedule, strict=True)
    ):
        outcome = one_sided_two_proportion_z_test(
            c_conv,
            n_arm,
            t_conv,
            n_arm,
            min_expected_count=min_expected_count,
        )
        if outcome is None:
            insufficient_looks += 1
            continue

        p_val = outcome.p_value_one_sided
        if p_val < alpha:
            repeated_fp = True
        if p_val < bonferroni_alpha:
            bonferroni_fp = True
        if idx == num_looks - 1 and p_val < alpha:
            fixed_fp = True

    return TrajectoryEvaluation(
        fixed_horizon_fp=fixed_fp,
        repeated_peeking_fp=repeated_fp,
        bonferroni_peeking_fp=bonferroni_fp,
        insufficient_looks=insufficient_looks,
    )


def _build_policy_result(
    *,
    key: str,
    label: str,
    evaluated_looks: int,
    per_look_alpha: float,
    false_positives: int,
    simulations: int,
) -> PolicyResult:
    return PolicyResult(
        key=key,
        label=label,
        evaluated_looks=evaluated_looks,
        per_look_alpha=per_look_alpha,
        false_positives=false_positives,
        simulations=simulations,
        empirical_false_positive_rate=false_positives / simulations,
        wilson_95_ci=wilson_confidence_interval(false_positives, simulations, confidence=0.95),
    )


def run_peek_simulation(
    config: PeekSimulationConfig,
    *,
    min_expected_count: float = MIN_EXPECTED_CELL_COUNT,
    sampler: BinomialSampler = sample_binomial,
) -> PeekSimulationResult:
    """Run the reproducible Monte Carlo A/A simulation for all three stopping policies."""
    rng = random.Random(config.seed)
    schedule = generate_look_schedule(config.max_n_per_arm, config.looks)
    num_looks = len(schedule)
    bonferroni_alpha = config.alpha / num_looks

    fixed_fp_count = 0
    repeated_fp_count = 0
    bonferroni_fp_count = 0
    insufficient_total = 0

    for _ in range(config.simulations):
        control_cum, treatment_cum = simulate_aa_trajectory(
            rng,
            schedule,
            config.baseline_rate,
            sampler=sampler,
        )
        evaluation = evaluate_trajectory(
            control_cum,
            treatment_cum,
            schedule,
            config.alpha,
            min_expected_count=min_expected_count,
        )
        if evaluation.fixed_horizon_fp:
            fixed_fp_count += 1
        if evaluation.repeated_peeking_fp:
            repeated_fp_count += 1
        if evaluation.bonferroni_peeking_fp:
            bonferroni_fp_count += 1
        insufficient_total += evaluation.insufficient_looks

    return PeekSimulationResult(
        config=config,
        look_schedule=schedule,
        min_expected_cell_count=min_expected_count,
        insufficient_sample_looks=insufficient_total,
        fixed_horizon=_build_policy_result(
            key="fixed_horizon",
            label="Policy A: Fixed-horizon (final look only)",
            evaluated_looks=1,
            per_look_alpha=config.alpha,
            false_positives=fixed_fp_count,
            simulations=config.simulations,
        ),
        repeated_peeking=_build_policy_result(
            key="repeated_peeking",
            label="Policy B: Repeated unadjusted peeking",
            evaluated_looks=num_looks,
            per_look_alpha=config.alpha,
            false_positives=repeated_fp_count,
            simulations=config.simulations,
        ),
        bonferroni_peeking=_build_policy_result(
            key="bonferroni_peeking",
            label="Policy C: Bonferroni-adjusted peeking",
            evaluated_looks=num_looks,
            per_look_alpha=bonferroni_alpha,
            false_positives=bonferroni_fp_count,
            simulations=config.simulations,
        ),
    )
