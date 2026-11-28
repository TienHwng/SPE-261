# SPE-CC-005 phase 2 scenario for BkSys - BkiTevSim Simulation Framework
"""
BkSys Co-Simulation of the asynchronous request server (SPE-CC-005, phase 2).

Event-oriented DES (time unit: ms):
  ClientLP --NETWORK_DATA--> SocketLP --READ_DONE---------------------------> IOWaitLP   (threads)
                             SocketLP --READ_REQUEST--> CPULP --READ_DONE--> IOWaitLP   (eventloop, Java)
  IOWaitLP --APP_DATA--> CPULP --APP_ACK--> CollectorLP
- ClientLP: Poisson arrivals (rate lam) from the same seeded stream as the real client.
- SocketLP: network delay d_net (connect, send, kernel), infinite servers, as the Socket LP of
  scenarios/coroutine_network_sim.py; it never holds a CPU unit.
- Reading the request line: eventloop and Java read on the loop thread / a carrier, so the read waits for
  a free CPU unit in the CPU FIFO queue but takes no CPU time; threads read on the connection's own thread.
- IOWaitLP: pure delay node, infinite servers (IS = fixed delay); d_io never holds a CPU.
- CPULP: c servers, one FIFO queue (collections.deque) shared by reads and CPU work, pluggable service sampler.
- CollectorLP: stamps t_reply; rows follow the shared CSV schema (common/records.py).

The hot path is handle_event/send_event only, O(1) per event; no coroutine or future per request.
Each coroutine_run starts its event chain then awaits wait_until(end_time) so the virtual clock
runs exactly to end_time. Asynchronous components (assignment p.8) come from BkSysCoEventLoop
(see docs/flow.md). Model assumption: the reply takes no time, so t_recv_client = t_reply.
"""
from __future__ import annotations
import functools
import logging
from bisect import bisect_left, bisect_right
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from bkitevsim.core import BkSysCoEventLoop, BkSysCoLogicalProcess, BkSysLogicalProcessState, Event
from common.records import NAN, Row, read_csv, summarize, write_csv
from common.rng import ConstSampler, EmpiricalSampler, ExpSampler, Sampler
from common.spec import DATA_DIR, Cell, lam_of, stream_seed

logger = logging.getLogger(__name__)

# LadderQueue (bkitevsim/queues) maps ts -> int(ts/bucket_width) % 1024; any ts >= 1024*bucket_width
# wraps to a low bucket and pops out of order. Not fixed in the framework: avoided by configuration.
LADDER_BUCKETS = 1024
CLIENT_LP, SOCKET_LP, IO_LP, CPU_LP, COLLECTOR_LP = 1, 2, 3, 4, 5
# The request line is read by a CPU unit (loop thread, carrier) or by the connection's own kernel thread.
READ_ON_CPU = {"eventloop_py312": True, "threads_py313": False, "virtual_java21": True}
READ, BURN = "read", "burn"   # the two kinds of work in the CPU queue
SAMPLED = {"s": ("s_cpu_ms", "service"), "io": ("d_io_ms", "io"), "net": ("d_net_ms", "net")}   # mean key, seed


class ReqEventType(Enum):
    """Event types, vocabulary of scenarios/coroutine_network_sim.py plus internal completions."""
    ARRIVAL = "ARRIVAL"            # client self-event: next Poisson arrival
    NETWORK_DATA = "NETWORK_DATA"  # client -> socket: connection opened, request line sent
    NET_DONE = "NET_DONE"          # network delay of one request ends (internal)
    READ_REQUEST = "READ_REQUEST"  # socket -> CPU: request line waits for a free CPU unit
    READ_DONE = "READ_DONE"        # request line read (t_recv_server) -> I/O wait
    IO_DONE = "IO_DONE"            # I/O wait of one request ends (internal)
    APP_DATA = "APP_DATA"          # request leaves I/O and enters the CPU stage
    CPU_DONE = "CPU_DONE"          # CPU work of one request ends (internal)
    APP_ACK = "APP_ACK"            # reply sent -> collector


