"""Per-run metrics from one per-request CSV (measured or simulated, same format).

Only requests SENT after the warm-up and before the end of the schedule are
analysed (initial data deletion, pe7).
"""
from __future__ import annotations

import csv
import json
import math
import statistics
from pathlib import Path

from evaluation.analysis.confidence_interval import mean_ci

TIME_COLUMNS = ["cpu_ms_req", "t_send", "t_recv_server", "t_io_start", "t_io_done", "t_cpu_start", "t_cpu_end",
                "t_reply", "t_recv_client", "net_overhead"]
NOT_DONE_STATUSES = ("REJ", "REFUSED", "ERR", "TIMEOUT", "ERR_CLOCK")


def load_rows(csv_path: Path) -> list[dict]:
    rows = []
    with open(csv_path, newline="") as f:
        for row in csv.DictReader(f):
            for name in TIME_COLUMNS:
                row[name] = float(row[name]) if row[name] != "" else float("nan")
            rows.append(row)
    return rows


def load_run_info(csv_path: Path) -> dict:
    info_path = csv_path.with_suffix(".json")
    return json.loads(info_path.read_text()) if info_path.exists() else {}


def percentile(sorted_values: list[float], q: float) -> float:
    """q-quantile of an already sorted list: the [1 + q(n - 1)]-th element,
    [.] rounded to the nearest integer (pe7, slide 35; Jain 1991)."""
    if not sorted_values:
        return float("nan")
    rank = math.floor(1 + q * (len(sorted_values) - 1) + 0.5)  # 1-based, halves round up
    return sorted_values[rank - 1]


def mean_or_nan(values: list[float]) -> float:
    return statistics.fmean(values) if values else float("nan")


def summarize_run(rows: list[dict], warmup_s: float, duration_s: float, server_cpu_s: float | None = None) -> dict:
    window_s = duration_s - warmup_s
    analysed = [r for r in rows if warmup_s * 1000 <= r["t_send"] < duration_s * 1000]
    ok = [r for r in analysed if r["status"] == "OK"]
    num_not_done = sum(1 for r in analysed if r["status"] in NOT_DONE_STATUSES)
    response_ms = sorted(r["t_recv_client"] - r["t_send"] for r in ok)

    summary = {
        "n_sent": len(analysed),
        "n_ok": len(ok),
        "n_rejected": sum(1 for r in analysed if r["status"] == "REJ"),
        "n_refused": sum(1 for r in analysed if r["status"] == "REFUSED"),
        "n_errors": sum(1 for r in analysed if r["status"] in ("ERR", "TIMEOUT", "ERR_CLOCK")),
        "not_done_fraction": num_not_done / len(analysed) if analysed else float("nan"),
        "throughput_per_s": len(ok) / window_s,
        "R_mean_ms": mean_or_nan(response_ms),
        "R_p95_ms": percentile(response_ms, 0.95),
        "R_p99_ms": percentile(response_ms, 0.99),
        "cpu_wait_mean_ms": mean_or_nan([r["t_cpu_start"] - r["t_io_done"] for r in ok]),
        "thread_wait_mean_ms": mean_or_nan([r["t_io_start"] - r["t_recv_server"] for r in ok]),
        "service_mean_ms": mean_or_nan([r["t_cpu_end"] - r["t_cpu_start"] for r in ok]),
        "cpu_req_mean_ms": mean_or_nan([r["cpu_ms_req"] for r in ok]),
        "net_overhead_mean_ms": mean_or_nan([r["net_overhead"] for r in ok]),
        "net_overhead_p10_ms": percentile(sorted(r["net_overhead"] for r in ok), 0.10),
        # From sending until the server has read the request: network plus the
        # wait in the accept backlog (connections not yet read).
        "read_wait_mean_ms": mean_or_nan([r["t_recv_server"] - r["t_send"] for r in ok]),
        # Connections the server read (answered OK or REJ), per second.
        "read_per_s": (len(ok) + sum(1 for r in analysed if r["status"] == "REJ")) / window_s,
    }
    # Little's law gives the mean number in the server without sampling N(t).
    summary["N_little"] = summary["throughput_per_s"] * summary["R_mean_ms"] / 1000
    if server_cpu_s is not None and ok:
        summary["server_cpu_per_req_ms"] = server_cpu_s * 1000 / len(ok)
    else:
        summary["server_cpu_per_req_ms"] = float("nan")
    return summary


def summarize_csv(csv_path: Path, warmup_s: float, duration_s: float) -> dict:
    """Summary of one CSV plus its labels. Uses the .json next to it when there is one."""
    info = load_run_info(csv_path)
    rows = load_rows(csv_path)
    server_cpu_s = info.get("server_cpu_s_after_warmup")
    summary = summarize_run(rows, info.get("warmup_s", warmup_s), info.get("duration_s", duration_s), server_cpu_s)
    first = rows[0] if rows else {}
    return {"mechanism": first.get("mechanism", ""), "c": int(first.get("c", 0) or 0),
            "lambda": float(first.get("lambda", "nan") or "nan"), "rep": int(first.get("rep", 0) or 0),
            "n_connection_errors": info.get("num_connection_errors", 0),
            # How late the load generator sent its requests (measured runs only):
            # small values show the schedule was really open loop.
            "send_late_p99_ms": info.get("send_late_p99_ms", float("nan")), **summary}


def group_cells(run_summaries: list[dict], metrics: list[str], keys=("mechanism", "c", "lambda")) -> list[dict]:
    """One row per design cell: mean and 95% CI half-width of each metric over the replications."""
    groups = {}
    for run in run_summaries:
        groups.setdefault(tuple(run[k] for k in keys), []).append(run)
    cells = []
    for key in sorted(groups):
        runs = groups[key]
        cell = dict(zip(keys, key))
        cell["reps"] = len(runs)
        for metric in metrics:
            mean, half = mean_ci([run[metric] for run in runs])
            cell[metric] = mean
            cell[metric + "_ci"] = half
        cells.append(cell)
    return cells


def write_table(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = []
    for row in rows:
        for name in row:
            if name not in columns:
                columns.append(name)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items()})


def read_table(path: Path) -> list[dict]:
    rows = []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            for k, v in row.items():
                try:
                    row[k] = float(v)
                except ValueError:
                    pass
            rows.append(row)
    return rows
