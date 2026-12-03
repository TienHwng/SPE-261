"""Builds and runs the server model for one mechanism.

    uv run python -m simulation.build_model --mechanism loom --num-cores 4 --rate 160 --rep 1

Mapping of mechanisms to model parameters (dev-spec.md, section 5):
    asyncio      c = 1,         no thread pool,  one job per server, compute first
    threads      c = cores,     ThreadPool(T),   processor sharing
    threads_gil  c = 1,         ThreadPool(T),   processor sharing (the GIL)
    loom         c = carriers,  no thread pool,  one job per server, compute first
"""
from __future__ import annotations

import argparse
import csv
import logging
from dataclasses import dataclass
from pathlib import Path

from bkitevsim import fixes
from bkitevsim.core import BkSysCoEventLoop
from evaluation.experiments import config
from evaluation.experiments.workload import Request, make_workload
from real_system.load_generator import CSV_REQUEST_COLUMNS
from simulation.client_lp import ClientLP
from simulation.collector_lp import CollectorLP
from simulation.cpu_lp import CpuLP
from simulation.event_types import (CLIENT_LP_ID, COLLECTOR_LP_ID, CPU_LP_ID, IO_WAIT_LP_ID, SOCKET_LP_ID,
                                    THREAD_POOL_LP_ID)
from simulation.io_wait_lp import IoWaitLP
from simulation.socket_lp import SocketLP
from simulation.thread_pool_lp import ThreadPoolLP

logger = logging.getLogger(__name__)


@dataclass
class ModelSettings:
    num_cpu_servers: int                 # c
    num_threads: int | None = None       # T; None = no thread pool
    io_wait_ms: float = config.IO_WAIT_MS
    max_in_system: int = config.MAX_IN_SYSTEM
    network_delay_ms: float = 0.0        # one way
    read_on_cpu: bool = True             # the read waits for a free CPU server too
    read_ms: float = 0.0                 # CPU to read and parse one request
    cpu_scale: float = 1.0               # compute time = cpu_ms_req * cpu_scale
    cpu_fixed_ms: float | None = None    # verification only: constant compute time (M/D/c)
    compute_first: bool = False          # queue order on the CPU, see CpuLP
    sharing: bool = False                # processor sharing on the CPU (kernel threads), see CpuLP
    backlog: int | None = None           # connections that can wait to be read; None = no limit
    read_gil_wait_ms: float = 0.0        # GIL only: wait for the GIL before a read, see CpuLP
    warmup_ms: float = config.WARMUP_S * 1000


@dataclass
class SimulationResult:
    rows: list[dict]
    mean_in_system: float                # time-weighted N after warm-up
    end_ms: float
    socket_stats: dict                   # request counts at the socket (conservation check)
    loop_stats: dict


def settings_for(mechanism: str, num_cores: int, **overrides) -> ModelSettings:
    num_threads = config.NUM_THREADS if config.uses_thread_pool(mechanism) else None
    settings = {"num_cpu_servers": config.cpu_servers(mechanism, num_cores), "num_threads": num_threads,
                "compute_first": config.COMPUTE_FIRST[mechanism], "sharing": config.CPU_SHARING[mechanism],
                "backlog": config.BACKLOG, "read_gil_wait_ms": config.read_gil_wait_ms(mechanism)}
    settings.update(overrides)
    return ModelSettings(**settings)


