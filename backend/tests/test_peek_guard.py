"""Deterministic unit tests for Peek Guard statistical simulation."""

from __future__ import annotations

import random

import pytest
from typer.testing import CliRunner

from verity.cli.main import app
from verity.peek_guard import (
    MIN_EXPECTED_CELL_COUNT,
    PeekSimulationConfig,
    PeekSimulationResult,
    evaluate_trajectory,
    generate_look_schedule,
    one_sided_two_proportion_z_test,
    run_peek_simulation,
    sample_binomial,
    simulate_aa_trajectory,
    wilson_confidence_interval,
)

pytestmark = pytest.mark.unit

runner = CliRunner()


# --- Input validation --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        {"simulations": 0},
        {"simulations": -5},
        {"simulations": True},
        {"baseline_rate": 0.0},
        {"baseline_rate": 1.0},
        {"baseline_rate": -0.1},
        {"baseline_rate": 1.2},
        {"baseline_rate": False},
        {"max_n_per_arm": 1},
        {"looks": 0},
        {"looks": 11, "max_n_per_arm": 10},
        {"alpha": 0.0},
        {"alpha": 1.0},
        {"alpha": -0.05},
        {"seed": True},
    ],
)
def test_config_rejects_invalid_parameters(bad_kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        PeekSimulationConfig(**bad_kwargs)  # type: ignore[arg-type]


# --- Look schedule generation ------------------------------------------------------------------


def test_generate_look_schedule_even_and_uneven_divisions() -> None:
    assert generate_look_schedule(1000, 10) == [
        100,
        200,
        300,
        400,
        500,
        600,
        700,
        800,
        900,
        1000,
    ]
    assert generate_look_schedule(10, 3) == [3, 6, 10]
    assert generate_look_schedule(50, 1) == [50]
    assert generate_look_schedule(5, 5) == [1, 2, 3, 4, 5]


@pytest.mark.parametrize(("max_n", "looks"), [(2, 1), (2, 2), (17, 5), (103, 12), (500, 7)])
def test_generate_look_schedule_is_strictly_increasing_and_ends_at_max(
    max_n: int, looks: int
) -> None:
    schedule = generate_look_schedule(max_n, looks)
    assert len(schedule) == looks
    assert schedule[0] >= 1
    assert schedule[-1] == max_n
    assert all(a < b for a, b in zip(schedule, schedule[1:], strict=False))


def test_generate_look_schedule_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        generate_look_schedule(1, 1)
    with pytest.raises(ValueError):
        generate_look_schedule(10, 0)
    with pytest.raises(ValueError):
        generate_look_schedule(10, 11)


# --- Statistical helpers & Wilson interval -----------------------------------------------------


def test_z_test_guards_insufficient_sample_and_zero_variance() -> None:
    assert one_sided_two_proportion_z_test(0, 0, 0, 0) is None
    assert one_sided_two_proportion_z_test(0, 100, 0, 100) is None
    assert one_sided_two_proportion_z_test(100, 100, 100, 100) is None
    # Pooled rate = (1 + 4) / 40 = 0.125 -> expected count in each arm = 20 * 0.125 = 2.5 < 5.0.
    assert one_sided_two_proportion_z_test(1, 20, 4, 20) is None
    with pytest.raises(ValueError):
        one_sided_two_proportion_z_test(11, 10, 5, 10)


def test_z_test_direction_and_symmetry() -> None:
    equal = one_sided_two_proportion_z_test(50, 500, 50, 500)
    assert equal is not None
    assert equal.z_stat == pytest.approx(0.0)
    assert equal.p_value_one_sided == pytest.approx(0.5)

    better = one_sided_two_proportion_z_test(100, 1000, 135, 1000)
    worse = one_sided_two_proportion_z_test(135, 1000, 100, 1000)
    assert better is not None and worse is not None
    assert better.z_stat == pytest.approx(-worse.z_stat)
    assert better.p_value_one_sided < 0.01
    assert worse.p_value_one_sided > 0.99
    assert better.p_value_one_sided + worse.p_value_one_sided == pytest.approx(1.0)


def test_wilson_confidence_interval_known_values_and_edge_cases() -> None:
    zero = wilson_confidence_interval(0, 100, confidence=0.95)
    assert zero.lower == 0.0
    assert zero.upper == pytest.approx(0.03699, abs=1e-4)

    full = wilson_confidence_interval(100, 100, confidence=0.95)
    assert full.upper == 1.0
    assert full.lower == pytest.approx(1.0 - zero.upper, abs=1e-6)

    half = wilson_confidence_interval(50, 100, confidence=0.95)
    assert half.lower + half.upper == pytest.approx(1.0)
    assert half.lower == pytest.approx(0.40383, abs=1e-4)
    assert half.upper == pytest.approx(0.59617, abs=1e-4)

    single_zero = wilson_confidence_interval(0, 1)
    single_one = wilson_confidence_interval(1, 1)
    assert 0.0 == single_zero.lower < single_zero.upper <= 1.0
    assert 0.0 <= single_one.lower < single_one.upper == 1.0

    for s, n, conf in [(0, 0, 0.95), (-1, 10, 0.95), (11, 10, 0.95), (5, 10, 0.0), (5, 10, 1.0)]:
        with pytest.raises(ValueError):
            wilson_confidence_interval(s, n, confidence=conf)


def test_sample_binomial_edge_cases_and_bounds() -> None:
    rng = random.Random(123)
    assert sample_binomial(rng, 0, 0.5) == 0
    assert sample_binomial(rng, 200, 0.0) == 0
    assert sample_binomial(rng, 200, 1.0) == 200
    for p in (0.05, 0.5, 0.92):
        draw = sample_binomial(rng, 150, p)
        assert 0 <= draw <= 150


# --- Underlying A/A symmetry & cumulative structure --------------------------------------------


def test_both_arms_share_identical_underlying_conversion_probability_and_accumulate() -> None:
    calls: list[tuple[int, float]] = []

    def spy_sampler(rng: random.Random, n: int, p: float) -> int:
        calls.append((n, p))
        return sample_binomial(rng, n, p)

    schedule = [100, 250, 500]
    rng = random.Random(99)
    c_cum, t_cum = simulate_aa_trajectory(rng, schedule, 0.17, sampler=spy_sampler)

    # Two calls per look (Control then Treatment), each with identical delta_n and p = 0.17.
    assert calls == [
        (100, 0.17),
        (100, 0.17),
        (150, 0.17),
        (150, 0.17),
        (250, 0.17),
        (250, 0.17),
    ]
    assert len(c_cum) == len(t_cum) == 3
    assert c_cum[0] <= c_cum[1] <= c_cum[2]
    assert t_cum[0] <= t_cum[1] <= t_cum[2]


# --- Deterministic policy semantics ------------------------------------------------------------


def test_fixed_horizon_evaluates_only_final_look_when_early_look_spikes() -> None:
    # Look 1 (n=100): Control 10/100 vs Treatment 26/100 -> strong early spike (p ~ 0.0016 < 0.005).
    # Look 2 (n=1000, final): Control 100/1000 vs Treatment 100/1000 -> p = 0.50 (not significant).
    evaluation = evaluate_trajectory(
        control_cumulative=[10, 100],
        treatment_cumulative=[26, 100],
        look_schedule=[100, 1000],
        alpha=0.05,
    )
    assert evaluation.fixed_horizon_fp is False
    assert evaluation.repeated_peeking_fp is True
    assert evaluation.bonferroni_peeking_fp is True
    assert evaluation.insufficient_looks == 0


def test_repeated_peeking_includes_final_look() -> None:
    # Look 1 (n=100): equal 10/100 vs 10/100 (p = 0.50).
    # Look 2 (n=1000, final): Control 100/1000 vs Treatment 130/1000 (z ~ 2.104, p ~ 0.0177 < 0.05).
    evaluation = evaluate_trajectory(
        control_cumulative=[10, 100],
        treatment_cumulative=[10, 130],
        look_schedule=[100, 1000],
        alpha=0.05,
    )
    assert evaluation.fixed_horizon_fp is True
    assert evaluation.repeated_peeking_fp is True
    # For 2 looks, Bonferroni alpha = 0.025, and p ~ 0.0177 < 0.025 -> also True.
    assert evaluation.bonferroni_peeking_fp is True


def test_bonferroni_threshold_divides_alpha_by_number_of_looks() -> None:
    # With 10 looks and alpha=0.05, Bonferroni per-look threshold is 0.005.
    # At final look n=1000: 100/1000 vs 130/1000 has p ~ 0.0177 (0.005 <= p < 0.05).
    schedule = generate_look_schedule(1000, 10)
    control = [n // 10 for n in schedule]
    treatment = [n // 10 for n in schedule[:-1]] + [130]
    evaluation = evaluate_trajectory(control, treatment, schedule, alpha=0.05)
    assert evaluation.fixed_horizon_fp is True
    assert evaluation.repeated_peeking_fp is True
    assert evaluation.bonferroni_peeking_fp is False


def test_insufficient_sample_looks_are_recorded_and_never_counted_significant() -> None:
    # n=10 per arm, 0 vs 4 conversions -> pooled expected = 2.0 < 5.0 -> skipped, not significant.
    evaluation = evaluate_trajectory(
        control_cumulative=[0],
        treatment_cumulative=[4],
        look_schedule=[10],
        alpha=0.05,
        min_expected_count=MIN_EXPECTED_CELL_COUNT,
    )
    assert evaluation.insufficient_looks == 1
    assert evaluation.fixed_horizon_fp is False
    assert evaluation.repeated_peeking_fp is False
    assert evaluation.bonferroni_peeking_fp is False


# --- End-to-end simulation invariants, reproducibility & serialization ------------------------


def test_reproducibility_with_fixed_seed_and_ordering_invariants() -> None:
    config = PeekSimulationConfig(
        simulations=300,
        baseline_rate=0.12,
        max_n_per_arm=600,
        looks=6,
        alpha=0.05,
        seed=2026,
    )
    first = run_peek_simulation(config)
    second = run_peek_simulation(config)
    assert first == second

    # Deterministic set-inclusion relationships that hold on EVERY run regardless of seed:
    # {bonferroni FP} <= {repeated FP} and {fixed_horizon FP} <= {repeated FP}.
    assert first.bonferroni_peeking.false_positives <= first.repeated_peeking.false_positives
    assert first.fixed_horizon.false_positives <= first.repeated_peeking.false_positives
    assert first.bonferroni_peeking.per_look_alpha == pytest.approx(0.05 / 6)

    # JSON round-trip serialization.
    dumped = first.model_dump(mode="json")
    restored = PeekSimulationResult.model_validate(dumped)
    assert restored == first


def test_single_look_makes_all_three_policies_identical() -> None:
    config = PeekSimulationConfig(
        simulations=200,
        baseline_rate=0.15,
        max_n_per_arm=400,
        looks=1,
        alpha=0.05,
        seed=7,
    )
    result = run_peek_simulation(config)
    assert (
        result.fixed_horizon.false_positives
        == result.repeated_peeking.false_positives
        == result.bonferroni_peeking.false_positives
    )
    assert result.bonferroni_peeking.per_look_alpha == pytest.approx(0.05)


# --- CLI integration ---------------------------------------------------------------------------


def test_cli_peek_simulate_help() -> None:
    result = runner.invoke(app, ["peek", "simulate", "--help"])
    assert result.exit_code == 0
    for flag in (
        "--simulations",
        "--baseline-rate",
        "--max-n-per-arm",
        "--looks",
        "--alpha",
        "--seed",
    ):
        assert flag in result.output


def test_cli_peek_simulate_outputs_policies_and_disclaimers() -> None:
    result = runner.invoke(
        app,
        [
            "peek",
            "simulate",
            "--simulations",
            "100",
            "--baseline-rate",
            "0.10",
            "--max-n-per-arm",
            "200",
            "--looks",
            "4",
            "--alpha",
            "0.05",
            "--seed",
            "42",
        ],
    )
    assert result.exit_code == 0
    output = result.output
    assert "Synthetic A/A simulation" in output
    assert "NO true treatment effect" in output
    assert "empirical estimates" in output
    assert "does NOT reproduce" in output
    assert "Bayesian" in output
    assert "Policy A: Fixed-horizon" in output
    assert "Policy B: Repeated unadjusted peeking" in output
    assert "Policy C: Bonferroni-adjusted peeking" in output


@pytest.mark.parametrize(
    "bad_args",
    [
        ["--simulations", "0"],
        ["--baseline-rate", "0"],
        ["--baseline-rate", "1.5"],
        ["--max-n-per-arm", "1"],
        ["--looks", "0"],
        ["--looks", "25", "--max-n-per-arm", "10"],
        ["--alpha", "0"],
        ["--alpha", "1.0"],
    ],
)
def test_cli_peek_simulate_rejects_invalid_options(bad_args: list[str]) -> None:
    result = runner.invoke(app, ["peek", "simulate", *bad_args])
    assert result.exit_code == 2
    assert "Invalid simulation parameters" in result.output
