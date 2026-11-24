"""Rebuild the server-side timestamps of already measured CSVs with the current rule.

    uv run python -m experiments.rebuild_server_times results/raw/real/phase1

The server offsets (io_start - t_recv, ...) are recovered exactly from the old
columns, then placed on the client clock again with load_generator.build_row.
Only the absolute positions of the server timestamps change; R, waits and
service times are differences on one clock and stay the same.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

from experiments.workload import Request
from real_system.load_generator import build_row


def rebuild_file(path: Path) -> int:
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        columns = reader.fieldnames
        rows = list(reader)
    changed = 0
    for row in rows:
        if row["status"] != "OK":
            continue
        t_recv = float(row["t_recv_server"])
        offsets_us = [round((float(row[name]) - t_recv) * 1000)
                      for name in ("t_io_start", "t_io_done", "t_cpu_start", "t_cpu_end", "t_reply")]
        request = Request(req_id=int(row["req_id"]), send_at_s=0.0, cpu_ms=float(row["cpu_ms_req"]))
        new = build_row(request, "OK", float(row["t_send"]), float(row["t_recv_client"]), offsets_us)
        for name in ("t_recv_server", "t_io_start", "t_io_done", "t_cpu_start", "t_cpu_end", "t_reply",
                     "net_overhead"):
            row[name] = new[name]
        changed += 1
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    return changed


def main() -> None:
    for folder in sys.argv[1:]:
        for path in sorted(Path(folder).glob("*.csv")):
            print(f"{path.name}: {rebuild_file(path)} rows rebuilt")


if __name__ == "__main__":
    main()
