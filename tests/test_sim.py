"""S3: verification of scenarios/request_server_sim.py against hand values and theory."""
from __future__ import annotations
import logging
import tempfile
import unittest
from pathlib import Path

from analysis import theory as th
from analysis.stats import batch_means, ci_mean
from common.records import summarize, write_csv
from common.rng import ConstSampler, ExpSampler, Sampler
from common.spec import Cell, stream_seed
from scenarios.request_server_sim import create_request_server_sim, job_rows, run_request_server_sim, trace_values

MU = 0.05  # per ms, s_cpu = 20 ms
logging.getLogger("bkitevsim").setLevel(logging.ERROR)  # framework logs a false WARNING at normal end


class Seq(Sampler):
    """Given variates in order, then a gap longer than any test run (hand-computed cases)."""

    def __init__(self, values):
        self._it = iter(values)

    def __call__(self) -> float:
        return next(self._it, 1e9)


def sim(lam, c, service=None, io=None, rep=1, jobs=10_000, warm=0.1, end_extra=0.0, **model):
    """Run ~`jobs` Poisson arrivals (rate lam per ms); summary over the window after `warm` of the run."""
    end = jobs / lam
    service = service or ExpSampler(1 / MU, stream_seed("service", rep))
    out, checks, _ = run_request_server_sim(ExpSampler(1 / lam, stream_seed("arrival", rep)),
                                            io or ConstSampler(0.0), service, c, end, end + end_extra, **model)
    rows = list(job_rows(out, Cell("sim", c, lam * 1000, rep)))
    return summarize(rows, warm * end, (1 - warm) * end - 1e-9, t0=0.0), checks, out


def rep_ci(lam, c, keys=("r_server_mean",), m=5, **kw):
    """95 % CI of each key over m independent replications."""
    runs = [sim(lam, c, rep=i, end_extra=2000.0, **kw)[0] for i in range(1, m + 1)]
    return [ci_mean([r[k] for r in runs]) for k in keys]


class TestDeterministic(unittest.TestCase):
    def test_single_request(self):
        """One request, constants: r = d_io + s exactly."""
        jobs, checks, _ = run_request_server_sim(ConstSampler(10), ConstSampler(100), ConstSampler(20), 1, 15, 500)
        self.assertEqual((len(jobs), jobs[0].t_reply - jobs[0].t_arrive), (1, 120.0))
        self.assertEqual(checks["jobs_left"], 0)

    def test_hand_computed_queue(self):
        """Arrivals every 5 ms, d_io=100, s=20: c=1 waits 0/15/30/45, c=2 waits 0/0/10/10."""
        for c, waits in ((1, [0, 15, 30, 45]), (2, [0, 0, 10, 10])):
            jobs, _, trace = run_request_server_sim(ConstSampler(5), ConstSampler(100), ConstSampler(20),
                                                    c, 21, 400, trace=True)
            self.assertEqual([j.t_cpu_start - j.t_io_end for j in jobs], waits)
            self.assertEqual([j.t_reply - j.t_arrive for j in jobs], [120 + x for x in waits])
            self.assertEqual([t for t, _, _ in trace], sorted(t for t, _, _ in trace))
            per_job = [[e for _, e, r in trace if r == 0 and e in ("NETWORK_DATA", "IO_DONE", "CPU_DONE")]]
            self.assertEqual(per_job[0], ["NETWORK_DATA", "IO_DONE", "CPU_DONE"])

    def test_ladder_guard_and_jobs_left(self):
        """LadderQueue wrap is refused; a run cut at end_time keeps jobs left = generated - serviced."""
        with self.assertRaises(AssertionError):
            create_request_server_sim(ConstSampler(1), ConstSampler(1), ConstSampler(1), 1, 10, 5000, 1.0)
        for read_on_cpu in (False, True):
            _, checks, _ = sim(0.045, 1, io=ConstSampler(100.0), jobs=3000, net=ConstSampler(1.0),
                               read_on_cpu=read_on_cpu)
            self.assertGreater(checks["jobs_left"], 0)
            self.assertEqual(checks["jobs_left"], checks["inside"])


