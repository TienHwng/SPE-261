"""
Open-loop load generator shared by the three servers: one TCP connection per request.

Inter-arrival times come from ExpSampler seeded by rep, the same stream the
simulator uses, so real and simulated runs see the same arrival sequence. Sends are scheduled at
absolute instants (t_next += tau), so the schedule never drifts; t_send is stamped right before
connecting. The client is the only CSV writer and writes once, after the run (no I/O while measuring).
    python3.12 -m client.loadgen --mechanism eventloop_py312 --c 1 --lam 10 --rep 1
"""
from __future__ import annotations
import argparse
import asyncio
import logging
from pathlib import Path
from typing import Dict, List, Tuple

from common.records import NAN, write_csv
from common.rng import ExpSampler
from common.spec import DATA_DIR, Cell, now_ms, parse_reply, stream_seed

logger = logging.getLogger("loadgen")
LAG_WARN_MS = 2.0  # mean scheduling lag above this means the client itself is a bottleneck


async def one_request(host: str, port: int, req_id: int, t_send: Dict[int, float]) -> Tuple[float, ...]:
    """Connect, send "<req_id>\\n", read the reply. Returns the stamps after t_send in CSV order."""
    t_send[req_id] = now_ms()
    try:
        reader, writer = await asyncio.open_connection(host, port)
        writer.write(f"{req_id}\n".encode())
        await writer.drain()
        line = await reader.readline()
        t_recv_client = now_ms()
        writer.close()
        rid, stamps = parse_reply(line)
        if rid != req_id or len(stamps) != 5:
            raise ValueError(f"bad reply {line!r}")
        t_recv, t_io_end, *cpu_and_reply = stamps
        return (t_recv, *cpu_and_reply, t_recv_client, t_io_end)
    except (OSError, ValueError) as e:
        logger.warning("req %d failed: %s", req_id, e)
        return (NAN,) * 6


async def run_load(cell: Cell, host: str, port: int, warmup_s: float, duration_s: float, drain_s: float) -> List[tuple]:
    """Send Poisson arrivals during warmup+duration, wait up to drain_s for replies, return CSV rows."""
    tau = ExpSampler(1000.0 / cell.lam, stream_seed("arrival", cell.rep))
    loop = asyncio.get_running_loop()
    start, offset, horizon = loop.time(), 0.0, (warmup_s + duration_s) * 1000.0
    t_send: Dict[int, float] = {}
    tasks: List[asyncio.Task] = []
    lag_sum = lag_max = 0.0
    while True:
        offset += tau()                                  # absolute schedule: start + sum(tau)
        if offset >= horizon:
            break
        target = start + offset / 1000.0
        await asyncio.sleep(max(0.0, target - loop.time()))   # always yields, so started tasks stamp t_send
        lag = (loop.time() - target) * 1000.0
        lag_sum, lag_max = lag_sum + lag, max(lag_max, lag)
        tasks.append(loop.create_task(one_request(host, port, len(tasks), t_send)))
    done, pending = await asyncio.wait(tasks, timeout=drain_s) if tasks else (set(), set())
    for t in pending:
        t.cancel()
    lag_mean = lag_sum / max(1, len(tasks))
    (logger.warning if lag_mean > LAG_WARN_MS else logger.info)(
        "sent=%d unfinished=%d schedule lag mean=%.3f ms max=%.3f ms", len(tasks), len(pending), lag_mean, lag_max)
    rows = []
    for i, t in enumerate(tasks):
        result = t.result() if t in done else (NAN,) * 6
        rows.append((cell.mechanism, cell.c, cell.lam, cell.rep, i, t_send.get(i, NAN), *result))
    return rows


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mechanism", required=True)
    for flag, typ, default in (("--c", int, None), ("--lam", float, None), ("--rep", int, 1), ("--port", int, 9000),
                               ("--warmup-s", float, 10.0), ("--duration-s", float, 60.0), ("--drain-s", float, 10.0)):
        p.add_argument(flag, type=typ, default=default, required=default is None)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--out", type=Path, default=None, help="CSV path (default data/real/<cell>.csv)")
    a = p.parse_args()
    cell = Cell(a.mechanism, a.c, a.lam, a.rep)
    rows = asyncio.run(run_load(cell, a.host, a.port, a.warmup_s, a.duration_s, a.drain_s))
    out = a.out or DATA_DIR / "real" / cell.csv_name()
    write_csv(out, rows)
    logger.info("wrote %d rows to %s", len(rows), out)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    main()