def create_server_sim(settings: ModelSettings, workload: list[Request]) -> tuple[BkSysCoEventLoop, dict]:
    """Wire the LPs together. Returns (event_loop, {name: lp})."""
    fixes.set_fixed(True)  # the original framework loses events with several workers (F1, F5)
    # Wide buckets on purpose: LadderQueue.push checks `idx in list_of_buckets`,
    # a linear scan, so 1 ms buckets over a 300 s run made the run quadratic.
    # Order inside a bucket is still exact (bisect), so this only changes speed.
    event_loop = BkSysCoEventLoop(end_time=float("inf"), bucket_width=1000.0)

    if settings.num_threads is None:
        app_lp_id = IO_WAIT_LP_ID
        cpu_reply_lp_id = SOCKET_LP_ID
    else:
        app_lp_id = THREAD_POOL_LP_ID
        cpu_reply_lp_id = THREAD_POOL_LP_ID  # the pool gets its thread back first

    lps = {
        "client": ClientLP(CLIENT_LP_ID, socket_lp_id=SOCKET_LP_ID, workload=workload,
                           network_delay_ms=settings.network_delay_ms),
        "socket": SocketLP(SOCKET_LP_ID, client_lp_id=CLIENT_LP_ID, app_lp_id=app_lp_id,
                           cpu_lp_id=CPU_LP_ID, read_on_cpu=settings.read_on_cpu,
                           max_in_system=settings.max_in_system, network_delay_ms=settings.network_delay_ms,
                           warmup_ms=settings.warmup_ms, backlog=settings.backlog),
        "io_wait": IoWaitLP(IO_WAIT_LP_ID, cpu_lp_id=CPU_LP_ID, io_wait_ms=settings.io_wait_ms),
        "cpu": CpuLP(CPU_LP_ID, read_done_lp_id=SOCKET_LP_ID, reply_lp_id=cpu_reply_lp_id,
                     num_servers=settings.num_cpu_servers, cpu_scale=settings.cpu_scale, read_ms=settings.read_ms,
                     cpu_fixed_ms=settings.cpu_fixed_ms, compute_first=settings.compute_first,
                     sharing=settings.sharing, read_gil_wait_ms=settings.read_gil_wait_ms),
        "collector": CollectorLP(COLLECTOR_LP_ID),
    }
    if settings.num_threads is not None:
        lps["thread_pool"] = ThreadPoolLP(THREAD_POOL_LP_ID, io_wait_lp_id=IO_WAIT_LP_ID,
                                          socket_lp_id=SOCKET_LP_ID, num_threads=settings.num_threads)
    for lp in lps.values():
        event_loop.register_lp(lp)
        lp.set_event_loop(event_loop)
    return event_loop, lps


def run_simulation(settings: ModelSettings, workload: list[Request]) -> SimulationResult:
    # The CPU workers wait for CPU_WORK forever by design, so the framework's
    # end-of-run warning about "LPs waiting for events" is expected noise.
    logging.getLogger("bkitevsim").setLevel(logging.ERROR)
    event_loop, lps = create_server_sim(settings, workload)
    loop_stats = event_loop.run()
    end_ms = event_loop.current_time
    rows = sorted(lps["collector"].rows, key=lambda row: row["req_id"])
    return SimulationResult(rows=rows, mean_in_system=lps["socket"].number_in_system.mean(end_ms), end_ms=end_ms,
                            socket_stats=dict(lps["socket"].state.stats),
                            loop_stats=loop_stats)


def write_rows(path: Path, mechanism: str, num_cores: int, rate_per_s: float, rep: int, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["mechanism", "c", "lambda", "rep"] + CSV_REQUEST_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({"mechanism": mechanism, "c": num_cores, "lambda": rate_per_s, "rep": rep, **row})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mechanism", choices=config.MECHANISMS, required=True)
    parser.add_argument("--num-cores", type=int, required=True)
    parser.add_argument("--rate", type=float, required=True)
    parser.add_argument("--rep", type=int, default=1)
    parser.add_argument("--duration-s", type=float, default=config.DURATION_S)
    parser.add_argument("--out", type=Path, help="optional CSV path for the per-request rows")
    args = parser.parse_args()

    settings = settings_for(args.mechanism, args.num_cores)
    workload = make_workload(args.rate, args.duration_s, config.CPU_MEAN_MS, args.rep)
    result = run_simulation(settings, workload)
    ok_rows = [row for row in result.rows if row["status"] == "OK" and row["t_send"] >= settings.warmup_ms]
    mean_response_ms = sum(row["t_recv_client"] - row["t_send"] for row in ok_rows) / max(1, len(ok_rows))
    print(f"{args.mechanism} c={args.num_cores} lambda={args.rate:g}: {len(result.rows)} requests, "
          f"R mean {mean_response_ms:.2f} ms, N mean {result.mean_in_system:.2f}, "
          f"wall {result.loop_stats['wall_time']:.2f} s")
    print(result.socket_stats)
    if args.out:
        write_rows(args.out, args.mechanism, args.num_cores, args.rate, args.rep, result.rows)


if __name__ == "__main__":
    main()
