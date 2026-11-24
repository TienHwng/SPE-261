"""ThreadPoolLP: the T kernel threads of mechanism 2 (only used for that mechanism)."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from bkitevsim.core import BkSysCoLogicalProcess, BkSysLogicalProcessState, Event
from simulation.event_types import ServerEventType


@dataclass
class ThreadPoolState(BkSysLogicalProcessState):
    free_threads: int = 0
    stats: dict = field(default_factory=lambda: {"started": 0, "queued": 0, "max_queue": 0})


class ThreadPoolLP(BkSysCoLogicalProcess):
    """T tokens. A request takes one before its I/O wait and gives it back after its CPU.

    This is exactly what the real thread server does: the worker thread is held
    during the blocking sleep and during the computation. Requests that find
    no free thread wait in FIFO order, like in ThreadPoolExecutor's queue.
    """

    def __init__(self, lp_id: int, io_wait_lp_id: int, socket_lp_id: int, num_threads: int):
        super().__init__(lp_id, ThreadPoolState(free_threads=num_threads))
        self.io_wait_lp_id = io_wait_lp_id
        self.socket_lp_id = socket_lp_id
        self.num_threads = num_threads  # T
        self.waiting = deque()

    async def coroutine_run(self) -> None:
        return

    def handle_event(self, event: Event) -> None:
        if event.event_type == ServerEventType.APP_DATA.value:
            self._handle_app_data(event)
        elif event.event_type == ServerEventType.APP_ACK.value:
            self._handle_app_ack(event)
        else:
            super().handle_event(event)

    def _handle_app_data(self, event: Event) -> None:
        if self.state.free_threads > 0:
            self.state.free_threads -= 1
            self._start(event.timestamp, event.payload)
        else:
            self.waiting.append(event.payload)
            self.state.stats["queued"] += 1
            self.state.stats["max_queue"] = max(self.state.stats["max_queue"], len(self.waiting))

    def _handle_app_ack(self, event: Event) -> None:
        now = event.timestamp
        if self.waiting:
            self._start(now, self.waiting.popleft())  # the thread goes straight to the next request
        else:
            self.state.free_threads += 1
        self.send_event(Event(timestamp=now, sender_id=self.lp_id, receiver_id=self.socket_lp_id,
                              event_type=ServerEventType.APP_ACK.value, payload=event.payload))

    def _start(self, now: float, record: dict) -> None:
        self.state.stats["started"] += 1
        self.send_event(Event(timestamp=now, sender_id=self.lp_id, receiver_id=self.io_wait_lp_id,
                              event_type=ServerEventType.APP_DATA.value, payload=record))
