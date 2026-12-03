"""Step 9 - data analysis of the measured runs.

    uv run python -m evaluation.experiments.analyze_results --phase 1
    uv run python -m evaluation.experiments.analyze_results --phase 2

Phase 1 (2^3 r = 3 screening, factors A = mechanism {asyncio, loom},
B = c {1, 4}, C = rho {0.2, 0.8}): effects by the sign-table method and the
allocation of variation, on log10(R mean). The log is used because R grows
multiplicatively with load (Jain 18.7: use a transform when effects multiply).

Phase 2 (full grid): per c, a two-factor ANOVA mechanism x rho on log10(R mean).

Both phases: a table of every cell (mean and 95% CI), every pair of mechanisms
at the same cell compared with a paired CI, and figures.
"""
from __future__ import annotations

import argparse
import itertools
import math

from evaluation.analysis import plots
from evaluation.analysis.confidence_interval import paired_difference_ci
from evaluation.analysis.factorial_design import sign_table_analysis, two_factor_anova
from evaluation.analysis.run_summary import group_cells, write_table
from evaluation.experiments import config
from evaluation.experiments.run_simulations import load_measured_runs

METRICS = ["throughput_per_s", "R_mean_ms", "R_p95_ms", "R_p99_ms", "not_done_fraction", "cpu_wait_mean_ms",
           "thread_wait_mean_ms", "service_mean_ms", "server_cpu_per_req_ms", "N_little", "net_overhead_mean_ms"]


def rho_of(run: dict) -> float:
    return round(run["lambda"] * config.CPU_MEAN_MS / 1000 / run["c"], 3)


def analyze_phase1(runs: list[dict]) -> list[dict]:
    replicates = {}
    for run in runs:
        corner = (-1 if run["mechanism"] == "asyncio" else 1,
                  -1 if run["c"] == 1 else 1,
                  -1 if rho_of(run) < 0.5 else 1)
        replicates.setdefault(corner, []).append(math.log10(run["R_mean_ms"]))
    result = sign_table_analysis(["A", "B", "C"], replicates)
    print("Phase 1, response log10(R mean); A = mechanism (asyncio -, loom +), B = c (1 -, 4 +), C = rho (0.2 -, 0.8 +)")
    print(f"{'term':6s} {'effect':>9s} {'95% CI':>9s} {'variation':>10s}")
    table = []
    for effect in result["effects"]:
        share = "" if math.isnan(effect["variation_fraction"]) else f"{100 * effect['variation_fraction']:9.1f}%"
        mark = "" if effect["significant"] else "  (not significant)"
        print(f"{effect['term']:6s} {effect['effect']:9.4f} {effect['ci_half_width']:9.4f} {share:>10s}{mark}")
        table.append(effect)
    print(f"{'error':6s} {'':9s} {'':9s} {100 * result['sse_fraction']:9.1f}%")
    table.append({"term": "error", "variation_fraction": result["sse_fraction"]})
    return table


def analyze_phase2(runs: list[dict]) -> list[dict]:
    table = []
    for c in sorted({run["c"] for run in runs}):
        data = {}
        for run in runs:
            if run["c"] == c:
                data.setdefault((run["mechanism"], rho_of(run)), []).append(math.log10(run["R_mean_ms"]))
        sizes = {len(values) for values in data.values()}
        if len(sizes) != 1 or sizes == {1}:
            print(f"c = {c}: unequal or single replications, ANOVA skipped")
            continue
        result = two_factor_anova(data)
        print(f"\nc = {c}: ANOVA on log10(R mean), A = mechanism, B = rho")
        for row in result["rows"]:
            p = "" if math.isnan(row["p_value"]) else f"p = {row['p_value']:.2g}"
            print(f"  {row['term']:6s} {100 * row['variation_fraction']:6.1f}% of variation  df {row['df']:3d}  {p}")
            table.append({"c": c, **row})
    return table


COMPARED_METRICS = ["R_mean_ms", "R_p95_ms", "throughput_per_s", "not_done_fraction"]


def compare_mechanisms(runs: list[dict]) -> list[dict]:
    """Every pair of mechanisms at the same (c, lambda), paired by rep (Jain 13.4.1).

    The ANOVA says how much of the variation the mechanism explains; this says,
    cell by cell, whether one mechanism is better than another. Zero inside
    the CI means the difference is not significant.
    """
    values = {}
    for run in runs:
        values.setdefault((run["c"], run["lambda"]), {}).setdefault(run["mechanism"], {})[run["rep"]] = run
    table = []
    for (c, rate), by_mechanism in sorted(values.items()):
        for first, second in itertools.combinations(sorted(by_mechanism), 2):
            for metric in COMPARED_METRICS:
                diff, half, pairs = paired_difference_ci(
                    {rep: run[metric] for rep, run in by_mechanism[first].items()},
                    {rep: run[metric] for rep, run in by_mechanism[second].items()})
                table.append({"c": c, "lambda": rate, "rho": rho_of({"c": c, "lambda": rate}),
                              "first": first, "second": second, "metric": metric, "pairs": pairs,
                              "difference": diff, "ci_half_width": half,
                              "significant": not math.isnan(half) and abs(diff) > half})
    significant = sum(1 for row in table if row["significant"] and row["metric"] == "R_mean_ms")
    compared = sum(1 for row in table if row["metric"] == "R_mean_ms")
    print(f"\nmechanism pairs, R mean: {significant}/{compared} differences significant at 95%")
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--phase", type=int, choices=(1, 2), required=True)
    args = parser.parse_args()

    runs = load_measured_runs(args.phase)
    bad = [run for run in runs if run["n_connection_errors"]]
    if bad:
        print(f"WARNING: {len(bad)} runs had connection errors and should be rerun")
    print(f"load generator: largest p99 of the send delay over {len(runs)} runs "
          f"{max(run['send_late_p99_ms'] for run in runs):.2f} ms")
    tag = f"phase{args.phase}"
    write_table(config.SUMMARY_DIR / f"real_runs_{tag}.csv", runs)
    cells = group_cells(runs, METRICS)
    write_table(config.SUMMARY_DIR / f"real_cells_{tag}.csv", cells)

    if args.phase == 1:
        write_table(config.SUMMARY_DIR / "phase1_effects.csv", analyze_phase1(runs))
    else:
        write_table(config.SUMMARY_DIR / "phase2_anova.csv", analyze_phase2(runs))
    write_table(config.SUMMARY_DIR / f"mechanism_pairs_{tag}.csv", compare_mechanisms(runs))

    figures = [
        plots.plot_metric_by_rho(cells, "R_mean_ms", "mean response time (ms, log)",
                                 config.FIGURES_DIR / f"{tag}_R_mean.png", log_y=True),
        plots.plot_metric_by_rho(cells, "R_p95_ms", "p95 response time (ms, log)",
                                 config.FIGURES_DIR / f"{tag}_R_p95.png", log_y=True),
        plots.plot_metric_by_rho(cells, "throughput_per_s", "throughput (req/s)",
                                 config.FIGURES_DIR / f"{tag}_throughput.png"),
        plots.plot_metric_by_rho(cells, "not_done_fraction", "fraction not done (REJ + errors)",
                                 config.FIGURES_DIR / f"{tag}_not_done.png"),
    ]
    print("\nfigures:")
    for path in figures:
        print(f"  {path}")


if __name__ == "__main__":
    main()
