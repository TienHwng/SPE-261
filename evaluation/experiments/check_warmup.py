"""Transient removal check: is the 5 s warm-up (config.WARMUP_S) long enough?

    uv run python -m evaluation.experiments.check_warmup --phase 2

Moving average of independent replications (pe7, slide 25):
1. cut each measured run into bins of --bin-s seconds by send time; x_ij is
   the mean R of the requests of replication i sent in bin j. Average across
   the replications: xbar_j = (1/m) sum_i x_ij.
2. plot the moving average of 2k + 1 successive values,
   xtilde_j = (1 / (2k + 1)) sum_{l=-k..k} xbar_{j+l}, j = k+1 .. n-k.
3. increase k (--k) until the curve is smooth.
4. the j of the knee is the length of the transient phase: the warm-up is
   long enough when the knee lies left of the dashed line.

The figure shows, for each mechanism and c, the highest load that is not
overloaded (at most 1% of the requests not served): that is where the
transient is longest. An overloaded run never reaches a steady state (its
queue grows until K), so no warm-up length would fix it. The table holds
every cell.

Output: evaluation/results/summary/warmup_phase<N>.csv and
evaluation/results/figures/warmup_phase<N>.png.
"""
from __future__ import annotations

import argparse
import math
import statistics

from evaluation.analysis import plots
from evaluation.analysis.run_summary import NOT_DONE_STATUSES, load_rows, write_table
from evaluation.experiments import config

OVERLOADED_NOT_DONE = 0.01   # same flag as validate_model


def mean_trajectory(runs: list[list[dict]], bin_s: float) -> list[float]:
    """xbar_j: per bin, the mean R of each replication, averaged over the replications."""
    num_bins = math.ceil(config.DURATION_S / bin_s)
    per_rep = []
    for rows in runs:
        bins = [[] for _ in range(num_bins)]
        for row in rows:
            if row["status"] == "OK" and row["t_send"] < config.DURATION_S * 1000:
                bins[int(row["t_send"] / 1000 / bin_s)].append(row["t_recv_client"] - row["t_send"])
        per_rep.append([statistics.fmean(b) if b else float("nan") for b in bins])
    trajectory = []
    for j in range(num_bins):
        values = [rep[j] for rep in per_rep if not math.isnan(rep[j])]
        trajectory.append(statistics.fmean(values) if values else float("nan"))
    return trajectory


def moving_average(values: list[float], k: int) -> list[float]:
    """xtilde_j for j = k .. n-k-1 (0-based); NaN at both ends, where the window does not fit."""
    out = [float("nan")] * len(values)
    for j in range(k, len(values) - k):
        out[j] = statistics.fmean(values[j - k:j + k + 1])
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--phase", type=int, choices=(1, 2), required=True)
    parser.add_argument("--bin-s", type=float, default=1.0)
    parser.add_argument("--k", type=int, default=2)
    args = parser.parse_args()

    cells = {}
    for path in sorted((config.REAL_RAW_DIR / f"phase{args.phase}").glob("*.csv")):
        rows = load_rows(path)
        if rows:
            key = (rows[0]["mechanism"], int(rows[0]["c"]), float(rows[0]["lambda"]))
            cells.setdefault(key, []).append(rows)

    table = []
    curves = {}
    for (mechanism, c, rate), runs in sorted(cells.items()):
        sent = sum(len(rows) for rows in runs)
        not_done = sum(1 for rows in runs for row in rows if row["status"] in NOT_DONE_STATUSES) / sent
        trajectory = mean_trajectory(runs, args.bin_s)
        smooth = moving_average(trajectory, args.k)
        for j, (mean_r, smooth_r) in enumerate(zip(trajectory, smooth)):
            table.append({"mechanism": mechanism, "c": c, "lambda": rate, "reps": len(runs),
                          "overloaded": not_done > OVERLOADED_NOT_DONE, "bin_start_s": j * args.bin_s,
                          "mean_R_ms": mean_r, "moving_avg_R_ms": smooth_r})
        if not_done <= OVERLOADED_NOT_DONE:
            # keep the highest load that is not overloaded (cells are sorted by lambda)
            curves[(mechanism, c)] = (rate, [j * args.bin_s for j in range(len(smooth))], smooth)

    out_path = config.SUMMARY_DIR / f"warmup_phase{args.phase}.csv"
    write_table(out_path, table)
    figure = plots.plot_warmup(curves, config.WARMUP_S, args.k, args.bin_s,
                               config.FIGURES_DIR / f"warmup_phase{args.phase}.png")
    print(f"moving average of {len(cells)} cells, k = {args.k}, bins of {args.bin_s:g} s; "
          f"table {out_path}\nfigure {figure} (find the knee; the dashed line is the warm-up "
          f"of {config.WARMUP_S:g} s)")


if __name__ == "__main__":
    main()
