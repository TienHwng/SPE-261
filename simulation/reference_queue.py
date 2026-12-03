"""An independent, framework-free implementation of the same server model.

Used only for verification: it shares no code with the LPs or with
bkitevsim, so if both give the same per-request times, the LP model is very
unlikely to be wrong. It covers what the LP model does when the read is on the
CPU: the backlog limit (REFUSED), the read, the K check after the read (REJ),
the optional pool of T threads, the fixed I/O wait, and the compute, with
either c servers that keep a job to the end (FIFO or compute first) or
processor sharing with one main thread for the reads.

The code is written differently from the LPs on purpose: one loop over a
single heap of timed events, and processor sharing handled by jumping to the
earliest of (next event, next completion).
"""
from __future__ import annotations

import heapq
from collections import deque

from evaluation.experiments.workload import Request


def simulate_reference(workload: list[Request], num_servers: int, io_wait_ms: float, read_ms: float,
                       max_in_system: int, compute_first: bool = False, sharing: bool = False,
                       num_threads: int | None = None, backlog: int | None = None,
                       read_gil_wait_ms: float = 0.0) -> dict[int, float | str]:
    """Return {req_id: response time in ms} for OK requests, "REJ" or "REFUSED" otherwise.

    No network delay; the response time runs from arrival to the end of the compute.
    """
    events = []  # (time, order, kind, req_id); order breaks ties like arrival order
    order = 0

    def push(time: float, kind: str, req_id: int) -> None:
        nonlocal order
        heapq.heappush(events, (time, order, kind, req_id))
        order += 1

    for request in workload:
        push(request.send_at_s * 1000, "arrive", request.req_id)
    cpu_ms = {request.req_id: request.cpu_ms for request in workload}
    arrived_at = {}
    result: dict[int, float | str] = {}
    not_read = 0
    in_system = 0
    free_threads = num_threads
    thread_queue = deque()

    # c servers, one job each
    free_servers = num_servers
    cpu_queue = deque()  # (stage, req_id) in arrival order

    # processor sharing
    shared = {}           # req_id or ("read", req_id) -> work left
    read_queue = deque()
    main_thread_busy = False
    shared_clock = 0.0

    def demand(stage: str, req_id: int) -> float:
        return read_ms if stage == "read" else cpu_ms[req_id]

    # ---- c servers ----
    def offer(now: float, stage: str, req_id: int) -> None:
        nonlocal free_servers
        if free_servers > 0:
            free_servers -= 1
            push(now + demand(stage, req_id), "done_" + stage, req_id)
        else:
            cpu_queue.append((stage, req_id))

    def server_free(now: float) -> None:
        nonlocal free_servers
        if not cpu_queue:
            free_servers += 1
            return
        position = 0
        if compute_first:
            position = next((i for i, (stage, _) in enumerate(cpu_queue) if stage == "compute"), 0)
        stage, req_id = cpu_queue[position]
        del cpu_queue[position]
        push(now + demand(stage, req_id), "done_" + stage, req_id)

    # ---- processor sharing ----
    def speed() -> float:
        return min(1.0, num_servers / len(shared)) if shared else 0.0

    def run_shared_until_next_event() -> None:
        """Advance the shared CPU up to the next timed event, with every completion before it.

        A completion can create a new timed event (the I/O wait after a read),
        so the bound is looked up again after each one.
        """
        nonlocal shared_clock
        while shared:
            t = events[0][0] if events else float("inf")
            rate = speed()
            left = min(shared.values())
            finish = shared_clock + left / rate
            if finish > t + 1e-9:
                break
            for k in shared:
                shared[k] -= (finish - shared_clock) * rate
            shared_clock = finish
            finished = sorted((k for k, w in shared.items() if w <= 1e-7), key=str)
            for k in finished:
                del shared[k]
            for k in finished:
                if isinstance(k, tuple):
                    finish_read(finish, k[1])
                else:
                    finish_compute(finish, k)
        if events and shared:
            t = events[0][0]
            rate = speed()
            for k in shared:
                shared[k] -= (t - shared_clock) * rate
            shared_clock = t
        elif events:
            shared_clock = events[0][0]

    def start_next_read() -> None:
        nonlocal main_thread_busy
        if not main_thread_busy and read_queue:
            main_thread_busy = True
            req_id = read_queue.popleft()
            # Somebody computes: wait for the GIL first (convoy effect).
            if read_gil_wait_ms > 0 and shared:
                push(shared_clock + read_gil_wait_ms, "gil_ready", req_id)
            else:
                shared[("read", req_id)] = read_ms

    def start_read(now: float, req_id: int) -> None:
        if sharing:
            read_queue.append(req_id)
            start_next_read()
        else:
            offer(now, "read", req_id)

    def start_compute(now: float, req_id: int) -> None:
        if sharing:
            shared[req_id] = cpu_ms[req_id]
        else:
            offer(now, "compute", req_id)

    # ---- the request path ----
    def finish_read(now: float, req_id: int) -> None:
        nonlocal not_read, in_system, free_threads, main_thread_busy
        not_read -= 1
        if sharing:
            main_thread_busy = False
            start_next_read()
        if in_system >= max_in_system:
            result[req_id] = "REJ"
            return
        in_system += 1
        if num_threads is None:
            push(now + io_wait_ms, "io_done", req_id)
        elif free_threads > 0:
            free_threads -= 1
            push(now + io_wait_ms, "io_done", req_id)
        else:
            thread_queue.append(req_id)

    def finish_compute(now: float, req_id: int) -> None:
        nonlocal in_system, free_threads
        in_system -= 1
        result[req_id] = now - arrived_at[req_id]
        if num_threads is not None:
            if thread_queue:
                push(now + io_wait_ms, "io_done", thread_queue.popleft())
            else:
                free_threads += 1

    while events or shared:
        if sharing:
            run_shared_until_next_event()
            if not events:
                break
        now, _, kind, req_id = heapq.heappop(events)
        if kind == "arrive":
            if backlog is not None and not_read >= backlog:
                result[req_id] = "REFUSED"
                continue
            not_read += 1
            arrived_at[req_id] = now
            start_read(now, req_id)
        elif kind == "io_done":
            start_compute(now, req_id)
        elif kind == "gil_ready":
            shared[("read", req_id)] = read_ms
        elif kind == "done_read":
            server_free(now)
            finish_read(now, req_id)
        elif kind == "done_compute":
            server_free(now)
            finish_compute(now, req_id)
    return result