@dataclass
class Job:
    """One request; each LP stamps its own instant (ms)."""
    req_id: int
    t_arrive: float
    t_recv: float = NAN
    t_io_end: float = NAN
    t_cpu_start: float = NAN
    t_cpu_end: float = NAN
    t_reply: float = NAN


@dataclass
class SimMonitor:
    """Anti-bugging shared by all LPs; the framework only logs handler exceptions."""
    end_time: float
    last_ts: float = 0.0
    order_violations: int = 0
    handler_errors: int = 0
    dropped_after_end: int = 0
    trace: Optional[List[Tuple[float, str, int]]] = None


@dataclass
class ClientState(BkSysLogicalProcessState):
    """All generated jobs in arrival order (req_id = index)."""
    jobs: List[Job] = field(default_factory=list)


@dataclass
class SocketState(BkSysLogicalProcessState):
    in_net: int = 0


@dataclass
class IOWaitState(BkSysLogicalProcessState):
    in_io: int = 0


@dataclass
class CPUState(BkSysLogicalProcessState):
    busy: int = 0
    max_busy: int = 0
    queue: deque = field(default_factory=deque)   # (READ | BURN, job), FIFO


@dataclass
class CollectorState(BkSysLogicalProcessState):
    done: int = 0


class RequestServerLP(BkSysCoLogicalProcess):
    """Base LP: handler-table dispatch, monitor checks, end-bounded send, passive coroutine."""

    def __init__(self, lp_id: int, state: BkSysLogicalProcessState, monitor: SimMonitor, next_lp: int = 0):
        super().__init__(lp_id, state)
        self.monitor = monitor
        self.next_lp = next_lp

    def handle_event(self, event: Event) -> None:
        """O(1): check non-decreasing timestamps, optionally trace, call the registered handler."""
        m = self.monitor
        if event.timestamp < m.last_ts:
            m.order_violations += 1
        m.last_ts = event.timestamp
        if m.trace is not None:
            m.trace.append((event.timestamp, event.event_type, event.payload.req_id))
        try:
            self._event_handlers[event.event_type](event)
        except Exception:
            m.handler_errors += 1
            raise

    def emit(self, receiver: int, etype: ReqEventType, ts: float, job: Job) -> None:
        """send_event, dropping events past end_time so no timestamp can reach the LadderQueue wrap."""
        if ts > self.monitor.end_time:
            self.monitor.dropped_after_end += 1
            return
        self.send_event(Event(ts, self.lp_id, receiver, etype.value, job))

    def start(self) -> None:
        """Schedule initial events (override)."""

    async def coroutine_run(self) -> None:
        self.start()
        await self.wait_until(self.monitor.end_time)


class ClientLP(RequestServerLP):
    """Open-loop Poisson source: on each ARRIVAL, send the request and schedule the next one."""

    def __init__(self, monitor: SimMonitor, arrival: Sampler, arrival_end: float):
        super().__init__(CLIENT_LP, ClientState(), monitor, SOCKET_LP)
        self.arrival, self.arrival_end = arrival, arrival_end
        self.register_handler(ReqEventType.ARRIVAL.value, self._on_arrival)

    def start(self) -> None:
        self._schedule(0.0)

    def _schedule(self, now: float) -> None:
        t = now + self.arrival()
        if t < self.arrival_end:
            job = Job(len(self.state.jobs), t)
            self.state.jobs.append(job)
            self.emit(self.lp_id, ReqEventType.ARRIVAL, t, job)

    def _on_arrival(self, event: Event) -> None:
        self.emit(self.next_lp, ReqEventType.NETWORK_DATA, event.timestamp, event.payload)
        self._schedule(event.timestamp)


