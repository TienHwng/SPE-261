"""Tests of the analysis helpers against published values (consistency checks)."""
from __future__ import annotations

import math
import statistics
import unittest

from evaluation.analysis import queueing_formulas as qf
from evaluation.analysis.confidence_interval import f_survival, mean_ci, paired_difference_ci, t_quantile
from evaluation.analysis.factorial_design import sign_table_analysis, two_factor_anova
from evaluation.analysis.run_summary import percentile, summarize_run
from evaluation.experiments.check_compute_first import count_delayed_reads


class TestQueueingFormulas(unittest.TestCase):
    def test_mm1(self):
        result = qf.mm1(lam=0.04, service_ms=20.0)  # rho = 0.8
        self.assertAlmostEqual(result["W"], 100.0)   # s / (1 - rho)
        self.assertAlmostEqual(result["L"], 4.0)

    def test_md1_waits_half_of_mm1(self):
        self.assertAlmostEqual(qf.md1(0.04, 20.0)["Wq"], qf.mm1(0.04, 20.0)["Wq"] / 2)

    def test_erlang_c_known_value(self):
        # c = 2, a = 1: C = (1/2) / (1 + 1 + 1/2) ... = 1/3 (textbook value)
        self.assertAlmostEqual(qf.erlang_c(2, 1.0), 1 / 3)

    def test_mmc_with_one_server_is_mm1(self):
        self.assertAlmostEqual(qf.mmc(0.03, 20.0, 1)["W"], qf.mm1(0.03, 20.0)["W"])

    def test_mmck_with_large_k_is_mmc(self):
        self.assertAlmostEqual(qf.mmck(0.15, 20.0, 4, 400)["W"], qf.mmc(0.15, 20.0, 4)["W"], places=6)

    def test_mm1k_blocking(self):
        # M/M/1/K: P_K = (1 - rho) rho^K / (1 - rho^(K+1))
        rho, k = 0.9, 5
        expected = (1 - rho) * rho ** k / (1 - rho ** (k + 1))
        self.assertAlmostEqual(qf.mmck(0.045, 20.0, 1, k)["P_block"], expected)

    def test_unstable_raises(self):
        with self.assertRaises(ValueError):
            qf.mm1(0.05, 20.0)


class TestDistributions(unittest.TestCase):
    def test_t_table_values(self):
        # Jain, Appendix table A.4 (two-sided 95%)
        for df, value in ((1, 12.706), (2, 4.303), (4, 2.776), (8, 2.306), (30, 2.042)):
            self.assertAlmostEqual(t_quantile(0.975, df), value, places=3)

    def test_f_survival(self):
        # F(0.95; 1, 8) = 5.32 and F(0.95; 3, 16) = 3.24 from the F table
        self.assertAlmostEqual(f_survival(5.318, 1, 8), 0.05, places=3)
        self.assertAlmostEqual(f_survival(3.239, 3, 16), 0.05, places=3)

    def test_mean_ci(self):
        mean, half = mean_ci([1.0, 2.0, 3.0])
        self.assertAlmostEqual(mean, 2.0)
        self.assertAlmostEqual(half, 4.303 * 1.0 / math.sqrt(3), places=3)

    def test_paired_difference_ci_jain_example(self):
        # Jain Example 13.4: six workloads on systems A and B, 90% CI (-7.75, 7.11).
        # The book rounds s to 9.03 before multiplying, hence delta=0.01.
        a = dict(enumerate([5.4, 16.6, 0.6, 1.4, 0.6, 7.3]))
        b = dict(enumerate([19.1, 3.5, 3.4, 2.5, 3.6, 1.7]))
        mean, half, pairs = paired_difference_ci(a, b, level=0.90)
        self.assertEqual(pairs, 6)
        self.assertAlmostEqual(mean - half, -7.75, delta=0.01)
        self.assertAlmostEqual(mean + half, 7.11, delta=0.01)

    def test_paired_difference_ci_pairs_only_common_reps(self):
        mean, half, pairs = paired_difference_ci({1: 10.0, 2: 12.0, 3: 99.0}, {1: 8.0, 2: 9.0})
        self.assertEqual(pairs, 2)
        self.assertAlmostEqual(mean, 2.5)
        self.assertAlmostEqual(half, 12.706 * statistics.stdev([2.0, 3.0]) / math.sqrt(2), places=3)


