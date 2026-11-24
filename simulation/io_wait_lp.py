"""IoWaitLP: the fixed 100 ms wait for the downstream service."""
from __future__ import annotations

from dataclasses import dataclass, field

from bkitevsim.core import BkSysCoLogicalProcess, BkSysLogicalProcessState, Event
from simulation.event_types import ServerEventType


@dataclass
class IoWaitState(BkSysLogicalProcessState):
    stats: dict = field(default_factory=lambda: {"started": 0})


class IoWaitLP(BkSysCoLogicalProcess):
    """An infinite server: any number of requests can wait at the same time.

    That is true for all three mechanisms. What differs is whether a thread is
    held during the wait, and that is ThreadPoolLP's job, not this LP's.
    """

    def __init__(self, lp_id: int, cpu_lp_id: int, io_wait_ms: float):
        super().__init__(lp_id, IoWaitState())
        self.cpu_lp_id = cpu_lp_id
        self.io_wait_ms = io_wait_ms  # d_io

    async def coroutine_run(self) -> None:
        return

    def handle_event(self, event: Event) -> None:
        if event.event_type == ServerEventType.APP_DATA.value:
            self._handle_app_data(event)
        else:
            super().handle_event(event)

    def _handle_app_data(self, event: Event) -> None:
        record = event.payload
        record["t_io_start"] = event.timestamp
        record["t_io_done"] = event.timestamp + self.io_wait_ms
        self.state.stats["started"] += 1
        # A future-dated event is the whole wait: nothing runs in between.
        self.send_event(Event(timestamp=record["t_io_done"], sender_id=self.lp_id, receiver_id=self.cpu_lp_id,
                              event_type=ServerEventType.CPU_WORK.value, payload=("compute", record)))