class SocketLP(RequestServerLP):
    """Infinite-server network delay: every request waits net() ms, then is read (threads) or queues for a CPU unit."""

    def __init__(self, monitor: SimMonitor, net: Sampler, read_on_cpu: bool):
        super().__init__(SOCKET_LP, SocketState(), monitor, CPU_LP if read_on_cpu else IO_LP)
        self.net = net
        self.done_type = ReqEventType.READ_REQUEST if read_on_cpu else ReqEventType.READ_DONE
        self.register_handler(ReqEventType.NETWORK_DATA.value, self._on_network_data)
        self.register_handler(ReqEventType.NET_DONE.value, self._on_net_done)

    def _on_network_data(self, event: Event) -> None:
        self.state.in_net += 1
        self.emit(self.lp_id, ReqEventType.NET_DONE, event.timestamp + self.net(), event.payload)

    def _on_net_done(self, event: Event) -> None:
        self.state.in_net -= 1
        self.emit(self.next_lp, self.done_type, event.timestamp, event.payload)


class IOWaitLP(RequestServerLP):
    """Infinite-server delay node: every request read at t_recv waits io() ms independently."""

    def __init__(self, monitor: SimMonitor, io: Sampler):
        super().__init__(IO_LP, IOWaitState(), monitor, CPU_LP)
        self.io = io
        self.register_handler(ReqEventType.READ_DONE.value, self._on_read_done)
        self.register_handler(ReqEventType.IO_DONE.value, self._on_io_done)

    def _on_read_done(self, event: Event) -> None:
        event.payload.t_recv = event.timestamp
        self.state.in_io += 1
        self.emit(self.lp_id, ReqEventType.IO_DONE, event.timestamp + self.io(), event.payload)

    def _on_io_done(self, event: Event) -> None:
        self.state.in_io -= 1
        self.emit(self.next_lp, ReqEventType.APP_DATA, event.timestamp, event.payload)


class CPULP(RequestServerLP):
    """
    c CPU units sharing one FIFO queue of reads and CPU work; w = t_cpu_start - t_io_end.
    A read takes no CPU time: it only waits until a unit is free, then goes on to the I/O wait.
    """

    def __init__(self, monitor: SimMonitor, c: int, service: Sampler):
        super().__init__(CPU_LP, CPUState(), monitor, COLLECTOR_LP)
        self.c, self.service = c, service
        self.register_handler(ReqEventType.READ_REQUEST.value, self._on_read_request)
        self.register_handler(ReqEventType.APP_DATA.value, self._on_app_data)
        self.register_handler(ReqEventType.CPU_DONE.value, self._on_cpu_done)

    def _offer(self, kind: str, job: Job, now: float) -> None:
        """Serve at once if a unit is free (then the queue is empty), else join the FIFO queue."""
        if self.state.busy < self.c:
            self._serve(kind, job, now)
        else:
            self.state.queue.append((kind, job))

    def _serve(self, kind: str, job: Job, now: float) -> None:
        if kind == READ:
            self.emit(IO_LP, ReqEventType.READ_DONE, now, job)
            return
        st = self.state
        st.busy += 1
        st.max_busy = max(st.max_busy, st.busy)
        job.t_cpu_start = now
        self.emit(self.lp_id, ReqEventType.CPU_DONE, now + self.service(), job)

    def _on_read_request(self, event: Event) -> None:
        self._offer(READ, event.payload, event.timestamp)

    def _on_app_data(self, event: Event) -> None:
        event.payload.t_io_end = event.timestamp
        self._offer(BURN, event.payload, event.timestamp)

    def _on_cpu_done(self, event: Event) -> None:
        event.payload.t_cpu_end = event.timestamp
        self.state.busy -= 1
        self.emit(self.next_lp, ReqEventType.APP_ACK, event.timestamp, event.payload)
        while self.state.queue and self.state.busy < self.c:   # reads ahead of the next CPU work pass at once
            self._serve(*self.state.queue.popleft(), event.timestamp)


class CollectorLP(RequestServerLP):
    """Processing-event sink (assignment p.3): stamps the reply instant."""

    def __init__(self, monitor: SimMonitor):
        super().__init__(COLLECTOR_LP, CollectorState(), monitor)
        self.register_handler(ReqEventType.APP_ACK.value, self._on_app_ack)

    def _on_app_ack(self, event: Event) -> None:
        event.payload.t_reply = event.timestamp
        self.state.done += 1


