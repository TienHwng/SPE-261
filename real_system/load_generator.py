"""Open-loop load generator: one TCP connection per request, sent on a fixed schedule.

The whole schedule (Poisson arrivals, CPU demands) is made before the run,
and each request is sent at its time whether or not earlier ones were
answered. That is what "open loop" means: a slow server cannot slow the
arrivals down.

All times in the returned rows are in ms from the start of the run, on the
client's clock. Server-side times are rebuilt from the offsets the server
sends back (see protocol.py).
"""
from __future__ import annotations

import asyncio
import time
from typing import Callable

from evaluation.analysis.run_summary import percentile
from evaluation.experiments.workload import Request
from real_system import protocol

CSV_REQUEST_COLUMNS = [
    "req_id", "status", "cpu_ms_req",
    "t_send", "t_recv_server", "t_io_start", "t_io_done", "t_cpu_start", "t_cpu_end", "t_reply",
    "t_recv_client", "net_overhead",
]


# One-way loopback delay when nothing queues: half of the 10th percentile of
# the overhead measured at low load in phase 1 (0.3 - 0.4 ms on our machine).
RETURN_DELAY_MS = 0.35


def ns_to_ms(ns: int) -> float:
    return ns / 1e6


def build_row(request: Request, status: str, t_send_ms: float, t_recv_client_ms: float | None,
              offsets_us: list[int]) -> dict:
    row = {name: "" for name in CSV_REQUEST_COLUMNS}
    row["req_id"] = request.req_id
    row["status"] = status
    row["cpu_ms_req"] = round(request.cpu_ms, 3)
    row["t_send"] = round(t_send_ms, 3)
    if t_recv_client_ms is not None:
        row["t_recv_client"] = round(t_recv_client_ms, 3)
    if status != protocol.OK:
        return row

    io_start, io_done, cpu_start, cpu_end, reply = (x / 1000 for x in offsets_us)
    seen_by_client_ms = t_recv_client_ms - t_send_ms
    net_overhead_ms = seen_by_client_ms - reply
    if net_overhead_ms < 0:
        # The server claims it worked longer than the client waited: a clock bug.
        row["status"] = "ERR_CLOCK"
        return row
    # The overhead is not symmetric. On the way in, a request can wait a long
    # time before a busy loop or carrier reads it; on the way back the reply is
    # written at once. So give the way back a small fixed delay and the way in
    # the rest. (An even split put CPU bursts of the single asyncio loop on top
    # of each other, which cannot happen.)
    return_ms = min(net_overhead_ms / 2, RETURN_DELAY_MS)
    t_recv_server = t_recv_client_ms - reply - return_ms
    row["t_recv_server"] = round(t_recv_server, 3)
    row["t_io_start"] = round(t_recv_server + io_start, 3)
    row["t_io_done"] = round(t_recv_server + io_done, 3)
    row["t_cpu_start"] = round(t_recv_server + cpu_start, 3)
    row["t_cpu_end"] = round(t_recv_server + cpu_end, 3)
    row["t_reply"] = round(t_recv_server + reply, 3)
    row["net_overhead"] = round(net_overhead_ms, 3)
    return row


async def send_one_request(port: int, request: Request, start_ns: int, timeout_s: float) -> dict:
    t_send_ns = time.perf_counter_ns()
    t_send_ms = ns_to_ms(t_send_ns - start_ns)
    writer = None
    try:
        async with asyncio.timeout(timeout_s):
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(protocol.format_request(request.req_id, round(request.cpu_ms * 1000)))
            await writer.drain()
            # The response time ends when the answer line arrives, not at EOF:
            # asyncio only closes the socket on a later loop pass, after the CPU
            # bursts of other requests, and that is not part of the answer.
            answer = await reader.readline()
            t_recv_ns = time.perf_counter_ns()
            # Still read until EOF, so the server closes first and TIME_WAIT
            # stays on its side.
            await reader.read()
    except TimeoutError:
        return build_row(request, "TIMEOUT", t_send_ms, None, [])
    except ConnectionRefusedError:
        # The listen backlog was full: an overloaded server that cannot even
        # accept. That is an outcome of the system ("not done"), not a fault
        # of the measurement.
        return build_row(request, "REFUSED", t_send_ms, None, [])
    except OSError as error:
        print(f"request {request.req_id}: {type(error).__name__}: {error}")
        return build_row(request, "ERR", t_send_ms, None, [])
    finally:
        if writer is not None:
            writer.close()

    t_recv_client_ms = ns_to_ms(t_recv_ns - start_ns)
    try:
        req_id, status, offsets_us = protocol.parse_response(answer)
    except (ValueError, IndexError, UnicodeDecodeError):
        return build_row(request, "ERR", t_send_ms, t_recv_client_ms, [])
    if req_id != str(request.req_id):
        return build_row(request, "ERR", t_send_ms, t_recv_client_ms, [])
    return build_row(request, status, t_send_ms, t_recv_client_ms, offsets_us)


async def run_load(port: int, schedule: list[Request], warmup_s: float, timeout_s: float,
                   on_warmup_end: Callable[[], None] | None = None,
                   on_sending_done: Callable[[], None] | None = None) -> tuple[list[dict], dict]:
    """Send every request of `schedule` on time. Returns (rows, info).

    The two callbacks let the caller sample the server's CPU time exactly at
    the end of the warm-up and when the last request has been sent.
    """
    start_ns = time.perf_counter_ns()
    tasks = []
    send_late_ms = []
    warmup_reported = False
    for request in schedule:
        delay_s = request.send_at_s - (time.perf_counter_ns() - start_ns) / 1e9
        if delay_s > 0:
            await asyncio.sleep(delay_s)
        if not warmup_reported and request.send_at_s >= warmup_s:
            warmup_reported = True
            if on_warmup_end is not None:
                on_warmup_end()
        send_late_ms.append((time.perf_counter_ns() - start_ns) / 1e6 - request.send_at_s * 1000)
        tasks.append(asyncio.create_task(send_one_request(port, request, start_ns, timeout_s)))
    if on_sending_done is not None:
        on_sending_done()
    sending_s = (time.perf_counter_ns() - start_ns) / 1e9

    rows = await asyncio.gather(*tasks)
    send_late_ms.sort()
    info = {
        "num_sent": len(rows),
        "sending_s": round(sending_s, 3),
        "send_late_p50_ms": round(percentile(send_late_ms, 0.50), 3) if send_late_ms else None,
        "send_late_p99_ms": round(percentile(send_late_ms, 0.99), 3) if send_late_ms else None,
        "num_refused": sum(1 for row in rows if row["status"] == "REFUSED"),
        "num_connection_errors": sum(1 for row in rows if row["status"] in ("ERR", "TIMEOUT", "ERR_CLOCK")),
    }
    return list(rows), info
