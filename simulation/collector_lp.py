"""CollectorLP: keeps one row per finished request, in the real system's CSV format."""
from __future__ import annotations

from bkitevsim.core import BkSysCoLogicalProcess, BkSysLogicalProcessState, Event
from real_system.load_generator import CSV_REQUEST_COLUMNS
from simulation.event_types import ServerEventType


class CollectorLP(BkSysCoLogicalProcess):
    """Same columns as a measured run, so one analysis script handles both."""

    def __init__(self, lp_id: int):
        super().__init__(lp_id, BkSysLogicalProcessState())
        self.rows: list[dict] = []

    async def coroutine_run(self) -> None:
        return

    def handle_event(self, event: Event) -> None:
        if event.event_type == ServerEventType.RESULT.value:
            self._handle_result(event)
        else:
            super().handle_event(event)

    def _handle_result(self, event: Event) -> None:
        record = event.payload
        row = {}
        for name in CSV_REQUEST_COLUMNS:
            value = record.get(name, "")
            row[name] = round(value, 3) if isinstance(value, float) else value
        self.rows.append(row)
