"""Confidence intervals from independent replications, and the t / F distributions.

CI (pe7): mean +- t(1 - alpha/2; r - 1) * s / sqrt(r).

The stdlib has no t or F distribution, so they are computed here from the
regularised incomplete beta function (Numerical Recipes, section 6.4). The
tests compare a few values with published tables.
"""
from __future__ import annotations

import math
import statistics


def _beta_continued_fraction(a: float, b: float, x: float) -> float:
    tiny = 1e-300
    c, d = 1.0, 1 - (a + b) * x / (a + 1)
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        for numerator in (m * (b - m) * x / ((a - 1 + m2) * (a + m2)),
                          -(a + m) * (a + b + m) * x / ((a + m2) * (a + 1 + m2))):
            d = 1 + numerator * d
            d = 1 / (d if abs(d) > tiny else tiny)
            c = 1 + numerator / (c if abs(c) > tiny else tiny)
            h *= d * c
        if abs(d * c - 1) < 1e-14:
            break
    return h


def incomplete_beta(a: float, b: float, x: float) -> float:
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    log_front = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    # The continued fraction converges fast only on one side; use symmetry on the other.
    if x < (a + 1) / (a + b + 2):
        return math.exp(log_front) * _beta_continued_fraction(a, b, x) / a
    return 1 - math.exp(log_front) * _beta_continued_fraction(b, a, 1 - x) / b


def t_cdf(t: float, df: float) -> float:
    tail = 0.5 * incomplete_beta(df / 2, 0.5, df / (df + t * t))
    return 1 - tail if t > 0 else tail


def t_quantile(p: float, df: float) -> float:
    low, high = -1000.0, 1000.0
    for _ in range(200):
        middle = (low + high) / 2
        if t_cdf(middle, df) < p:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def f_survival(f_value: float, df1: float, df2: float) -> float:
    """P(F > f_value): the p-value of an ANOVA F test."""
    if f_value <= 0:
        return 1.0
    return incomplete_beta(df2 / 2, df1 / 2, df2 / (df2 + df1 * f_value))


def mean_ci(values: list[float], level: float = 0.95) -> tuple[float, float]:
    """(mean, half_width). NaN values are dropped; half_width is NaN with < 2 values."""
    values = [v for v in values if not math.isnan(v)]
    if not values:
        return float("nan"), float("nan")
    mean = statistics.fmean(values)
    if len(values) < 2:
        return mean, float("nan")
    t = t_quantile(1 - (1 - level) / 2, len(values) - 1)
    return mean, t * statistics.stdev(values) / math.sqrt(len(values))


def paired_difference_ci(a: dict, b: dict, level: float = 0.95) -> tuple[float, float, int]:
    """CI of mean(a - b) for paired observations (Jain 13.4.1): (mean, half_width, pairs).

    a and b map a replication (its seed) to a value. Only replications present
    in both are paired: rep i of two mechanisms saw the same requests, so the
    difference per rep removes the variation the workload causes.
    """
    common = sorted(set(a) & set(b))
    mean, half = mean_ci([a[rep] - b[rep] for rep in common], level)
    return mean, half, len(common)