def create_request_server_sim(arrival: Sampler, io: Sampler, service: Sampler, c: int,
                              arrival_end: float, end_time: float, bucket_width: Optional[float] = None,
                              trace: bool = False, net: Optional[Sampler] = None, read_on_cpu: bool = False) -> tuple:
    """
    Build the event loop and the five LPs (ms). bucket_width >= end_time*1.1/1024 keeps every
    timestamp below the LadderQueue wrap point (asserted here). net defaults to no network delay.

    Returns:
        Tuple of (event_loop, client_lp, socket_lp, io_lp, cpu_lp, collector_lp)
    """
    bucket_width = bucket_width or end_time * 1.1 / LADDER_BUCKETS
    assert bucket_width * LADDER_BUCKETS >= end_time * 1.1 - 1e-9, "LadderQueue would wrap"
    monitor = SimMonitor(end_time, trace=[] if trace else None)
    event_loop = BkSysCoEventLoop(end_time=end_time, bucket_width=bucket_width)
    lps = (ClientLP(monitor, arrival, arrival_end), SocketLP(monitor, net or ConstSampler(0.0), read_on_cpu),
           IOWaitLP(monitor, io), CPULP(monitor, c, service), CollectorLP(monitor))
    for lp in lps:
        event_loop.register_lp(lp)
        lp.set_event_loop(event_loop)
    return (event_loop, *lps)


def check_run(client: ClientLP, socket: SocketLP, io_lp: IOWaitLP, cpu: CPULP,
              collector: CollectorLP) -> Dict[str, int]:
    """Anti-bugging: jobs left = generated - serviced must equal jobs still inside; c respected."""
    m = client.monitor
    generated, done = len(client.state.jobs), collector.state.done
    inside = socket.state.in_net + io_lp.state.in_io + cpu.state.busy + len(cpu.state.queue)
    checks = {"generated": generated, "done": done, "jobs_left": generated - done, "inside": inside,
              "max_busy": cpu.state.max_busy, "order_violations": m.order_violations,
              "handler_errors": m.handler_errors, "dropped_after_end": m.dropped_after_end}
    # A dropped (past end_time) NET_DONE/IO_DONE/CPU_DONE leaves its job counted in in_net/in_io/busy.
    assert generated - done == inside, checks
    assert m.order_violations == 0 and m.handler_errors == 0 and cpu.state.max_busy <= cpu.c, checks
    return checks


def run_request_server_sim(arrival: Sampler, io: Sampler, service: Sampler, c: int, arrival_end: float,
                           end_time: float, trace: bool = False, net: Optional[Sampler] = None,
                           read_on_cpu: bool = False):
    """Create, run and check one simulation. Returns (jobs, checks, trace)."""
    event_loop, *lps = create_request_server_sim(arrival, io, service, c, arrival_end, end_time,
                                                 trace=trace, net=net, read_on_cpu=read_on_cpu)
    event_loop.run()
    assert event_loop.current_time == end_time, "virtual clock must reach end_time"
    return lps[0].state.jobs, check_run(*lps), lps[0].monitor.trace


def job_rows(jobs: List[Job], cell: Cell):
    """CSV rows in the shared schema; the reply takes no time in the model: t_recv_client = t_reply."""
    for j in jobs:
        yield Row(cell.mechanism, cell.c, cell.lam, cell.rep, j.req_id, j.t_arrive, j.t_recv,
                  j.t_cpu_start, j.t_cpu_end, j.t_reply, j.t_reply, j.t_io_end)


@functools.lru_cache(maxsize=None)
def trace_values(real_dir: Path, mechanism: str, c: int, lam: float, metric: str) -> Tuple[float, ...]:
    """
    Service ('s'), I/O ('io') or network ('net') times of every completed request in
    <real_dir>/{mech}_c{c}_l{lam}_r*.csv. 'net' = t_recv_server - t_send of the requests that found a free
    CPU unit (fewer than c CPU stages overlap [t_send, t_recv_server]), so it holds no queueing.
    """
    out = []
    for path in sorted(Path(real_dir).glob(f"{mechanism}_c{c}_l{lam:g}_r*.csv")):
        rows = [r for r in read_csv(path) if r.t_reply == r.t_reply]   # not nan
        if metric == "net":
            starts, ends = sorted(r.t_cpu_start for r in rows), sorted(r.t_cpu_end for r in rows)
            out += [r.t_recv_server - r.t_send for r in rows
                    if bisect_left(starts, r.t_recv_server) - bisect_right(ends, r.t_send) < c]
        else:
            out += [r.t_cpu_end - r.t_cpu_start if metric == "s" else r.t_io_end - r.t_recv_server for r in rows]
    return tuple(out)


