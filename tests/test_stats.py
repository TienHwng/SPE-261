"""S6: full factorial design with replications (allocation of variation, ANOVA) on hand-computed data."""
from __future__ import annotations
import itertools
import math
import random
import unittest

from analysis.stats import crit, factorial

# 2 x 2 with r = 2. Cell means: (a1,b1) 3, (a1,b2) 7, (a2,b1) 6, (a2,b2) 14; every observation is mean ± 1.
CELLS = {("a1", "b1"): [2, 4], ("a1", "b2"): [6, 8], ("a2", "b1"): [5, 7], ("a2", "b2"): [13, 15]}


def term(res, name):
    return next(t for t in res["terms"] if t["name"] == name)


class TestFactorial(unittest.TestCase):
    def test_two_by_two_by_hand(self):
        """
        mu = 30/4 = 7.5. Row means a1 5, a2 10: alpha = -2.5, +2.5. Column means b1 4.5, b2 10.5: beta = -3, +3.
        gamma_11 = 3 - 5 - 4.5 + 7.5 = 1, then -1, -1, +1. N = 8.
        SSA = 4 (2.5^2 + 2.5^2) = 50, SSB = 4 (9 + 9) = 72, SSAB = 2 (1 + 1 + 1 + 1) = 8, SSE = 8 x 1 = 8,
        SST = sum (y - 7.5)^2 = 138 = 50 + 72 + 8 + 8. df 1, 1, 1, 4; MSE = 2; F = 25, 36, 4.
        Effect std. dev. = sqrt(2) sqrt(1/8) = 0.5 for every effect and for mu.
        """
        res = factorial(CELLS, ("A", "B"))
        a, b, ab = term(res, "A"), term(res, "B"), term(res, "A × B")
        self.assertAlmostEqual(res["mu"][0], 7.5)
        self.assertEqual({k: v[0] for k, v in a["effects"].items()}, {("a1",): -2.5, ("a2",): 2.5})
        self.assertEqual({k: v[0] for k, v in b["effects"].items()}, {("b1",): -3.0, ("b2",): 3.0})
        self.assertEqual({k: v[0] for k, v in ab["effects"].items()},
                         {("a1", "b1"): 1.0, ("a1", "b2"): -1.0, ("a2", "b1"): -1.0, ("a2", "b2"): 1.0})
        self.assertEqual([(t["ss"], t["df"]) for t in (a, b, ab)], [(50.0, 1), (72.0, 1), (8.0, 1)])
        self.assertEqual((res["sse"], res["df_e"], res["mse"], res["sst"]), (8.0, 4, 2.0, 138.0))
        self.assertEqual([t["f"] for t in (a, b, ab)], [25.0, 36.0, 4.0])
        for t, share in ((a, 50 / 138), (b, 72 / 138), (ab, 8 / 138)):
            self.assertAlmostEqual(t["share"], share)
        self.assertAlmostEqual(res["share_e"], 8 / 138)
        half = crit(0.975, 4) * 0.5
        self.assertAlmostEqual(a["effects"][("a1",)][1], half)
        self.assertAlmostEqual(ab["effects"][("a2", "b2")][1], half)
        self.assertAlmostEqual(res["mu"][1], half)
        self.assertEqual(sorted(e for _, _, e in res["residuals"]), [-1.0] * 4 + [1.0] * 4)

    def test_three_factors_consistency(self):
        """Anti-bugging, 2 x 3 x 4, r = 3: effects of every term sum to 0 over each of its factors; SST = sum SS + SSE."""
        rng = random.Random(7)
        cells = {k: [rng.gauss(len(k[0]) + k[1] + 10 * k[2], 1.0) for _ in range(3)]
                 for k in itertools.product(("x", "yy"), (1, 2, 4), (0.2, 0.5, 0.8, 0.9))}
        res = factorial(cells, ("m", "c", "rho"))
        self.assertEqual([t["df"] for t in res["terms"]], [1, 2, 3, 2, 3, 6, 6])
        self.assertEqual(res["df_e"], 48)
        for t in res["terms"]:
            for pos in range(len(t["factors"])):
                groups = {}
                for ls, (e, _) in t["effects"].items():
                    rest = ls[:pos] + ls[pos + 1:]
                    groups[rest] = groups.get(rest, 0.0) + e
                self.assertTrue(all(math.isclose(s, 0.0, abs_tol=1e-9) for s in groups.values()), t["name"])
        self.assertAlmostEqual(sum(t["ss"] for t in res["terms"]) + res["sse"], res["sst"], places=9)
        self.assertAlmostEqual(sum(t["share"] for t in res["terms"]) + res["share_e"], 1.0, places=12)

    def test_unbalanced_rejected(self):
        """A missing cell, unequal or single replications cannot be analysed with these formulas."""
        self.assertRaises(ValueError, factorial, {k: v for k, v in CELLS.items() if k != ("a2", "b2")}, ("A", "B"))
        self.assertRaises(ValueError, factorial, {**CELLS, ("a2", "b2"): [13, 15, 14]}, ("A", "B"))
        self.assertRaises(ValueError, factorial, {k: v[:1] for k, v in CELLS.items()}, ("A", "B"))


if __name__ == "__main__":
    unittest.main()
