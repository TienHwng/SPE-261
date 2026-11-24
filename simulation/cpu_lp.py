"""CpuLP: c CPU servers (the loop, the cores or the carriers) and their queue."""
from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field

from bkitevsim.core import BkSysCoLogicalProcess, BkSysLogicalProcessState, Event
from simulation.event_types import ServerEventType


@dataclass
class CpuState(BkSysLogicalProcessState):
    stats: dict = field(default_factory=lambda: {"reads": 0, "computes": 0, "busy_ms": 0.0})


class CpuLP(BkSysCoLogicalProcess):
    """c worker tasks in one asyncio.TaskGroup, each one a CPU server.

    A request visits the CPU twice:
      "read"     reading and parsing the request, service read_ms
      "compute"  the requested work, service cpu_ms_req * cpu_scale

    Queue order (compute_first):
      False  one FIFO queue for both kinds of work
      True   a waiting compute is always taken before a waiting read. The real
             Loom server does this (phase 1: 97-99% of the delayed reads were
             served only when no compute was waiting): a virtual thread that
             wakes from sleep goes to its carrier's own queue, while a new
             connection waits in a shared queue.

    The work sits in this LP's own two queues (handle_event fills them);
    wait_for is only used to sleep until new work arrives, so the queue
    order is decided here and not by the framework.
    """

    def __init__(self, lp_id: int, app_lp_id: int, reply_lp_id: int, num_servers: int,
                 cpu_scale: float = 1.0, read_ms: float = 0.0, cpu_fixed_ms: float | None = None,
                 compute_first: bool = False):
        super().__init__(lp_id, CpuState())
        self.app_lp_id = app_lp_id        # where a request goes after its read
        self.reply_lp_id = reply_lp_id    # where it goes after its compute
        self.num_servers = num_servers    # c
        self.cpu_scale = cpu_scale
        self.read_ms = read_ms
        self.cpu_fixed_ms = cpu_fixed_ms
        self.compute_first = compute_first
        self.reads = deque()      # (arrival number, record)
        self.computes = deque()
        self.arrivals = 0

    def handle_event(self, event: Event) -> None:
        if event.event_type != ServerEventType.CPU_WORK.value:
            super().handle_event(event)
            return
        stage, record = event.payload
        self.arrivals += 1
        if stage == "read":
            self.reads.append((self.arrivals, record))
        else:
            self.computes.append((self.arrivals, record))
        # Not put in _pending_events on purpose: the two queues are the buffer.

    def next_job(self) -> tuple[str, dict] | None:
        if not self.reads and not self.computes:
            return None
        if self.compute_first:
            take_read = not self.computes
        else:
            take_read = bool(self.reads) and (not self.computes or self.reads[0][0] < self.computes[0][0])
        if take_read:
            return "read", self.reads.popleft()[1]
        return "compute", self.computes.popleft()[1]

    async def coroutine_run(self) -> None:
        async with asyncio.TaskGroup() as group:
            for _ in range(self.num_servers):
                group.create_task(self._serve_forever())

    async def _serve_forever(self) -> None:
        while True:
            job = self.next_job()
            if job is None:
                await self.wait_for(ServerEventType.CPU_WORK.value)  # only a wake-up signal
                continue
            stage, record = job
            if stage == "read":
                await self._run_for(self.read_ms)
                record["t_recv_server"] = self._event_loop.current_time
                self.state.stats["reads"] += 1
                self._send(self.app_lp_id, ServerEventType.APP_DATA, record)
            else:
                record["t_cpu_start"] = self._event_loop.current_time
                await self._run_for(self.compute_ms(record))
                record["t_cpu_end"] = self._event_loop.current_time
                self.state.stats["computes"] += 1
                self._send(self.reply_lp_id, ServerEventType.APP_ACK, record)

    def compute_ms(self, record: dict) -> float:
        if self.cpu_fixed_ms is not None:
            return self.cpu_fixed_ms
        return record["cpu_ms_req"] * self.cpu_scale

    async def _run_for(self, service_ms: float) -> None:
        self.state.stats["busy_ms"] += service_ms
        if service_ms > 0:
            await self.advance_time(service_ms)

    def _send(self, receiver_id: int, event_type: ServerEventType, record: dict) -> None:
        self.send_event(Event(timestamp=self._event_loop.current_time, sender_id=self.lp_id,
                              receiver_id=receiver_id, event_type=event_type.value, payload=record))