class TestReadStep(unittest.TestCase):
    """SocketLP (d_net) and the read that waits for a free CPU unit (eventloop, Java) or not (threads)."""

    def run_case(self, arrival, c, read_on_cpu):
        jobs, checks, _ = run_request_server_sim(arrival, ConstSampler(100), ConstSampler(20), c, 250, 600,
                                                 net=ConstSampler(1), read_on_cpu=read_on_cpu)
        self.assertEqual((checks["jobs_left"], checks["max_busy"] <= c), (0, True))
        return ([j.t_recv - j.t_arrive for j in jobs], [j.t_reply - j.t_recv for j in jobs],
                [j.t_reply - j.t_arrive for j in jobs])

    def test_hand_computed_c1(self):
        """
        c=1, sends 55/110/165/220, d_net=1, d_io=100, s=20. Burns run 156-176 and 211-231, so requests 2 and 3
        (ready at 166, 221) are read at 176, 231 when the CPU reads (wait 10 ms), at once otherwise.
        """
        self.assertEqual(self.run_case(ConstSampler(55), 1, True),
                         ([1, 1, 11, 11], [120] * 4, [121, 121, 131, 131]))
        self.assertEqual(self.run_case(ConstSampler(55), 1, False), ([1] * 4, [120] * 4, [121] * 4))

    def test_hand_computed_c2(self):
        """c=2, sends 10/20/125: both units burn over 121-131, so request 2 (ready at 126) is read at 131."""
        self.assertEqual(self.run_case(Seq([10, 10, 105]), 2, True), ([1, 1, 6], [120] * 3, [121, 121, 126]))
        self.assertEqual(self.run_case(Seq([10, 10, 105]), 2, False), ([1] * 3, [120] * 3, [121] * 3))

    def test_net_trace_skips_queued_reads(self):
        """'net' trace keeps t_recv - t_send only when fewer than c CPU stages overlap [t_send, t_recv]."""
        rows = [("m", 1, 10, 1, 0, 99, 100, 200, 220, 220, 220.2, 200),
                ("m", 1, 10, 1, 1, 205, 221, 321, 341, 341, 341.2, 321),    # read waited for the burn 200-220
                ("m", 1, 10, 1, 2, 400, 401.5, 501.5, 521.5, 521.5, 521.7, 501.5)]
        with tempfile.TemporaryDirectory() as d:
            write_csv(Path(d) / "m_c1_l10_r1.csv", rows)
            self.assertEqual(trace_values(Path(d), "m", 1, 10.0, "net"), (1.0, 1.5))


class TestAgainstTheory(unittest.TestCase):
    def assertInCI(self, ci, value):
        mean, half = ci
        self.assertLessEqual(abs(mean - value), half, f"{value:.3f} outside {mean:.3f} ± {half:.3f}")

    def test_mm1_and_mmc(self):
        """d_io = 0: M/M/1 and M/M/c, c = 2, 4, 8 inside the 95 % CI."""
        for c in (1, 2, 4, 8):
            lam = 0.7 * c * MU
            r, w = rep_ci(lam, c, keys=("r_server_mean", "w_mean"))
            self.assertInCI(r, th.mmc(lam, MU, c)["r"])
            self.assertInCI(w, th.mmc(lam, MU, c)["w"])

    def test_mminf_without_cpu(self):
        """I/O node alone with exp(100) delay is M/M/inf: E[r] = 100, E[n] = lam*100."""
        kw = dict(service=ConstSampler(0.0), io=ExpSampler(100.0, stream_seed("io", 1)))
        r, n = rep_ci(0.2, 1, keys=("r_server_mean", "n_mean"), **kw)
        self.assertInCI(r, th.mminf(0.2, 0.01)["r"])
        self.assertInCI(n, th.mminf(0.2, 0.01)["n"])

    def test_tandem(self):
        """Constant d_io + M/M/2: E[r] = d_io + E[r]_MMc (time shift, model assumption)."""
        self.assertInCI(rep_ci(0.07, 2, io=ConstSampler(100.0))[0],
                        th.tandem_delay_then(th.mmc(0.07, MU, 2), 0.07, 100.0)["r"])

    def test_little_and_utilization(self):
        """Little: E[n] = X E[r]; utilization law: U = X S / c, on every summary."""
        for c in (1, 4):
            s, _, _ = sim(0.8 * c * MU, c, io=ConstSampler(100.0), end_extra=2000.0)
            x = s["throughput"] / 1000.0
            self.assertAlmostEqual(s["n_mean"], x * s["r_server_mean"], delta=0.03 * s["n_mean"])
            self.assertAlmostEqual(s["utilization"], x * s["s_mean"] / c, delta=0.03 * s["utilization"])


class TestConsistency(unittest.TestCase):
    def test_continuity(self):
        """Continuity: 1 % more load (same seeds) moves E[r] by a little."""
        a, b = sim(0.035, 1)[0]["r_server_mean"], sim(0.03535, 1)[0]["r_server_mean"]
        self.assertLess(abs(b - a) / a, 0.05)

    def test_degeneracy(self):
        """Degeneracy, extreme values: tiny lam or huge c give w = 0 and r = d_io + s."""
        for lam, c in ((0.0005, 1), (0.3, 64)):
            s = sim(lam, c, service=ConstSampler(20.0), io=ConstSampler(100.0), jobs=2000, end_extra=500)[0]
            self.assertLess(s["w_mean"], 0.5)
            self.assertAlmostEqual(s["r_server_mean"], 120.0 + s["w_mean"], places=6)

    def test_seed_independence(self):
        """Same seed reproduces exactly; 5 seeds give pairwise-overlapping 95 % batch-means CIs."""
        self.assertEqual(repr(sim(0.03, 1, jobs=500)[2]), repr(sim(0.03, 1, jobs=500)[2]))   # nan != nan on 3.13
        cis = []
        for rep in range(1, 6):
            jobs = sim(0.03, 1, rep=rep, jobs=10_000, end_extra=2000.0)[2][1000:]
            cis.append(ci_mean(batch_means([j.t_reply - j.t_arrive for j in jobs], 10)))
        for i, (ma, ha) in enumerate(cis):
            for mb, hb in cis[i + 1:]:
                self.assertLessEqual(abs(ma - mb), ha + hb)


if __name__ == "__main__":
    unittest.main()
