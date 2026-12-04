"""Evidence for config.COMPUTE_FIRST: does a waiting compute go before a waiting read?

    uv run python -m evaluation.experiments.check_compute_first --phase 1

In the asyncio and Loom servers, a task that wakes up after its I/O goes to the
ready queue (the loop's, or its carrier's), while a new connection has to wait
until it is accepted and read. If that is so, a read that had to wait should
almost never happen while some request is waiting for the CPU after its I/O.

For each measured run (status OK only):
  a read is DELAYED when t_recv_server - t_send > 5 ms (the network itself
  takes about 0.5 ms one way; 5 ms is a team choice);
  a compute is WAITING at time t when t_io_done < t < t_cpu_start.
The table gives, per cell (replications pooled), the number of delayed reads
and the share of them that happened while no compute was waiting. A share
near 100% supports compute first; FIFO would give a much lower share at high
load. Cells with fewer than 30 delayed reads are listed but say little.

Output: evaluation/results/summary/compute_first_phase<N>.csv
"""
from __future__ import annotations

import argparse
import bisect
from collections import defaultdict

from evaluation.analysis.run_summary import load_rows, write_table
from evaluation.experiments import config

DELAYED_READ_MS = 5.0
MIN_DELAYED_READS = 30
MECHANISMS = ("asyncio", "loom")   # the two that serve one job at a time per worker


def count_delayed_reads(rows: list[dict]) -> tuple[int, int]:
    """(delayed reads, delayed reads with no compute waiting) for one run."""
    ok = [row for row in rows if row["status"] == "OK"]
    # Waits sorted by t_io_done, with the running max of t_cpu_start: some
    # compute is waiting at t exactly when a wait that began before t ends after t.
    waits = sorted((row["t_io_done"], row["t_cpu_start"]) for row in ok)
    starts = [start for start, _ in waits]
    latest_end = []
    for _, end in waits:
        latest_end.append(max(end, latest_end[-1]) if latest_end else end)
    delayed = free = 0
    for row in ok:
        t_read = row["t_recv_server"]
        if t_read - row["t_send"] <= DELAYED_READ_MS:
            continue
        delayed += 1
        before = bisect.bisect_left(starts, t_read)
        if before == 0 or latest_end[before - 1] <= t_read:
            free += 1
    return delayed, free


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--phase", type=int, choices=(1, 2), required=True)
    args = parser.parse_args()

    totals = defaultdict(lambda: [0, 0])
    for path in sorted((config.REAL_RAW_DIR / f"phase{args.phase}").glob("*.csv")):
        rows = load_rows(path)
        if not rows or rows[0]["mechanism"] not in MECHANISMS:
            continue
        key = (rows[0]["mechanism"], int(rows[0]["c"]), float(rows[0]["lambda"]))
        delayed, free = count_delayed_reads(rows)
        totals[key][0] += delayed
        totals[key][1] += free

    table = []
    for (mechanism, c, rate), (delayed, free) in sorted(totals.items()):
        share = free / delayed if delayed else float("nan")
        table.append({"mechanism": mechanism, "c": c, "lambda": rate, "delayed_reads": delayed,
                      "share_with_no_compute_waiting": share})
        note = "" if delayed >= MIN_DELAYED_READS else "   (too few to judge)"
        print(f"{mechanism:8s} c={c} lambda={rate:5g}: {delayed:6d} delayed reads, "
              f"{100 * share:5.1f}% with no compute waiting{note}")
    shares = [row["share_with_no_compute_waiting"] for row in table if row["delayed_reads"] >= MIN_DELAYED_READS]
    if shares:
        print(f"cells with at least {MIN_DELAYED_READS} delayed reads: {100 * min(shares):.1f}% to {100 * max(shares):.1f}%")
    write_table(config.SUMMARY_DIR / f"compute_first_phase{args.phase}.csv", table)


if __name__ == "__main__":
    main()
