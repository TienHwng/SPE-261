"""
Statistics for replicated runs: quantile, CI of independent replications,
batch means, initial data deletion, the unpaired-difference CI, and the
full factorial design with replications (allocation of variation, ANOVA).
"""
from __future__ import annotations
import itertools
import logging
import math
from statistics import NormalDist
from typing import Dict, List, Sequence, Tuple

from common.records import quantile  # noqa: F401  (single implementation, re-exported)

logger = logging.getLogger(__name__)
_warned = False


def mean_var(xs: Sequence[float]) -> Tuple[float, float]:
    """Sample mean and variance 1/(m-1) sum (x - mean)^2."""
    m = len(xs)
    mean = sum(xs) / m
    return mean, (sum((x - mean) ** 2 for x in xs) / (m - 1) if m > 1 else 0.0)


def crit(p: float, df: float) -> float:
    """t_[p; df] when df < 29 (m < 30), else z_p. Without scipy: z with a warning."""
    global _warned
    if df < 29:
        try:
            from scipy.stats import t
            return float(t.ppf(p, df))
        except ImportError:
            if not _warned:
                logger.warning("scipy missing: using z instead of t for m < 30 (CI too narrow)")
                _warned = True
    return NormalDist().inv_cdf(p)


def f_crit(p: float, df1: int, df2: int) -> float:
    """F[p; df1, df2] of the ANOVA F-test (Jain Tables A.6-A.8). Without scipy: nan."""
    try:
        from scipy.stats import f
        return float(f.ppf(p, df1, df2))
    except ImportError:
        return float("nan")


def ci_mean(xs: Sequence[float], alpha: float = 0.05) -> Tuple[float, float]:
    """
    Independent replications: x̿ ± q * sqrt(Var(x̄)/m);
    q = t_[1-alpha/2; m-1] when m < 30. Returns (mean, half width).
    """
    mean, var = mean_var(xs)
    if len(xs) < 2:
        return mean, float("nan")
    return mean, crit(1 - alpha / 2, len(xs) - 1) * math.sqrt(var / len(xs))


def batch_means(xs: Sequence[float], m: int) -> List[float]:
    """Split one run into m batches of equal size n and return the batch means x̄_i."""
    n = len(xs) // m
    return [sum(xs[i * n:(i + 1) * n]) / n for i in range(m)]


def ci_diff_unpaired(a: Sequence[float], b: Sequence[float], alpha: float = 0.05) -> Tuple[float, float]:
    """
    CI of mean(a) - mean(b) for unpaired observations (Jain §13.4; NOT in THEORY.md, requested by the
    phase-2 brief): s = sqrt(s_a^2/n_a + s_b^2/n_b), effective dof
    nu = (s_a^2/n_a + s_b^2/n_b)^2 / [ (s_a^2/n_a)^2/(n_a+1) + (s_b^2/n_b)^2/(n_b+1) ] - 2.
    Returns (difference, half width); 0 inside the CI means no significant difference.
    """
    (ma, va), (mb, vb) = mean_var(a), mean_var(b)
    if len(a) < 2 or len(b) < 2:
        return ma - mb, float("nan")   # no variance estimate from one replication
    ea, eb = va / len(a), vb / len(b)
    if ea + eb == 0:
        return ma - mb, 0.0
    nu = (ea + eb) ** 2 / (ea ** 2 / (len(a) + 1) + eb ** 2 / (len(b) + 1)) - 2
    return ma - mb, crit(1 - alpha / 2, max(nu, 1.0)) * math.sqrt(ea + eb)