def make_sampler(kind: str, cell: Cell, cfg: Dict, metric: str, real_dir: Path) -> Sampler:
    """const | exp | empirical (trace of the lowest lam, same mechanism and c); own seeded stream."""
    key, stream = SAMPLED[metric]
    mean, seed = cfg[key], stream_seed(stream, cell.rep)
    if kind == "exp":
        return ExpSampler(mean, seed)
    if kind == "empirical":
        values = trace_values(real_dir, cell.mechanism, cell.c, lam_of(cfg, cell.c, min(cfg["rho_offered_levels"])), metric)
        if values:
            return EmpiricalSampler(values, seed)
        logger.warning("no real trace for %s c=%d (%s); falling back to const", cell.mechanism, cell.c, metric)
    return ConstSampler(mean)


def simulate_cell(cell: Cell, cfg: Dict, out_dir: Path = DATA_DIR / "sim") -> Path:
    """Simulate one grid cell with the same arrival stream as the real client; traces from <out_dir>/../real."""
    real_dir = Path(out_dir).parent / "real"
    sampler = lambda kind, metric: make_sampler(cfg[kind], cell, cfg, metric, real_dir)
    arrival_end = (cfg["warmup_s"] + cfg["duration_s"]) * 1000.0
    jobs, checks, _ = run_request_server_sim(
        ExpSampler(1000.0 / cell.lam, stream_seed("arrival", cell.rep)), sampler("sim_io", "io"),
        sampler("sim_service", "s"), cell.c, arrival_end, arrival_end + cfg["drain_s"] * 1000.0,
        net=sampler("sim_net", "net"), read_on_cpu=READ_ON_CPU[cell.mechanism])
    logger.info("%s %s", cell.csv_name(), checks)
    path = Path(out_dir) / cell.csv_name()
    write_csv(path, job_rows(jobs, cell))
    return path


def run_request_server_demo():
    """Run a short trace and one M/M/c cell next to its analytical reference."""
    from analysis.theory import mmc, tandem_delay_then

    print("\n[===---BkSys Co-Simulation Request Server Demo---===]")
    _, checks, trace = run_request_server_sim(ConstSampler(30.0), ConstSampler(100.0), ConstSampler(20.0),
                                              1, 100.0, 300.0, trace=True)
    print("\n--- Deterministic trace (3 requests, d_io=100, s=20, every 30 ms) ---")
    for ts, etype, rid in trace:
        print(f"  t={ts:7.3f}  req {rid}  {etype}")
    print(f"  checks: {checks}")

    lam, c = 0.08, 2  # per ms
    cell = Cell("demo", c, lam * 1000, 1)
    jobs, checks, _ = run_request_server_sim(ExpSampler(1 / lam, stream_seed("arrival", 1)), ConstSampler(100.0),
                                             ExpSampler(20.0, stream_seed("service", 1)), c, 60_000.0, 70_000.0)
    s = summarize(job_rows(jobs, cell), warmup_ms=5_000, duration_ms=55_000)
    ref = tandem_delay_then(mmc(lam, 0.05, c), lam, 100.0)
    print(f"\n--- d_io=100 + M/M/{c}, lam={lam * 1000:g}/s, s=exp(20) ---")
    print(f"  sim:    r={s['r_server_mean']:.2f} ms  w={s['w_mean']:.2f}  U={s['utilization']:.3f}  "
          f"X={s['throughput']:.2f}/s")
    print(f"  theory: r={ref['r']:.2f} ms  w={ref['w']:.2f}  U={ref['utilization']:.3f}  (time-shift assumption)")
    print(f"  checks: {checks}")
    return checks


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.WARNING,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    run_request_server_demo()
