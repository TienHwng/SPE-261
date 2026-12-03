"""Factorial designs with replications (Jain ch. 18 and 22, lecture pe10).

- sign_table_analysis: a 2^k r design. Effects by the sign-table method, the
  allocation of variation (SSA/SST, ..., SSE/SST) and a CI for every effect.
- two_factor_anova: a full a x b design with r replications, with F tests.
"""
from __future__ import annotations

import math
import statistics

from evaluation.analysis.confidence_interval import f_survival, t_quantile


def _term_name(factor_names: list[str], mask: int) -> str:
    names = [factor_names[i] for i in range(len(factor_names)) if mask & (1 << i)]
    return "".join(names) if names else "I"


def sign_table_analysis(factor_names: list[str], replicates: dict[tuple[int, ...], list[float]],
                        level: float = 0.95) -> dict:
    """Analyse a 2^k r design.

    `replicates` maps each corner (a tuple of -1/+1, one per factor) to its r
    measured responses. Returns {"effects": [...], "sse_fraction": ..., ...}.
    """
    k = len(factor_names)
    corners = list(replicates)
    if len(corners) != 2 ** k:
        raise ValueError(f"a 2^{k} design needs {2 ** k} corners, got {len(corners)}")
    r = len(replicates[corners[0]])
    if any(len(values) != r for values in replicates.values()):
        raise ValueError("every corner needs the same number of replications")

    cell_means = {corner: statistics.fmean(values) for corner, values in replicates.items()}
    all_values = [v for values in replicates.values() for v in values]
    grand_mean = statistics.fmean(all_values)
    sst = sum((v - grand_mean) ** 2 for v in all_values)
    sse = sum((v - cell_means[corner]) ** 2 for corner, values in replicates.items() for v in values)

    # Standard error of an effect (Jain 18.4): s_e / sqrt(2^k r), with 2^k (r - 1) degrees of freedom.
    df_error = 2 ** k * (r - 1)
    s_e = math.sqrt(sse / df_error) if df_error > 0 else float("nan")
    s_q = s_e / math.sqrt(2 ** k * r)
    t = t_quantile(1 - (1 - level) / 2, df_error) if df_error > 0 else float("nan")

    effects = []
    for mask in range(2 ** k):
        # Sign of this term at a corner = product of the signs of its factors.
        total = 0.0
        for corner in corners:
            sign = 1
            for i in range(k):
                if mask & (1 << i):
                    sign *= corner[i]
            total += sign * cell_means[corner]
        q = total / 2 ** k
        ss = 2 ** k * r * q * q
        effects.append({
            "term": _term_name(factor_names, mask),
            "effect": q,
            "ci_half_width": t * s_q,
            "significant": abs(q) > t * s_q if mask else True,
            "ss": ss if mask else float("nan"),
            "variation_fraction": ss / sst if mask and sst > 0 else float("nan"),
        })
    return {"effects": effects, "grand_mean": grand_mean, "sst": sst, "sse": sse,
            "sse_fraction": sse / sst if sst > 0 else float("nan"), "replications": r}


def two_factor_anova(data: dict[tuple, list[float]]) -> dict:
    """Two-factor full factorial with replications (Jain ch. 22).

    `data` maps (level_of_A, level_of_B) to the r replicate responses.
    """
    a_levels = sorted({key[0] for key in data}, key=str)
    b_levels = sorted({key[1] for key in data}, key=str)
    r = len(next(iter(data.values())))
    a, b = len(a_levels), len(b_levels)

    all_values = [v for values in data.values() for v in values]
    grand_mean = statistics.fmean(all_values)
    cell_mean = {key: statistics.fmean(values) for key, values in data.items()}
    a_mean = {x: statistics.fmean([cell_mean[(x, y)] for y in b_levels]) for x in a_levels}
    b_mean = {y: statistics.fmean([cell_mean[(x, y)] for x in a_levels]) for y in b_levels}

    ss_a = b * r * sum((a_mean[x] - grand_mean) ** 2 for x in a_levels)
    ss_b = a * r * sum((b_mean[y] - grand_mean) ** 2 for y in b_levels)
    ss_ab = r * sum((cell_mean[(x, y)] - a_mean[x] - b_mean[y] + grand_mean) ** 2
                    for x in a_levels for y in b_levels)
    sse = sum((v - cell_mean[key]) ** 2 for key, values in data.items() for v in values)
    sst = sum((v - grand_mean) ** 2 for v in all_values)

    df_error = a * b * (r - 1)
    mse = sse / df_error
    rows = []
    for name, ss, df in (("A", ss_a, a - 1), ("B", ss_b, b - 1), ("AB", ss_ab, (a - 1) * (b - 1))):
        f_value = (ss / df) / mse if mse > 0 else float("inf")
        rows.append({"term": name, "ss": ss, "df": df, "variation_fraction": ss / sst,
                     "F": f_value, "p_value": f_survival(f_value, df, df_error)})
    rows.append({"term": "error", "ss": sse, "df": df_error, "variation_fraction": sse / sst,
                 "F": float("nan"), "p_value": float("nan")})
    return {"rows": rows, "sst": sst, "grand_mean": grand_mean, "a_levels": a_levels, "b_levels": b_levels}
