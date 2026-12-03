"""Step 6b - validation: is the simulation the right model of the real systems?

    uv run python -m evaluation.experiments.validate_model --phase 2

Compares, for every design cell, the measured mean response time (95% CI over
the replications) with the simulated one. The read step on the CPU has no
closed form, so queueing formulas are used in verification only
(evaluation.experiments.verify_simulator), not here. Acceptance: the
simulated R mean is within +-10% of the measured one. Cells where more than
1% of the requests were not served are flagged as overloaded: there R is set
by K and the backlog, not by queueing for the CPU, so those cells are judged
on throughput and on the fraction not served instead.

Needs evaluation/results/summary/sim_runs_phase<N>.csv (evaluation.experiments.run_simulations).
Output: evaluation/results/summary/validation_phase<N>.csv and a figure per c.
"""
from __future__ import annotations

import argparse

from evaluation.analysis import plots
from evaluation.analysis.run_summary import group_cells, read_table, write_table
from evaluation.experiments import config
from evaluation.experiments.run_simulations import load_measured_runs

ACCEPTED_REL_ERROR = 0.10
METRICS = ["R_mean_ms", "R_p95_ms", "throughput_per_s", "not_done_fraction", "cpu_wait_mean_ms",
           "thread_wait_mean_ms", "service_mean_ms", "cpu_req_mean_ms", "read_wait_mean_ms"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--phase", type=int, choices=(1, 2), required=True)
    args = parser.parse_args()

    real_cells = group_cells(load_measured_runs(args.phase), METRICS)
    sim_cells = group_cells(read_table(config.SUMMARY_DIR / f"sim_runs_phase{args.phase}.csv"), METRICS)
    calibration = {(row["mechanism"], int(row["c"])): row
                   for row in read_table(config.SUMMARY_DIR / f"calibration_phase{args.phase}.csv")}
    sim_by_key = {(cell["mechanism"], int(cell["c"]), cell["lambda"]): cell for cell in sim_cells}
    diagnostic_path = config.SUMMARY_DIR / f"sim_runs_phase{args.phase}_diagnostic.csv"
    diagnostic_by_key = {}
    if diagnostic_path.exists():
        for cell in group_cells(read_table(diagnostic_path), METRICS):
            diagnostic_by_key[(cell["mechanism"], int(cell["c"]), cell["lambda"])] = cell

    table = []
    for real in real_cells:
        key = (real["mechanism"], int(real["c"]), real["lambda"])
        sim = sim_by_key.get(key)
        if sim is None:
            continue
        cal = calibration[(key[0], key[1])]
        rel_error = (sim["R_mean_ms"] - real["R_mean_ms"]) / real["R_mean_ms"]
        overloaded = real["not_done_fraction"] > 0.01
        diagnostic = diagnostic_by_key.get(key)
        diag_r = diagnostic["R_mean_ms"] if diagnostic else float("nan")
        diag_error = (diag_r - real["R_mean_ms"]) / real["R_mean_ms"]
        table.append({
            "mechanism": key[0], "c": key[1], "lambda": key[2],
            "rho_nominal": round(key[2] * config.CPU_MEAN_MS / 1000 / key[1], 3),
            "real_R_mean_ms": real["R_mean_ms"], "real_R_ci_ms": real["R_mean_ms_ci"],
            "sim_R_mean_ms": sim["R_mean_ms"], "sim_R_ci_ms": sim["R_mean_ms_ci"],
            "rel_error": rel_error,
            # With r = 3 the measured mean itself is uncertain; is the model inside that CI?
            "sim_inside_real_ci": abs(sim["R_mean_ms"] - real["R_mean_ms"]) <= real["R_mean_ms_ci"],
            "diag_sim_R_mean_ms": diag_r, "diag_rel_error": diag_error,
            "diag_accepted": abs(diag_error) <= ACCEPTED_REL_ERROR,
            "real_not_done": real["not_done_fraction"], "sim_not_done": sim["not_done_fraction"],
            "real_throughput": real["throughput_per_s"], "sim_throughput": sim["throughput_per_s"],
            "throughput_rel_error": (sim["throughput_per_s"] - real["throughput_per_s"]) / real["throughput_per_s"],
            "real_read_wait_ms": real["read_wait_mean_ms"], "sim_read_wait_ms": sim["read_wait_mean_ms"],
            "real_cpu_wait_ms": real["cpu_wait_mean_ms"], "sim_cpu_wait_ms": sim["cpu_wait_mean_ms"],
            "real_thread_wait_ms": real["thread_wait_mean_ms"], "sim_thread_wait_ms": sim["thread_wait_mean_ms"],
            "calibration_point": key[2] == cal["calibrated_at_lambda"],
            "overloaded": overloaded,
            "accepted": abs(rel_error) <= ACCEPTED_REL_ERROR,
        })
    out_path = config.SUMMARY_DIR / f"validation_phase{args.phase}.csv"
    write_table(out_path, table)

    print(f"{'cell':28s} {'real R (ms)':>16s} {'sim R':>9s} {'err':>7s} {'diag R':>8s} {'err':>7s}")
    for row in table:
        cell = f"{row['mechanism']} c={row['c']} lam={row['lambda']:g}"
        flags = ("  calib" if row["calibration_point"] else "") + ("  overloaded" if row["overloaded"] else "")
        verdict = "ok " if row["accepted"] else "BAD"
        if row["overloaded"]:
            flags += (f"  X {row['real_throughput']:.0f}/{row['sim_throughput']:.0f}/s"
                      f" not done {100 * row['real_not_done']:.0f}/{100 * row['sim_not_done']:.0f}%")
        print(f"{cell:28s} {row['real_R_mean_ms']:9.1f} +-{row['real_R_ci_ms']:5.1f} {row['sim_R_mean_ms']:9.1f} "
              f"{100 * row['rel_error']:+6.1f}% {row['diag_sim_R_mean_ms']:8.1f} {100 * row['diag_rel_error']:+6.1f}%  "
              f"{verdict}{flags}")
    predicted = [row for row in table if not row["calibration_point"] and not row["overloaded"]]
    accepted = sum(1 for row in predicted if row["accepted"])
    inside = sum(1 for row in predicted if row["sim_inside_real_ci"])
    diag_ok = sum(1 for row in predicted if row["diag_accepted"])
    print(f"\npredicted, not overloaded cells: within +-10% {accepted}/{len(predicted)}, "
          f"inside the measured 95% CI {inside}/{len(predicted)}, "
          f"diagnostic within +-10% {diag_ok}/{len(predicted)}; table in {out_path}")
    overloaded = [row for row in table if row["overloaded"]]
    if overloaded:
        throughput_ok = sum(1 for row in overloaded if abs(row["throughput_rel_error"]) <= ACCEPTED_REL_ERROR)
        print(f"overloaded cells: throughput within +-10% {throughput_ok}/{len(overloaded)}")
    for path in plots.plot_validation(table, config.FIGURES_DIR, f"phase{args.phase}"):
        print(f"figure: {path}")


if __name__ == "__main__":
    main()