class TestFactorialDesign(unittest.TestCase):
    def test_sign_table_recovers_known_model(self):
        # y = 10 + 3 xA - 2 xB + 1 xA xB, plus +-0.5 noise that cancels in each cell
        replicates = {}
        for a in (-1, 1):
            for b in (-1, 1):
                y = 10 + 3 * a - 2 * b + a * b
                replicates[(a, b)] = [y - 0.5, y + 0.5]
        result = sign_table_analysis(["A", "B"], replicates)
        effects = {e["term"]: e["effect"] for e in result["effects"]}
        self.assertAlmostEqual(effects["I"], 10)
        self.assertAlmostEqual(effects["A"], 3)
        self.assertAlmostEqual(effects["B"], -2)
        self.assertAlmostEqual(effects["AB"], 1)
        shares = sum(e["variation_fraction"] for e in result["effects"][1:]) + result["sse_fraction"]
        self.assertAlmostEqual(shares, 1.0)

    def test_two_factor_anova_shares_sum_to_one(self):
        data = {("x", 1): [1.0, 1.2], ("x", 2): [2.0, 2.1], ("y", 1): [1.5, 1.4], ("y", 2): [3.0, 3.3]}
        result = two_factor_anova(data)
        self.assertAlmostEqual(sum(row["variation_fraction"] for row in result["rows"]), 1.0)


class TestRunSummary(unittest.TestCase):
    def test_percentile_element_of_pe7(self):
        # [1 + q(n - 1)]-th element: n = 100 gives 95.05 -> 95 and 50.5 -> 51
        values = list(range(1, 101))
        self.assertEqual(percentile(values, 0.95), 95)
        self.assertEqual(percentile(values, 0.50), 51)
        # n = 11: exactly the 1 + 10q-th element, ends included
        values = list(range(11))
        self.assertEqual(percentile(values, 0.0), 0)
        self.assertEqual(percentile(values, 0.9), 9)
        self.assertEqual(percentile(values, 1.0), 10)

    def test_warmup_rows_are_dropped(self):
        def row(t_send, status="OK"):
            return {"status": status, "cpu_ms_req": 10.0, "t_send": t_send, "t_recv_server": t_send,
                    "t_io_start": t_send, "t_io_done": t_send + 100, "t_cpu_start": t_send + 100,
                    "t_cpu_end": t_send + 110, "t_reply": t_send + 110, "t_recv_client": t_send + 111,
                    "net_overhead": 1.0}
        rows = [row(500.0), row(1500.0), row(2500.0, "REJ")]
        summary = summarize_run(rows, warmup_s=1.0, duration_s=3.0)
        self.assertEqual(summary["n_sent"], 2)
        self.assertEqual(summary["n_ok"], 1)
        self.assertAlmostEqual(summary["R_mean_ms"], 111.0)
        self.assertAlmostEqual(summary["not_done_fraction"], 0.5)


class TestComputeFirstCheck(unittest.TestCase):
    @staticmethod
    def request(t_send, t_read, t_io_done, t_cpu_start, status="OK"):
        return {"status": status, "t_send": t_send, "t_recv_server": t_read,
                "t_io_done": t_io_done, "t_cpu_start": t_cpu_start}

    def test_counts_only_delayed_reads_and_waiting_computes(self):
        rows = [
            self.request(0.0, 0.5, 100.5, 100.6),       # read on time: not counted
            self.request(10.0, 20.0, 120.0, 130.0),     # delayed, nothing waits at 20
            self.request(110.0, 125.0, 225.0, 226.0),   # delayed, request 2 waits at 125
            self.request(200.0, 210.0, 310.0, 310.0, status="REJ"),  # not OK: ignored
        ]
        self.assertEqual(count_delayed_reads(rows), (2, 1))

    def test_a_wait_that_ended_before_the_read_does_not_count(self):
        rows = [self.request(0.0, 1.0, 101.0, 105.0),   # waits 101..105
                self.request(100.0, 106.0, 206.0, 206.0)]   # delayed read at 106
        self.assertEqual(count_delayed_reads(rows), (1, 1))


if __name__ == "__main__":
    unittest.main()
