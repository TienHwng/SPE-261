"""Verification tests of the simulation model (pe7 techniques).

Fast versions of the checks in evaluation/experiments/verify_simulator.py, plus traces.
Run with:  uv run python -m unittest tests.test_simulation -v
"""
from __future__ import annotations

import unittest

from evaluation.experiments.workload import Request, make_workload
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
        self.assertEqual(socket["received"], socket["refused"] + socket["admitted"] + socket["rejected"])
        self.assertGreater(socket["rejected"], 0)  # overloaded on purpose: c = 2 at rho = 1.5

    def test_littles_law(self):
        workload = make_workload(120, 60, 20.0, seed=4)
        settings = ModelSettings(num_cpu_servers=4, warmup_ms=0.0)
        result = run_simulation(settings, workload)
        # Over the whole run (no warm-up cut, everything finished), the area
        # under N(t) is exactly the sum of the times in the system. N counts
        # what K counts: from the read to the reply.
        total_in_system_ms = sum(row["t_reply"] - row["t_recv_server"] for row in result.rows)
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

    def test_k_is_checked_after_the_read(self):
        # Like the real servers, a rejected request is read first (it costs a read).
        workload = [Request(i, i * 0.0001, 10.0) for i in range(3)]
        rows = run_simulation(ModelSettings(num_cpu_servers=1, max_in_system=1, read_ms=2.0), workload).rows
        self.assertEqual([row["status"] for row in rows], ["OK", "REJ", "REJ"])
        self.assertAlmostEqual(rows[1]["t_recv_client"], 4.0)  # waited for read 0, then its own read
        self.assertAlmostEqual(rows[2]["t_recv_client"], 6.0)

    def test_full_backlog_refuses(self):
        # One CPU busy reading for 5 ms; only 2 connections may wait to be read.
        workload = [Request(i, i * 0.0001, 10.0) for i in range(4)]
        rows = run_simulation(ModelSettings(num_cpu_servers=1, read_ms=5.0, backlog=2), workload).rows
        self.assertEqual([row["status"] for row in rows], ["OK", "OK", "REFUSED", "REFUSED"])

    def test_processor_sharing_trace(self):
        # Two 10 ms computes start together on one shared core: each runs at
        # half speed, so both end 20 ms later. On two cores: 10 ms each.
        workload = [Request(0, 0.0, 10.0), Request(1, 0.0, 10.0)]
        one = run_simulation(ModelSettings(num_cpu_servers=1, sharing=True), workload).rows
        two = run_simulation(ModelSettings(num_cpu_servers=2, sharing=True), workload).rows
        for row in one:
            self.assertAlmostEqual(row["t_cpu_end"] - row["t_cpu_start"], 20.0)
        for row in two:
            self.assertAlmostEqual(row["t_cpu_end"] - row["t_cpu_start"], 10.0)

    def test_processor_sharing_short_job_leaves_first(self):
        # 30 ms and 10 ms start together on one core: the short one ends at 20,
        # then the long one has 20 ms left alone and ends at 40.
        workload = [Request(0, 0.0, 30.0), Request(1, 0.0, 10.0)]
        rows = run_simulation(ModelSettings(num_cpu_servers=1, sharing=True), workload).rows
        self.assertAlmostEqual(rows[1]["t_cpu_end"] - rows[1]["t_cpu_start"], 20.0)
        self.assertAlmostEqual(rows[0]["t_cpu_end"] - rows[0]["t_cpu_start"], 40.0)


class TestAgainstIndependentCode(unittest.TestCase):
    def assert_same_as_reference(self, settings: ModelSettings, workload: list[Request]) -> None:
        rows = run_simulation(settings, workload).rows
        reference = simulate_reference(workload, settings.num_cpu_servers, settings.io_wait_ms, settings.read_ms,
                                       settings.max_in_system, settings.compute_first, settings.sharing,
                                       settings.num_threads, settings.backlog, settings.read_gil_wait_ms)
        self.assertEqual(len(rows), len(reference))
        for row in rows:
            expected = reference[row["req_id"]]
            if isinstance(expected, str):
                self.assertEqual(row["status"], expected)
            else:
                self.assertEqual(row["status"], "OK")
                self.assertAlmostEqual(response_ms(row), expected, delta=0.01)

    def test_same_times_as_reference_implementation(self):
        workload = make_workload(160, 20, 20.0, seed=5)
        for compute_first in (False, True):
            self.assert_same_as_reference(ModelSettings(num_cpu_servers=4, read_ms=0.5, compute_first=compute_first),
                                          workload)

    def test_processor_sharing_with_a_pool_same_as_reference(self):
        workload = make_workload(80, 20, 20.0, seed=6)  # rho 0.8 on two cores
        self.assert_same_as_reference(ModelSettings(num_cpu_servers=2, num_threads=16, read_ms=0.3, sharing=True),
                                      workload)

    def test_gil_wait_before_a_read_same_as_reference(self):
        workload = make_workload(45, 20, 20.0, seed=8)  # rho 0.9 on the GIL
        self.assert_same_as_reference(ModelSettings(num_cpu_servers=1, num_threads=16, read_ms=0.3, sharing=True,
                                                    read_gil_wait_ms=10.0, backlog=50), workload)

    def test_gil_wait_only_while_something_computes(self):
        # Request 1 arrives while request 0 computes (100-150 ms): its read
        # waits 10 ms for the GIL. Request 0's own read found an idle CPU.
        workload = [Request(0, 0.0, 50.0), Request(1, 0.120, 10.0)]
        rows = run_simulation(ModelSettings(num_cpu_servers=1, num_threads=4, sharing=True,
                                            read_gil_wait_ms=10.0), workload).rows
        self.assertAlmostEqual(rows[0]["t_recv_server"], 0.0)
        self.assertAlmostEqual(rows[1]["t_recv_server"], 130.0)

    def test_overload_with_backlog_same_as_reference(self):
        # rho 3 on one server: K, REJ and REFUSED all happen.
        workload = make_workload(150, 15, 20.0, seed=7)
        for sharing, threads in ((False, None), (True, 16)):
            self.assert_same_as_reference(ModelSettings(num_cpu_servers=1, num_threads=threads, read_ms=1.0,
                                                        sharing=sharing, compute_first=not sharing,
                                                        max_in_system=40, backlog=30), workload)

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
