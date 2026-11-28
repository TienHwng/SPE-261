"""S1: samplers, seeds, grid, quantile, CSV roundtrip, summarize on hand-computed data."""
from __future__ import annotations
import math
import tempfile
import unittest
from pathlib import Path

from common.records import Row, quantile, read_csv, summarize, write_csv
from common.rng import ExpSampler
from common.spec import Cell, grid, lam_of, load_config, stream_seed


def row(t_send, recv, io_end, cpu_start, cpu_end, reply, recv_client, rid=0, c=1):
    return Row("m", c, 10.0, 1, rid, t_send, recv, cpu_start, cpu_end, reply, recv_client, io_end)


class TestSamplers(unittest.TestCase):
    def test_exp_mean(self):
        """Mean of exp(a) is a (inverse transform)."""
        s = ExpSampler(20.0, stream_seed("service", 1))
        m = sum(s() for _ in range(200_000)) / 200_000
        self.assertAlmostEqual(m, 20.0, delta=0.2)

    def test_seed_rules(self):
        """Seeds are odd, non-zero, one seed per stream and rep, reproducible."""
        seeds = {stream_seed(s, r) for s in ("arrival", "service", "io") for r in range(1, 50)}
        self.assertEqual(len(seeds), 147)
        self.assertTrue(all(x % 2 == 1 and x != 0 for x in seeds))
        self.assertRaises(ValueError, ExpSampler, 1.0, 0)
        self.assertRaises(ValueError, ExpSampler, 1.0, 4)
        a, b = ExpSampler(1.0, 7), ExpSampler(1.0, 7)
        self.assertEqual([a() for _ in range(5)], [b() for _ in range(5)])


class TestGrid(unittest.TestCase):
    def test_grid_matches_prompt(self):
        """Full-factorial grid: lam = rho_offered c mu, 36 cells per rep."""
        cfg = load_config()
        cells = list(grid(cfg))
        self.assertEqual(len(cells), 36 * cfg["reps"])
        self.assertEqual([lam_of(cfg, 2, r) for r in cfg["rho_offered_levels"]], [20, 50, 80, 90])
        self.assertEqual([lam_of(cfg, 8, r) for r in cfg["rho_offered_levels"]], [80, 200, 320, 360])
        self.assertAlmostEqual(Cell("x", 4, 160, 1).rho_offered(50.0), 0.8)
        self.assertEqual(Cell("x", 1, 10.0, 2).csv_name(), "x_c1_l10_r2.csv")


class TestRecords(unittest.TestCase):
    def test_quantile(self):
        """Quantile = element [(n-1)a+1], half rounds down."""
        xs = list(range(10, 0, -1))
        self.assertEqual(quantile(xs, 0.5), 5)      # 5.5 -> 5
        self.assertEqual(quantile(xs, 0.95), 10)    # 9.55 -> 10
        self.assertEqual(quantile(range(1, 12), 0.9), 10)
        self.assertEqual(quantile([7], 0.95), 7)
        self.assertTrue(math.isnan(quantile([], 0.5)))

    def test_csv_roundtrip(self):
        """CSV schema keeps every stamp; a missing stamp reads back as nan."""
        rows = [row(0.0, 1.0, 101.0, 101.0, 121.0, 121.0, 122.0),
                row(5.5, 6.25, float("nan"), float("nan"), float("nan"), float("nan"), float("nan"), rid=1)]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.csv"
            write_csv(p, rows)
            back = list(read_csv(p))
        self.assertEqual(back[0], rows[0])
        self.assertEqual(back[1][:7], rows[1][:7])
        self.assertTrue(math.isnan(back[1].t_reply))

    def test_summarize_hand_computed(self):
        """w, s, r, throughput and time averages against hand values."""
        rows = [row(0, 1, 101, 101, 121, 121, 122),
                row(10, 11, 111, 121, 141, 141, 142, rid=1),
                row(1500, 1501, 1601, 1601, 1621, 1621, 1622, rid=2)]   # outside the window
        s = summarize(rows, warmup_ms=0, duration_ms=1000, t0=0)
        self.assertEqual((s["n_sent"], s["n_done"]), (2, 2))
        self.assertAlmostEqual(s["throughput"], 2.0)
        self.assertAlmostEqual(s["r_server_mean"], 125.0)
        self.assertEqual(s["r_server_p95"], 130.0)
        self.assertAlmostEqual(s["r_client_mean"], 127.0)
        self.assertAlmostEqual(s["w_mean"], 5.0)
        self.assertAlmostEqual(s["s_mean"], 20.0)
        self.assertAlmostEqual(s["n_mean"], 0.25)       # (120 + 130) / 1000
        self.assertAlmostEqual(s["utilization"], 0.04)  # 40 ms busy / 1000 ms


if __name__ == "__main__":
    unittest.main()
