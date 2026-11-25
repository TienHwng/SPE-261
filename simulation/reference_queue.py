"""An independent, framework-free implementation of the same server model.

Used only for verification: it shares no code with the LPs or with
bkitevsim, so if both give the same per-request times, the LP model is very
unlikely to be wrong. It supports what the LP model does without a thread
pool: one read visit and one compute visit to c FIFO CPU servers, with the
fixed I/O wait in between, and the K admission limit.
"""
from __future__ import annotations

import heapq
from collections import deque

from experiments.workload import Request


def simulate_reference(workload: list[Request], num_servers: int, io_wait_ms: float, read_ms: float,
                       max_in_system: int, compute_first: bool = False) -> dict[int, float]:
    """Return {req_id: response time in ms} for admitted requests (no network delay)."""
    events = []  # (time, order, kind, req_id); order breaks ties the same way as arrival order
    order = 0
    for request in workload:
        heapq.heappush(events, (request.send_at_s * 1000, order, "arrive", request.req_id))
        order += 1
    cpu_ms = {request.req_id: request.cpu_ms for request in workload}
    arrived_at = {}
    response_ms = {}
    free_servers = num_servers
    cpu_queue = deque()  # (stage, req_id), in arrival order
    in_system = 0

    def start(now: float, stage: str, req_id: int) -> None:
        nonlocal order
        service = read_ms if stage == "read" else cpu_ms[req_id]
        heapq.heappush(events, (now + service, order, "done_" + stage, req_id))
        order += 1

    def take_next() -> tuple[str, int]:
        if compute_first:
            for index, (stage, req_id) in enumerate(cpu_queue):
                if stage == "compute":
                    del cpu_queue[index]
                    return stage, req_id
        return cpu_queue.popleft()

    def offer(now: float, stage: str, req_id: int) -> None:
        nonlocal free_servers
        if free_servers > 0:
            free_servers -= 1
            start(now, stage, req_id)
        else:
            cpu_queue.append((stage, req_id))

    while events:
        now, _, kind, req_id = heapq.heappop(events)
        if kind == "arrive":
            if in_system >= max_in_system:
                continue
            in_system += 1
            arrived_at[req_id] = now
            offer(now, "read", req_id)
        elif kind == "io_done":
            offer(now, "compute", req_id)
        else:
            # A CPU server finished something: give it the next job first.
            if cpu_queue:
                stage, next_id = take_next()
                start(now, stage, next_id)
            else:
                free_servers += 1
            if kind == "done_read":
                heapq.heappush(events, (now + io_wait_ms, order, "io_done", req_id))
                order += 1
            else:
                in_system -= 1
                response_ms[req_id] = now - arrived_at[req_id]
    return response_ms
