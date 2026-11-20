"""Component tests for the bkitevsim bug fixes (verification evidence).

Each bug Fx from bkitevsim/fixes.py has a pair of tests:
    test_Fx_original_*  IS_FIXED=False -> asserts the instructor's code shows the bug
    test_Fx_fixed_*     IS_FIXED=True  -> asserts the fixed code behaves correctly
so the whole file passes in both cases and documents what each fix changes.

Run:  uv run python -m unittest discover -s tests -v      (or: make test)
"""
from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
import threading
import unittest
from pathlib import Path

from bkitevsim import fixes
from bkitevsim.core import BkSysCoEventLoop, BkSysCoLogicalProcess, Event
from bkitevsim.queues import LadderQueue

ROOT = Path(__file__).resolve().parents[1]
HANG = "HANG"


def run_loop(lps, *, fixed: bool, end_time: float = 100.0, limit: float = 3.0):
    """Build a BkSysCoEventLoop with the given flag, run it in a thread.

    Returns (result, loop) where result is the stats dict, HANG if the loop did not
    finish within `limit` wall seconds (it is then stopped), or the raised exception.
    """
    fixes.set_fixed(fixed)
    try:
        loop = BkSysCoEventLoop(end_time=end_time)
    finally:
        fixes.set_fixed(False)
    for lp in lps:
        loop.register_lp(lp)
        lp.set_event_loop(loop)
    out = {}

    def target():
        try:
            out["r"] = loop.run()
        except BaseException as e:  # noqa: BLE001 - reported to the test
            out["r"] = e

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(limit)
    if t.is_alive():
        loop.stop()
        t.join(5)
        return HANG, loop
    return out["r"], loop


# --------------------------------------------------------------------------- models
class Source(BkSysCoLogicalProcess):
    """Sends `event_type` to `dst` at the given simulated times."""

    def __init__(self, lp_id, dst, times, event_type="job"):
        super().__init__(lp_id)
        self.dst, self.times, self.event_type = dst, times, event_type

    async def coroutine_run(self):
        for t in self.times:
            await self.wait_until(t)
            self.send_event(Event(t, self.lp_id, self.dst, self.event_type))


class WaitForServer(BkSysCoLogicalProcess):
    """Naive server: wait_for('job'), then serve for `service` time units."""

    def __init__(self, lp_id, service=1.0):
        super().__init__(lp_id)
        self.service, self.served = service, []

    async def coroutine_run(self):
        while True:
            ev = await self.wait_for("job")
            self.served.append(ev.timestamp)
            await self.advance_time(self.service)


class WaitMultipleCounter(BkSysCoLogicalProcess):
    def __init__(self, lp_id):
        super().__init__(lp_id)
        self.got = []

    async def coroutine_run(self):
        while True:
            ev = await self.wait_for_multiple(["job"])
            self.got.append(ev.event_id)


class TimeoutWaiter(BkSysCoLogicalProcess):
    def __init__(self, lp_id, timeout, multiple=False):
        super().__init__(lp_id)
        self.timeout, self.multiple, self.outcome = timeout, multiple, None

    async def coroutine_run(self):
        try:
            if self.multiple:
                await self.wait_for_multiple(["never"], timeout=self.timeout)
            else:
                await self.wait_for("never", timeout=self.timeout)
            self.outcome = ("event", self._event_loop.current_time)
        except Exception as e:  # noqa: BLE001
            self.outcome = (type(e).__name__, self._event_loop.current_time)


class TaskGroupLP(BkSysCoLogicalProcess):
    done_at = None

    async def coroutine_run(self):
        async def child(d):
            await self.advance_time(d)
            return self._event_loop.current_time

        async with asyncio.TaskGroup() as tg:
            a, b = tg.create_task(child(1)), tg.create_task(child(2))
        self.done_at = (a.result(), b.result(), self._event_loop.current_time)


class GatherLP(BkSysCoLogicalProcess):
    result = None

    async def coroutine_run(self):
        async def child(d):
            await self.advance_time(d)
            return self._event_loop.current_time

        self.result = await asyncio.gather(child(3), child(1), child(2))


class TwoWorkersLP(BkSysCoLogicalProcess):
    """Two worker tasks of one LP waiting for the same event type (an M/M/2 server)."""

    def __init__(self, lp_id):
        super().__init__(lp_id)
        self.served = []

    async def coroutine_run(self):
        async def worker(w):
            ev = await self.wait_for("job")
            self.served.append((w, ev.event_id))

        await asyncio.gather(worker(0), worker(1))


