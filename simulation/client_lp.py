"""ClientLP: the load generator of the model."""
from __future__ import annotations

from bkitevsim.core import BkSysCoLogicalProcess, BkSysLogicalProcessState, Event
from evaluation.experiments.workload import Request
from simulation.event_types import COLLECTOR_LP_ID, ServerEventType


class ClientLP(BkSysCoLogicalProcess):
    """Sends the whole open-loop schedule at start, then records every reply.

    The schedule is the same list of Requests the real load generator sends
    (evaluation/experiments/workload.py), so a simulated run and a measured run with the
    same seed see the same arrivals and the same CPU demands.
    """

    def __init__(self, lp_id: int, socket_lp_id: int, workload: list[Request], network_delay_ms: float):
        super().__init__(lp_id, BkSysLogicalProcessState())
        self.socket_lp_id = socket_lp_id
        self.workload = workload
        self.network_delay_ms = network_delay_ms

    async def coroutine_run(self) -> None:
        for request in self.workload:
            t_send = request.send_at_s * 1000
            record = {"req_id": request.req_id, "status": "", "cpu_ms_req": request.cpu_ms, "t_send": t_send}
            self.send_event(Event(timestamp=t_send + self.network_delay_ms, sender_id=self.lp_id,
                                  receiver_id=self.socket_lp_id,
                                  event_type=ServerEventType.NETWORK_DATA.value, payload=record))

    def handle_event(self, event: Event) -> None:
        if event.event_type == ServerEventType.REPLY.value:
            self._handle_reply(event)
        else:
            super().handle_event(event)

    def _handle_reply(self, event: Event) -> None:
        record = event.payload
        record["t_recv_client"] = event.timestamp
        if record["status"] == "OK":
            # Same definition as the real load generator: what the client waited
            # minus what the server spent between reading and replying.
            server_ms = record["t_reply"] - record["t_recv_server"]
            record["net_overhead"] = record["t_recv_client"] - record["t_send"] - server_ms
        self.send_event(Event(timestamp=event.timestamp, sender_id=self.lp_id, receiver_id=COLLECTOR_LP_ID,
                              event_type=ServerEventType.RESULT.value, payload=record))
