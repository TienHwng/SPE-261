"""
One CSV schema, one writer, one reader, one summary for real and simulated runs.

Metric definitions: w = t_cpu_start - t_io_end, s = t_cpu_end - t_cpu_start,
r_server = t_reply - t_recv_server, r_client = t_recv_client - t_send (all in ms).
"""
from __future__ import annotations
import csv
import math
from collections import namedtuple
from itertools import accumulate
from pathlib import Path
from typing import Dict, Iterable, Iterator, Optional, Sequence

from common.spec import CSV_FIELDS

Row = namedtuple("Row", ["lam" if f == "lambda" else f for f in CSV_FIELDS])
NAN = float("nan")


def write_csv(path: Path, rows: Iterable[Sequence]) -> None:
    """Write all rows once, at the end of a run (no I/O while measuring)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(CSV_FIELDS)
        out.writerows([r[0], r[1], f"{r[2]:g}", r[3], r[4], *(f"{t:.3f}" for t in r[5:])] for r in rows)


def read_csv(path: Path) -> Iterator[Row]:
    """Stream rows of one run file, converting types (missing stamps read as nan)."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)
        for v in reader:
            yield Row(v[0], int(v[1]), float(v[2]), int(v[3]), int(v[4]), *map(float, v[5:]))


def quantile(values: Sequence[float], alpha: float) -> float:
    """alpha-quantile = element [(n-1)*alpha + 1] of the sorted data, half rounds down (Jain p.194)."""
    xs = sorted(values)
    k = math.ceil((len(xs) - 1) * alpha + 0.5 - 1e-9)
    return xs[min(max(k, 1), len(xs)) - 1] if xs else NAN


def summarize(rows: Iterable[Row], warmup_ms: float, duration_ms: float,
              t0: Optional[float] = None) -> Dict[str, float]:
    """
    One pass over a run. Window = [t0+warmup, t0+warmup+duration), t0 = first t_send.
    Per-job metrics use completed jobs whose t_send lies in the window; throughput = their
    count / window length. n_mean and utilization are time averages over the window,
    so Little's law and the utilization law can be checked on any run.
    """
    lo = hi = c = None
    sent, r_srv, r_cli = 0, [], []
    sum_w = sum_s = area_n = area_busy = 0.0
    for row in rows:
        if lo is None:
            lo = (row.t_send if t0 is None else t0) + warmup_ms
            hi, c = lo + duration_ms, row.c
        done = not math.isnan(row.t_reply)
        if not math.isnan(row.t_recv_server):    # time in server, open jobs counted until window end
            area_n += max(0.0, min(row.t_reply if done else hi, hi) - max(row.t_recv_server, lo))
        if not math.isnan(row.t_cpu_end):
            area_busy += max(0.0, min(row.t_cpu_end, hi) - max(row.t_cpu_start, lo))
        if lo <= row.t_send < hi:
            sent += 1
            if done and not math.isnan(row.t_recv_client):
                r_srv.append(row.t_reply - row.t_recv_server)
                r_cli.append(row.t_recv_client - row.t_send)
                sum_w += row.t_cpu_start - row.t_io_end
                sum_s += row.t_cpu_end - row.t_cpu_start
    k = len(r_srv)
    mean = (lambda total: total / k if k else NAN)
    return {"n_sent": sent, "n_done": k, "throughput": k / (duration_ms / 1000.0),
            "r_server_mean": mean(sum(r_srv)), "r_server_p95": quantile(r_srv, 0.95),
            "r_client_mean": mean(sum(r_cli)), "r_client_p95": quantile(r_cli, 0.95),
            "w_mean": mean(sum_w), "s_mean": mean(sum_s),
            "n_mean": area_n / duration_ms, "utilization": area_busy / ((c or 1) * duration_ms)}


def max_overlap(intervals: Iterable[Sequence[float]]) -> int:
    """Largest number of simultaneously open [start, end) intervals: sweep over sorted endpoints, O(n log n)."""
    points = sorted(p for a, b in intervals for p in ((a, 1), (b, -1)))   # ends sort before starts
    return max(accumulate(d for _, d in points), default=0)
