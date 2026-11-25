"""Verification tests of the simulation model (pe7 techniques).

Fast versions of the checks in experiments/verify_simulator.py, plus traces.
Run with:  uv run python -m unittest tests.test_simulation -v
"""
from __future__ import annotations

import unittest

from experiments.workload import Request, make_workload
from simulation.build_model import ModelSettings, run_simulation
from simulation.reference_queue import simulate_reference


def response_ms(row: dict) -> float:
    return row["t_recv_client"] - row["t_send"]


class TestConservationAndLittle(unittest.TestCase):
    def test_every_request_leaves_once(self):
        workload = make_workload(150, 20, 20.0, seed=3)
        result = run_simulation(ModelSettings(num_cpu_servers=2, max_in_system=30), workload)
        self.assertEqual(len(result.rows), len(workload))
        self.assertEqual(sorted(row["req_id"] for row in result.rows), list(range(len(workload))))
        socket = result.lp_stats["socket"]
        self.assertEqual(socket["received"], socket["admitted"] + socket["rejected"])
        self.assertGreater(socket["rejected"], 0)  # overloaded on purpose: c = 2 at rho = 1.5

    def test_littles_law(self):
        workload = make_workload(120, 60, 20.0, seed=4)
        settings = ModelSettings(num_cpu_servers=4, warmup_ms=0.0)
        result = run_simulation(settings, workload)
        # Over the whole run (no warm-up cut, everything finished), the area
        # under N(t) is exactly the sum of the times in the system.
        total_in_system_ms = sum(row["t_reply"] - row["t_send"] for row in result.rows)
        self.assertAlmostEqual(result.mean_in_system * result.end_ms, total_in_system_ms, delta=1.0)


class TestDeterministicTraces(unittest.TestCase):
    def test_single_request_trace(self):
        workload = [Request(req_id=0, send_at_s=1.0, cpu_ms=7.0)]
        settings = ModelSettings(num_cpu_servers=1, network_delay_ms=0.5, read_ms=0.25, cpu_scale=2.0)
        row = run_simulation(settings, workload).rows[0]
        self.assertEqual(row["status"], "OK")
        self.assertAlmostEqual(row["t_send"], 1000.0)
        self.assertAlmostEqual(row["t_recv_server"], 1000.75)     # network 0.5 + read 0.25
        self.assertAlmostEqual(row["t_io_start"], 1000.75)
        self.assertAlmostEqual(row["t_io_done"], 1100.75)         # d_io = 100
        self.assertAlmostEqual(row["t_cpu_start"], 1100.75)
        self.assertAlmostEqual(row["t_cpu_end"], 1114.75)         # 7 ms * scale 2
        self.assertAlmostEqual(row["t_recv_client"], 1115.25)     # network 0.5 back
        # The read happens before t_recv_server, so, as in the real servers, it
        # counts as overhead: 0.5 + 0.5 network + 0.25 read.
        self.assertAlmostEqual(row["net_overhead"], 1.25)

    def test_fifo_on_one_server(self):
        # Two requests finish their I/O 1 ms apart; the second waits for the first.
        workload = [Request(0, 0.000, 10.0), Request(1, 0.001, 10.0)]
        rows = run_simulation(ModelSettings(num_cpu_servers=1, read_on_cpu=False), workload).rows
        self.assertAlmostEqual(rows[0]["t_cpu_start"], 100.0)
        self.assertAlmostEqual(rows[1]["t_cpu_start"], 110.0)
        self.assertAlmostEqual(rows[1]["t_cpu_start"] - rows[1]["t_io_done"], 9.0)

    def test_two_servers_work_in_parallel(self):
        workload = [Request(0, 0.000, 10.0), Request(1, 0.001, 10.0)]
        rows = run_simulation(ModelSettings(num_cpu_servers=2, read_on_cpu=False), workload).rows
        self.assertAlmostEqual(rows[1]["t_cpu_start"], rows[1]["t_io_done"])

    def test_thread_pool_holds_a_thread_during_io(self):
        # One thread: the second request cannot even start its I/O until the
        # first one has finished its I/O and its CPU work.
        workload = [Request(0, 0.000, 10.0), Request(1, 0.001, 10.0)]
        rows = run_simulation(ModelSettings(num_cpu_servers=4, num_threads=1, read_on_cpu=False), workload).rows
        self.assertAlmostEqual(rows[1]["t_io_start"], rows[0]["t_cpu_end"])

    def test_admission_rejects_beyond_k(self):
        workload = [Request(i, i * 0.0001, 10.0) for i in range(5)]
        rows = run_simulation(ModelSettings(num_cpu_servers=1, max_in_system=2), workload).rows
        self.assertEqual([row["status"] for row in rows], ["OK", "OK", "REJ", "REJ", "REJ"])