def factorial(cells: Dict[Tuple, Sequence[float]], names: Sequence[str], alpha: float = 0.05) -> Dict:
    """
    Full factorial design with r replications: two factors Jain Ch. 22, k factors Ch. 23.
    Model y = mu + main effects + interactions + e. The effect of a term S (a set of factors) at the levels l_S is
        effect_S(l_S) = sum over T subset of S of (-1)^(|S| - |T|) ybar_T(l_T),   ybar_{} = mu,
    ybar_T = mean of the cell means at l_T; so alpha_j = ybar_.j - mu, gamma_ij = ybar_ij - ybar_i. - ybar_.j + mu
    (Jain Table 22.2). SS_S = (N / level combinations of S) sum effect^2, df_S = prod(levels - 1);
    SSE = sum (y - ybar_cell)^2 with df = cells (r - 1); SST = SSY - SS0 = sum (y - mu)^2 = sum SS_S + SSE,
    share = SS / SST (allocation of variation). F = MS_S / MSE. Effect std. dev. s_e sqrt(df_S / N),
    mu std. dev. s_e / sqrt(N) (Jain Table 22.5); CI with t[1 - alpha/2; df_E].
    cells: level tuple -> r observations; every level combination present, the same r >= 2 in every cell.
    """
    k = len(names)
    levels = [sorted({key[i] for key in cells}) for i in range(k)]
    reps = {len(v) for v in cells.values()}
    n_cells = math.prod(len(l) for l in levels)
    if len(cells) != n_cells or len(reps) != 1 or min(reps) < 2:
        raise ValueError(f"unbalanced design: {len(cells)}/{n_cells} cells, replications {sorted(reps)}")
    r = reps.pop()
    n = n_cells * r
    cell_mean = {key: sum(v) / r for key, v in cells.items()}
    mu = sum(cell_mean.values()) / n_cells
    marginal = {(): {(): mu}}
    for size in range(1, k + 1):
        for s in itertools.combinations(range(k), size):
            sums = {}
            for key, m in cell_mean.items():
                sub = tuple(key[i] for i in s)
                sums[sub] = sums.get(sub, 0.0) + m
            per = n_cells / math.prod(len(levels[i]) for i in s)
            marginal[s] = {sub: v / per for sub, v in sums.items()}
    residuals = [(key, cell_mean[key], y - cell_mean[key]) for key, v in cells.items() for y in v]
    sse, df_e = sum(e * e for _, _, e in residuals), n_cells * (r - 1)
    sst = sum((y - mu) ** 2 for v in cells.values() for y in v)
    mse = sse / df_e
    q = crit(1 - alpha / 2, df_e)
    terms = []
    for size in range(1, k + 1):
        for s in itertools.combinations(range(k), size):
            effects = {}
            for ls in itertools.product(*(levels[i] for i in s)):
                effects[ls] = sum((-1) ** (size - len(t)) * marginal[tuple(s[i] for i in t)][tuple(ls[i] for i in t)]
                                  for j in range(size + 1) for t in itertools.combinations(range(size), j))
            df = math.prod(len(levels[i]) - 1 for i in s)
            ss = n / math.prod(len(levels[i]) for i in s) * sum(e * e for e in effects.values())
            hw = q * math.sqrt(mse * df / n)
            terms.append({"name": " × ".join(names[i] for i in s), "factors": s, "ss": ss, "df": df, "ms": ss / df,
                          "f": ss / df / mse if mse > 0 else float("inf"), "share": ss / sst,
                          "effects": {ls: (e, hw) for ls, e in effects.items()}})
    if abs(sum(t["ss"] for t in terms) + sse - sst) > 1e-9 * max(sst, 1.0):
        raise ArithmeticError("SST != sum SS + SSE: effects are wrong")
    return {"names": list(names), "levels": levels, "r": r, "n": n, "mu": (mu, q * math.sqrt(mse / n)),
            "terms": terms, "sse": sse, "df_e": df_e, "mse": mse, "sst": sst, "share_e": sse / sst,
            "residuals": residuals}


def initial_data_deletion(reps: Sequence[Sequence[float]]) -> List[Tuple[int, float, float]]:
    """
    x̄_j over m replications, x̿_l = mean of x̄_{l+1..n}, relative change (x̿_l - x̿)/x̿,
    for l = 0..n-1 in O(m n) with a suffix sum. The knee of the curve is the transient length.
    """
    n = min(len(r) for r in reps)
    xbar = [sum(r[j] for r in reps) / len(reps) for j in range(n)]
    out, tail = [], 0.0
    for l in range(n - 1, -1, -1):
        tail += xbar[l]
        out.append((l, tail / (n - l)))
    overall = out[-1][1]
    return [(l, m, (m - overall) / overall) for l, m in reversed(out)]
