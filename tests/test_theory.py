"""S2: analytical models against slide numbers, degeneracy and Little's law."""
from __future__ import annotations
import unittest

from analysis import theory as th


class TestTheory(unittest.TestCase):
    def test_mm1_slide_example(self):
        """pe6 s.44-45: lam=5, mu=8 gives E[w] = 0.2083."""
        self.assertAlmostEqual(th.mm1(5, 8)["w"], 0.2083, places=4)
        self.assertAlmostEqual(th.mm1(5, 8)["r"], 1 / 3, places=9)

    def test_mmc_degenerates_to_mm1(self):
        """M/M/c with c = 1: C = rho_offered and every formula equals M/M/1."""
        self.assertAlmostEqual(th.erlang_c(1, 40, 50), 0.8)
        for k, v in th.mm1(40, 50).items():
            self.assertAlmostEqual(th.mmc(40, 50, 1)[k], v, places=12)

    def test_mm2_by_hand(self):
        """lam = mu = 1, c = 2: p_0 = 1/3, C = 1/3, E[w] = 1/3."""
        self.assertAlmostEqual(th.erlang_c(2, 1, 1), 1 / 3)
        self.assertAlmostEqual(th.mmc(1, 1, 2)["w"], 1 / 3)

    def test_little_everywhere(self):
        """Little: E[n] = lam E[r] and E[n_q] = lam E[w]; E[r] = E[w] + E[s]."""
        mu = 0.05
        cases = [th.mm1(0.04, mu), th.md1(0.04, mu), th.mminf(0.3, mu)] + \
                [th.mmc(0.9 * c * mu, mu, c) for c in (2, 4, 8)]
        lams = [0.04, 0.04, 0.3] + [0.9 * c * mu for c in (2, 4, 8)]
        for res, lam in zip(cases, lams):
            self.assertAlmostEqual(res["n"], lam * res["r"], places=9)
            self.assertAlmostEqual(res["n_q"], lam * res["w"], places=9)
            self.assertAlmostEqual(res["r"], res["w"] + 1 / mu, places=9)

    def test_md1_below_mm1_and_tandem(self):
        """M/D/1 waits half of M/M/1; tandem adds the constant delay."""
        self.assertAlmostEqual(th.md1(40, 50)["w"], th.mm1(40, 50)["w"] / 2)
        t = th.reference(0.04, 0.05, 2, 100.0, deterministic_service=False)
        self.assertAlmostEqual(t["r"], 100.0 + th.mmc(0.04, 0.05, 2)["r"])
        self.assertIsNone(th.reference(0.04, 0.05, 2, 100.0, deterministic_service=True))

    def test_unstable_rejected(self):
        """Infinite buffer needs rho_offered < 1."""
        self.assertRaises(ValueError, th.mm1, 50, 50)
        self.assertRaises(ValueError, th.mmc, 100, 50, 2)


if __name__ == "__main__":
    unittest.main()