class TestAgainstIndependentCode(unittest.TestCase):
    def test_same_times_as_reference_implementation(self):
        workload = make_workload(160, 20, 20.0, seed=5)
        for compute_first in (False, True):
            settings = ModelSettings(num_cpu_servers=4, read_ms=0.5, compute_first=compute_first)
            rows = run_simulation(settings, workload).rows
            reference = simulate_reference(workload, 4, 100.0, 0.5, settings.max_in_system, compute_first)
            for row in rows:
                self.assertAlmostEqual(response_ms(row), reference[row["req_id"]], delta=0.01)

    def test_compute_first_serves_a_waiting_compute_before_a_read(self):
        # Request 0 computes from about 100 to 150 ms. While it does, request 2
        # arrives (100.5 ms, wants a read) and request 1 finishes its I/O
        # (about 101 ms, wants a compute). At 150 ms the read is the older job.
        workload = [Request(0, 0.000, 50.0), Request(1, 0.001, 10.0), Request(2, 0.1005, 10.0)]
        fifo = run_simulation(ModelSettings(num_cpu_servers=1, read_ms=0.5), workload).rows
        first = run_simulation(ModelSettings(num_cpu_servers=1, read_ms=0.5, compute_first=True), workload).rows
        self.assertLessEqual(fifo[2]["t_recv_server"], fifo[1]["t_cpu_start"])  # FIFO: the older read goes first
        self.assertGreater(first[2]["t_recv_server"], first[1]["t_cpu_end"])    # compute first: the read waits


class TestSeedsAndDegeneracy(unittest.TestCase):
    def test_same_seed_same_rows(self):
        a = run_simulation(ModelSettings(num_cpu_servers=2), make_workload(60, 10, 20.0, seed=1)).rows
        b = run_simulation(ModelSettings(num_cpu_servers=2), make_workload(60, 10, 20.0, seed=1)).rows
        self.assertEqual(a, b)

    def test_different_seed_different_rows(self):
        a = make_workload(60, 10, 20.0, seed=1)
        b = make_workload(60, 10, 20.0, seed=2)
        self.assertNotEqual([r.send_at_s for r in a[:10]], [r.send_at_s for r in b[:10]])

    def test_cpu_demands_do_not_depend_on_lambda(self):
        # Common random numbers: request i asks for the same CPU at every rate.
        low = make_workload(10, 30, 20.0, seed=1)
        high = make_workload(40, 30, 20.0, seed=1)
        self.assertEqual([r.cpu_ms for r in low], [r.cpu_ms for r in high[:len(low)]])

    def test_huge_pool_is_no_pool(self):
        workload = make_workload(100, 10, 20.0, seed=2)
        no_pool = run_simulation(ModelSettings(num_cpu_servers=2), workload).rows
        huge_pool = run_simulation(ModelSettings(num_cpu_servers=2, num_threads=100_000), workload).rows
        self.assertEqual(no_pool, huge_pool)


if __name__ == "__main__":
    unittest.main()
