"""CpuLP: the CPU of the server (the loop, the cores or the carriers) and its queue."""
from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field

from bkitevsim.core import BkSysCoLogicalProcess, BkSysLogicalProcessState, Event
from simulation.event_types import ServerEventType

# Work left below this (ms) counts as done; guards against float rounding.
DONE_EPSILON_MS = 1e-7


@dataclass
class CpuState(BkSysLogicalProcessState):
    stats: dict = field(default_factory=lambda: {"reads": 0, "computes": 0, "busy_ms": 0.0})


class CpuLP(BkSysCoLogicalProcess):
    """c CPU servers. A request visits the CPU twice:
      "read"     reading and parsing the request, service read_ms
      "compute"  the requested work, service cpu_ms_req * cpu_scale

    Two disciplines (sharing):

    False  c workers, each one serves one job to the end (asyncio's loop, Java's
           carriers: a task keeps its loop or carrier until it yields).
           Queue order (compute_first):
             False  one FIFO queue for both kinds of work
             True   a waiting compute is always taken before a waiting read.
                    The real asyncio and Loom servers do this (phase 1 traces:
                    94-99% of the delayed reads were served only when no compute
                    was waiting): a task that wakes from sleep goes to the
                    ready queue, a new connection waits until it is accepted.

    True   processor sharing (kernel threads): every job that has its own
           thread runs at once and the OS shares the c cores between them, so
           with n jobs each one runs at speed min(1, c / n). With the GIL, c = 1
           and the 5 ms switch interval makes the threads take turns; with
           demands of about 20 ms that is close to sharing (round robin with a
           small quantum tends to processor sharing). The reads are done by the
           server's one main thread, so only one read is in service at a time.

           read_gil_wait_ms (GIL only): the main thread lets the GIL go in every
           blocking call of a read (accept, recv). When worker threads are
           computing, it gets the GIL back only when the holder is forced to
           drop it, after the switch interval. So a read that starts while
           anything computes first waits read_gil_wait_ms without using the
           CPU (the convoy effect of the GIL).

    The work sits in this LP's own queues (handle_event fills them); wait_for
    is only used to sleep until new work arrives, so the queue order is decided
    here and not by the framework.
    """

    def __init__(self, lp_id: int, read_done_lp_id: int, reply_lp_id: int, num_servers: int,
                 cpu_scale: float = 1.0, read_ms: float = 0.0, cpu_fixed_ms: float | None = None,
                 compute_first: bool = False, sharing: bool = False, read_gil_wait_ms: float = 0.0):
        super().__init__(lp_id, CpuState())
        self.read_done_lp_id = read_done_lp_id  # where a request goes after its read
        self.reply_lp_id = reply_lp_id          # where it goes after its compute
        self.num_servers = num_servers          # c
        self.cpu_scale = cpu_scale
        self.read_ms = read_ms
        self.cpu_fixed_ms = cpu_fixed_ms
        self.compute_first = compute_first
        self.sharing = sharing
        self.read_gil_wait_ms = read_gil_wait_ms
        self.reads = deque()      # waiting reads: (arrival number, record)
        self.computes = deque()   # waiting computes (FIFO workers only)
        self.arrivals = 0
        # Processor sharing only: jobs in service, {arrival number: [work left ms, stage, record]}
        self.in_service: dict[int, list] = {}
        self.reading = False      # the main thread is busy with a read
        self.last_update_ms = 0.0
        self.tick_version = 0

    # ---- events ----

    def handle_event(self, event: Event) -> None:
        if event.event_type == ServerEventType.CPU_WORK.value:
            stage, record = event.payload
            self.arrivals += 1
            if self.sharing:
                self._share_arrival(event.timestamp, stage, record)
            elif stage == "read":
                self.reads.append((self.arrivals, record))
            else:
                self.computes.append((self.arrivals, record))
            # Not put in _pending_events on purpose: the queues are the buffer.
        elif event.event_type == ServerEventType.CPU_TICK.value:
            if event.payload == self.tick_version:  # older ticks were replaced by a newer one
                self._share_update(event.timestamp)
        elif event.event_type == ServerEventType.GIL_READY.value:
            number, record = event.payload
            self._advance_work(event.timestamp)
            self.in_service[number] = [self.read_ms, "read", record]
            self._share_update(event.timestamp)
        else:
            super().handle_event(event)

    def compute_ms(self, record: dict) -> float:
        if self.cpu_fixed_ms is not None:
            return self.cpu_fixed_ms
        return record["cpu_ms_req"] * self.cpu_scale

    def _read_done(self, now: float, record: dict) -> None:
        record["t_recv_server"] = now
        self.state.stats["reads"] += 1
        self._send(now, self.read_done_lp_id, ServerEventType.READ_DONE, record)

    def _compute_done(self, now: float, record: dict) -> None:
        record["t_cpu_end"] = now
        self.state.stats["computes"] += 1
        self._send(now, self.reply_lp_id, ServerEventType.APP_ACK, record)

    def _send(self, now: float, receiver_id: int, event_type: ServerEventType, record: dict) -> None:
        self.send_event(Event(timestamp=now, sender_id=self.lp_id, receiver_id=receiver_id,
                              event_type=event_type.value, payload=record))

    # ---- discipline 1: c workers, one job each ----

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
        if self.sharing:
            return  # event driven, see the methods below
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
                self._read_done(self._event_loop.current_time, record)
            else:
                record["t_cpu_start"] = self._event_loop.current_time
                await self._run_for(self.compute_ms(record))
                self._compute_done(self._event_loop.current_time, record)

    async def _run_for(self, service_ms: float) -> None:
        self.state.stats["busy_ms"] += service_ms
        if service_ms > 0:
            await self.advance_time(service_ms)

    # ---- discipline 2: processor sharing ----

    def _speed(self) -> float:
        """Work done per ms by each job in service."""
        return min(1.0, self.num_servers / len(self.in_service)) if self.in_service else 0.0

    def _share_arrival(self, now: float, stage: str, record: dict) -> None:
        self._advance_work(now)
        if stage == "read":
            self.reads.append((self.arrivals, record))
        else:
            record["t_cpu_start"] = now  # its thread starts computing at once
            demand = self.compute_ms(record)
            self.state.stats["busy_ms"] += demand
            self.in_service[self.arrivals] = [demand, "compute", record]
        self._share_update(now)

    def _advance_work(self, now: float) -> None:
        speed = self._speed()
        for job in self.in_service.values():
            job[0] -= (now - self.last_update_ms) * speed
        self.last_update_ms = now

    def _share_update(self, now: float) -> None:
        """Finish what is done, start the next read, schedule the next completion."""
        self._advance_work(now)
        while True:
            if not self.reading and self.reads:
                number, record = self.reads.popleft()
                self.reading = True
                self.state.stats["busy_ms"] += self.read_ms
                if self.read_gil_wait_ms > 0 and self.in_service:
                    self.send_event(Event(timestamp=now + self.read_gil_wait_ms, sender_id=self.lp_id,
                                          receiver_id=self.lp_id, event_type=ServerEventType.GIL_READY.value,
                                          payload=(number, record)))
                else:
                    self.in_service[number] = [self.read_ms, "read", record]
            done = sorted(number for number, job in self.in_service.items() if job[0] <= DONE_EPSILON_MS)
            if not done:
                break
            for number in done:
                _, stage, record = self.in_service.pop(number)
                if stage == "read":
                    self.reading = False
                    self._read_done(now, record)
                else:
                    self._compute_done(now, record)
        if self.in_service:
            next_done_ms = min(job[0] for job in self.in_service.values()) / self._speed()
            self.tick_version += 1
            self.send_event(Event(timestamp=now + next_done_ms, sender_id=self.lp_id, receiver_id=self.lp_id,
                                  event_type=ServerEventType.CPU_TICK.value, payload=self.tick_version))
