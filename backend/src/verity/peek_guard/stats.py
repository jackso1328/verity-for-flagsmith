"""Statistical primitives for Peek Guard (standard library only).

These functions implement classical frequentist formulas for educational A/A simulation:
- Pooled one-sided two-proportion z-test with a minimum expected cell count guard.
- Wilson score confidence interval for an empirical proportion.

They do NOT reproduce Flagsmith's Bayesian experiment engine.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist

from verity.peek_guard.models import WilsonInterval

_STANDARD_NORMAL = NormalDist()
_SQRT_2 = math.sqrt(2.0)

# Minimum expected count in every cell of the 2x2 table (control/treatment x success/failure)
# under the pooled conversion rate before applying the normal approximation.
MIN_EXPECTED_CELL_COUNT: float = 5.0


@dataclass(frozen=True)
class ZTestOutcome:
    """Result of a valid one-sided two-proportion z-test."""

    z_stat: float
    p_value_one_sided: float


def one_sided_two_proportion_z_test(
    control_conversions: int,
    control_n: int,
    treatment_conversions: int,
    treatment_n: int,
    *,
    min_expected_count: float = MIN_EXPECTED_CELL_COUNT,
) -> ZTestOutcome | None:
    """Test H1: p_treatment > p_control against H0: p_treatment <= p_control.

    Returns ``None`` when sample sizes are non-positive, counts are out of range, variance is
    zero, or the pooled expected count in any cell of the 2x2 contingency table is below
    ``min_expected_count`` (default 5.0), ensuring insufficient-sample looks are never counted
    as statistically significant.
    """
    if control_n <= 0 or treatment_n <= 0:
        return None
    if not (0 <= control_conversions <= control_n) or not (
        0 <= treatment_conversions <= treatment_n
    ):
        raise ValueError("conversion counts must lie between 0 and the arm sample size")

    total_n = control_n + treatment_n
    pooled_rate = (control_conversions + treatment_conversions) / total_n
    if pooled_rate <= 0.0 or pooled_rate >= 1.0:
        return None

    pooled_failure_rate = 1.0 - pooled_rate
    min_expected = min(
        control_n * pooled_rate,
        control_n * pooled_failure_rate,
        treatment_n * pooled_rate,
        treatment_n * pooled_failure_rate,
    )
    if min_expected < min_expected_count:
        return None

    standard_error = math.sqrt(
        pooled_rate * pooled_failure_rate * (1.0 / control_n + 1.0 / treatment_n)
    )
    if standard_error <= 0.0:
        return None

    diff = (treatment_conversions / treatment_n) - (control_conversions / control_n)
    z_stat = diff / standard_error
    # Upper-tail probability 1 - Phi(z) = Phi(-z) = 0.5 * erfc(z / sqrt(2)).
    p_value = 0.5 * math.erfc(z_stat / _SQRT_2)
    return ZTestOutcome(z_stat=z_stat, p_value_one_sided=p_value)


def wilson_confidence_interval(
    successes: int,
    trials: int,
    *,
    confidence: float = 0.95,
) -> WilsonInterval:
    """Compute the two-sided Wilson score interval for ``successes / trials``."""
    if trials <= 0:
        raise ValueError("trials must be at least 1")
    if not (0 <= successes <= trials):
        raise ValueError("successes must lie between 0 and trials")
    if not (0.0 < confidence < 1.0):
        raise ValueError("confidence must lie strictly between 0 and 1")

    z = _STANDARD_NORMAL.inv_cdf(1.0 - (1.0 - confidence) / 2.0)
    z2 = z * z
    n = float(trials)
    p_hat = successes / n

    denom = 1.0 + z2 / n
    center = (p_hat + z2 / (2.0 * n)) / denom
    half_width = (z / denom) * math.sqrt((p_hat * (1.0 - p_hat)) / n + z2 / (4.0 * n * n))

    lower = max(0.0, center - half_width)
    upper = min(1.0, center + half_width)
    return WilsonInterval(lower=lower, upper=upper, confidence=confidence)