class PastSender(BkSysCoLogicalProcess):
    async def coroutine_run(self):
        await self.advance_time(5)
        self.send_event(Event(2.0, self.lp_id, 1, "x"))  # in the simulated past


class Recorder(BkSysCoLogicalProcess):
    def __init__(self, lp_id):
        super().__init__(lp_id)
        self.seen = []  # (simulated time, event timestamp, LVT)

    def handle_event(self, event):
        self.seen.append((self._event_loop.current_time, event.timestamp, self.local_virt_time))

    async def coroutine_run(self):
        await self.advance_time(10)


class Boom(BkSysCoLogicalProcess):
    def handle_event(self, event):
        raise ZeroDivisionError("boom in handle_event")

    async def coroutine_run(self):
        await self.advance_time(10)


class CrashingLP(BkSysCoLogicalProcess):
    async def coroutine_run(self):
        await self.advance_time(1)
        raise KeyError("boom in coroutine")


class Sleeper(BkSysCoLogicalProcess):
    async def coroutine_run(self):
        for _ in range(3):
            await self.advance_time(1)


# --------------------------------------------------------------------------- tests
class FixTests(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)
        fixes.set_fixed(False)

    # F1 lost events --------------------------------------------------------
    def _lost(self, fixed):
        srv = WaitForServer(2, service=1.0)
        r, _ = run_loop([Source(1, 2, [0.0, 0.5, 0.7]), srv], fixed=fixed, end_time=10)
        return r, srv.served

    def test_F1_original_loses_jobs_arriving_while_busy(self):
        r, served = self._lost(False)
        self.assertEqual(served, [0.0])  # jobs at 0.5 and 0.7 never served

    def test_F1_fixed_serves_every_job(self):
        r, served = self._lost(True)
        self.assertIsInstance(r, dict)
        self.assertEqual(served, [0.0, 0.5, 0.7])

    # F2 duplicate delivery -------------------------------------------------
    def _dup(self, fixed):
        c = WaitMultipleCounter(2)
        run_loop([Source(1, 2, [1.0]), c], fixed=fixed, end_time=10)
        return c.got

    def test_F2_original_returns_one_event_twice(self):
        got = self._dup(False)
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0], got[1])

    def test_F2_fixed_returns_event_once(self):
        self.assertEqual(len(self._dup(True)), 1)

    # F3 timeouts -----------------------------------------------------------
    def test_F3_original_timeout_never_fires_in_simulated_time(self):
        for multiple in (False, True):
            w = TimeoutWaiter(1, timeout=5.0, multiple=multiple)
            run_loop([w, Sleeper(2)], fixed=False, end_time=100)
            self.assertIsNone(w.outcome, multiple)  # 5 *wall* seconds never pass

    def test_F3_fixed_timeout_in_simulated_time(self):
        for multiple in (False, True):
            w = TimeoutWaiter(1, timeout=5.0, multiple=multiple)
            r, loop = run_loop([w, Sleeper(2)], fixed=True, end_time=100)
            self.assertEqual(w.outcome, ("TimeoutError", 5.0), multiple)

    def test_F3_original_timeout_raises_nameerror_when_it_fires(self):
        async def main():
            loop = BkSysCoEventLoop()
            await loop.wait_for_event(0, "never", timeout=0.01)  # 10 ms wall clock

        with self.assertRaises(NameError):
            asyncio.run(main())

    # F4 several tasks inside one LP ----------------------------------------
    def test_F4_original_taskgroup_and_gather_hang(self):
        self.assertEqual(run_loop([TaskGroupLP(0)], fixed=False)[0], HANG)
        self.assertEqual(run_loop([GatherLP(0)], fixed=False)[0], HANG)

    def test_F4_fixed_taskgroup_and_gather(self):
        tg, ga = TaskGroupLP(0), GatherLP(0)
        self.assertIsInstance(run_loop([tg], fixed=True)[0], dict)
        self.assertEqual(tg.done_at, (1.0, 2.0, 2.0))
        self.assertIsInstance(run_loop([ga], fixed=True)[0], dict)
        self.assertEqual(ga.result, [3.0, 1.0, 2.0])

    # F5 one event, several waiters -----------------------------------------
    def test_F5_original_one_job_served_by_both_workers(self):
        lp = TwoWorkersLP(2)
        run_loop([Source(1, 2, [1.0]), lp], fixed=False, end_time=10)
        self.assertEqual(len(lp.served), 2)
        self.assertEqual(lp.served[0][1], lp.served[1][1])  # same job twice

    def test_F5_fixed_one_job_one_worker(self):
        lp = TwoWorkersLP(2)
        run_loop([Source(1, 2, [1.0, 2.0]), lp], fixed=True, end_time=10)
        self.assertEqual(sorted(w for w, _ in lp.served), [0, 1])
        self.assertNotEqual(lp.served[0][1], lp.served[1][1])

    # F6 causality ----------------------------------------------------------
    def test_F6_original_delivers_event_in_the_past(self):
        rec = Recorder(1)
        run_loop([PastSender(0), rec], fixed=False)
        self.assertEqual(rec.seen, [(5.0, 2.0, 2.0)])  # at t=5, LVT goes back to 2

    def test_F6_fixed_rejects_event_in_the_past(self):
        r, _ = run_loop([PastSender(0), Recorder(1)], fixed=True)
        self.assertIsInstance(r, RuntimeError)
        self.assertIsInstance(r.__cause__, ValueError)
        self.assertIn("Causality violation", str(r.__cause__))

    # F7 failures -----------------------------------------------------------
    def test_F7_original_swallows_failures(self):
        r1, _ = run_loop([Source(1, 2, [1.0], "x"), Boom(2)], fixed=False)
        r2, _ = run_loop([CrashingLP(0)], fixed=False)
        self.assertIsInstance(r1, dict)
        self.assertIsInstance(r2, dict)

    def test_F7_fixed_propagates_failures(self):
        r1, _ = run_loop([Source(1, 2, [1.0], "x"), Boom(2)], fixed=True)
        r2, _ = run_loop([CrashingLP(0)], fixed=True)
        self.assertIsInstance(r1, ZeroDivisionError)
        self.assertIsInstance(r2, RuntimeError)
        self.assertIsInstance(r2.__cause__, KeyError)

    # F8 statistics ---------------------------------------------------------
    def test_F8_stats(self):
        r0, _ = run_loop([Sleeper(0), Sleeper(1)], fixed=False)
        r1, _ = run_loop([Sleeper(0), Sleeper(1)], fixed=True)
        self.assertEqual((r0["coroutines_scheduled"], r0["context_switches"]), (0, 0))
        self.assertEqual((r1["coroutines_scheduled"], r1["context_switches"]), (2, 6))

    # F9 end-of-run message -------------------------------------------------
    def _end_logs(self, fixed):
        logging.disable(logging.NOTSET)
        with self.assertLogs("bkitevsim.core.logical_coProcess", level="INFO") as cm:
            run_loop([Sleeper(0)], fixed=fixed)
        return "\n".join(cm.output)

    def test_F9_original_reports_stranded_when_all_finished(self):
        self.assertIn("stranded LPs: {}", self._end_logs(False))

    def test_F9_fixed_reports_completion(self):
        out = self._end_logs(True)
        self.assertIn("All LPs terminated", out)
        self.assertNotIn("stranded", out)

    # F10 cancelled timers do not move time ----------------------------------
    def test_F10_fixed_cancelled_timeout_does_not_advance_time(self):
        class W(BkSysCoLogicalProcess):
            async def coroutine_run(self):
                await self.wait_for("job", timeout=50)

        r, loop = run_loop([Source(1, 2, [1.0]), W(2)], fixed=True)
        self.assertEqual(loop.current_time, 1.0)

    # F11 LadderQueue wrap-around ---------------------------------------------
    def _ladder_order(self, fixed):
        fixes.set_fixed(fixed)
        q = LadderQueue(bucket_width=1.0)
        fixes.set_fixed(False)
        for t in (0.5, 1024.7, 1.5, 2.5):
            q.push(Event(t, 0, 0, "e"))
        return [q.pop().timestamp for _ in range(4)]

    def test_F11_original_pops_out_of_order(self):
        self.assertEqual(self._ladder_order(False), [0.5, 1024.7, 1.5, 2.5])  # 1024.7 -> bucket 0

    def test_F11_fixed_pops_in_order(self):
        self.assertEqual(self._ladder_order(True), [0.5, 1.5, 2.5, 1024.7])

    # F12 import cycle ----------------------------------------------------------
    def _import_queues_first(self, flag):
        env = dict(os.environ, IS_FIXED=flag, PYTHONPATH=str(ROOT))
        return subprocess.run([sys.executable, "-c", "import bkitevsim.queues"],
                              cwd=ROOT, env=env, capture_output=True, text=True)

    def test_F12_original_import_cycle(self):
        p = self._import_queues_first("0")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("circular import", p.stderr)

    def test_F12_fixed_imports(self):
        self.assertEqual(self._import_queues_first("1").returncode, 0)


if __name__ == "__main__":
    unittest.main()
