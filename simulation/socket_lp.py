"""SocketLP: the accept backlog, admission (K) and the way in and out of the server."""
from __future__ import annotations

from dataclasses import dataclass, field

from bkitevsim.core import BkSysCoLogicalProcess, BkSysLogicalProcessState, Event
from simulation.event_types import ServerEventType


class TimeWeightedCount:
    """Time average of a step function, e.g. requests in the system.

    Averaging over events would be wrong (pe7): a value that holds for 1 s
    must weigh 1000 times more than one that holds for 1 ms.
    """

    def __init__(self, start_ms: float):
        self.start_ms = start_ms
        self.last_change_ms = 0.0
        self.value = 0
        self.area = 0.0

    def change(self, now_ms: float, delta: int) -> None:
        counted_from = max(self.last_change_ms, self.start_ms)
        if now_ms > counted_from:
            self.area += self.value * (now_ms - counted_from)
        self.last_change_ms = now_ms
        self.value += delta

    def mean(self, end_ms: float) -> float:
        self.change(end_ms, 0)
        return self.area / (end_ms - self.start_ms) if end_ms > self.start_ms else float("nan")


@dataclass
class SocketState(BkSysLogicalProcessState):
    in_system: int = 0
    not_read: int = 0  # connections waiting to be read (the backlog)
    stats: dict = field(default_factory=lambda: {"received": 0, "refused": 0, "admitted": 0, "rejected": 0,
                                                 "replied": 0})


class SocketLP(BkSysCoLogicalProcess):
    """The path of a request through the front door of the server.

    With read_on_cpu (the real servers):
      1. A connection waits in the backlog until the CPU reads it. At most
         `backlog` connections can wait; beyond that the OS refuses the
         connection (REFUSED), as Windows does when the listen queue is full.
      2. After the read comes the K check, exactly where the real servers do
         it: with K requests already in the system the answer is REJ,
         otherwise the request is admitted. K counts from the read to the reply.

    Without read_on_cpu (verification against the formulas): no read, and the
    K check happens on arrival.
    """

    def __init__(self, lp_id: int, client_lp_id: int, app_lp_id: int, cpu_lp_id: int, read_on_cpu: bool,
                 max_in_system: int, network_delay_ms: float, warmup_ms: float, backlog: int | None = None):
        super().__init__(lp_id, SocketState())
        self.client_lp_id = client_lp_id
        self.app_lp_id = app_lp_id
        self.cpu_lp_id = cpu_lp_id
        self.read_on_cpu = read_on_cpu
        self.max_in_system = max_in_system  # K
        self.backlog = backlog              # None = no limit
        self.network_delay_ms = network_delay_ms
        self.number_in_system = TimeWeightedCount(start_ms=warmup_ms)  # N(t)

    async def coroutine_run(self) -> None:
        return  # purely event driven, everything happens in handle_event

    def handle_event(self, event: Event) -> None:
        if event.event_type == ServerEventType.NETWORK_DATA.value:
            self._handle_network_data(event)
        elif event.event_type == ServerEventType.READ_DONE.value:
            self._handle_read_done(event)
        elif event.event_type == ServerEventType.APP_ACK.value:
            self._handle_app_ack(event)
        else:
            super().handle_event(event)

    def _handle_network_data(self, event: Event) -> None:
        now = event.timestamp
        record = event.payload
        self.state.stats["received"] += 1
        if not self.read_on_cpu:
            record["t_recv_server"] = now
            self._admit_or_reject(now, record)
            return
        if self.backlog is not None and self.state.not_read >= self.backlog:
            self.state.stats["refused"] += 1
            record["status"] = "REFUSED"
            self._reply(now, record)
            return
        # The request is read by the loop, a carrier or the main thread, so a
        # busy CPU delays the read too. CpuLP stamps t_recv_server.
        self.state.not_read += 1
        self.send_event(Event(timestamp=now, sender_id=self.lp_id, receiver_id=self.cpu_lp_id,
                              event_type=ServerEventType.CPU_WORK.value, payload=("read", record)))

    def _handle_read_done(self, event: Event) -> None:
        self.state.not_read -= 1
        self._admit_or_reject(event.timestamp, event.payload)

    def _admit_or_reject(self, now: float, record: dict) -> None:
        if self.state.in_system >= self.max_in_system:
            self.state.stats["rejected"] += 1
            record["status"] = "REJ"
            self._reply(now, record)
            return
        self.state.in_system += 1
        self.number_in_system.change(now, +1)
        self.state.stats["admitted"] += 1
        self.send_event(Event(timestamp=now, sender_id=self.lp_id, receiver_id=self.app_lp_id,
                              event_type=ServerEventType.APP_DATA.value, payload=record))

    def _handle_app_ack(self, event: Event) -> None:
        now = event.timestamp
        record = event.payload
        record["status"] = "OK"
        record["t_reply"] = now
        self.state.in_system -= 1
        self.number_in_system.change(now, -1)
        self._reply(now, record)

    def _reply(self, now: float, record: dict) -> None:
        self.state.stats["replied"] += 1
        self.send_event(Event(timestamp=now + self.network_delay_ms, sender_id=self.lp_id,
                              receiver_id=self.client_lp_id, event_type=ServerEventType.REPLY.value,
                              payload=record))
