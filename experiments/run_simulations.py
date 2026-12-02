"""Calibrate the model on the measurements, then simulate every measured cell.

    uv run python -m experiments.run_simulations --phase 2

Calibration (dev-spec.md, section 5): for each (mechanism, c) only the runs at
the LOWEST lambda are used, to set
    cpu_scale        = measured compute time / requested CPU time
    read_ms          = measured CPU per request - measured compute time
                       (the runtime's own work: accept, read, parse, reply)
    network_delay_ms = 10th percentile of the network overhead / 2   (one way)
A low percentile, not the mean, because the overhead also contains the time a
request waits to be READ by a busy CPU, which the model produces itself.
Every higher lambda is then a prediction: nothing is tuned to fit it.

Each simulated run uses the same seed, hence the same arrivals and CPU
demands, as the measured run it is compared with (common random numbers).

A second, DIAGNOSTIC set of runs takes cpu_scale from each measured run itself
(its own compute time / requested CPU). It is not a prediction. It answers a
different question: if the model is given the service times the machine really
delivered at that load, is the queueing structure right? Phase 1 showed why
this matters: the laptop CPU slows down under sustained load (turbo / power
limit), so the compute time per requested ms is 0.92 at low load but up to
1.11 at high load.
Output: results/raw/sim/phase<N>/*.csv, results/summary/calibration_phase<N>.csv
and results/summary/sim_runs_phase<N>.csv.
"""
from __future__ import annotations

import argparse
import math
import statistics

from analysis.run_summary import summarize_csv, write_table
from experiments import config
from simulation.build_model import settings_for
from simulation.run_jobs import SimulationJob, run_jobs


def load_measured_runs(phase: int) -> list[dict]:
    folder = config.REAL_RAW_DIR / f"phase{phase}"
    runs = [summarize_csv(path, config.WARMUP_S, config.DURATION_S) for path in sorted(folder.glob("*.csv"))]
    if not runs:
        raise SystemExit(f"no measurements in {folder}; run experiments.run_measurements --phase {phase} first")
    return runs


def calibrate(measured_runs: list[dict]) -> list[dict]:
    calibration = []
    pairs = sorted({(run["mechanism"], run["c"]) for run in measured_runs})
    for mechanism, c in pairs:
        runs = [run for run in measured_runs if run["mechanism"] == mechanism and run["c"] == c]
        lowest_rate = min(run["lambda"] for run in runs)
        low = [run for run in runs if run["lambda"] == lowest_rate]
        if config.uses_thread_pool(mechanism):
            cpu_scale = statistics.fmean(run["server_cpu_per_req_ms"] / run["cpu_req_mean_ms"] for run in low)
            read_raw_ms = 0.0
        else:
            cpu_scale = statistics.fmean(run["service_mean_ms"] / run["cpu_req_mean_ms"] for run in low)
            read_raw_ms = statistics.fmean(run["server_cpu_per_req_ms"] - run["service_mean_ms"] for run in low)
        calibration.append({
            "mechanism": mechanism, "c": c, "calibrated_at_lambda": lowest_rate, "reps_used": len(low),
            "cpu_scale": cpu_scale,
            # Negative would mean less CPU than the measured compute time (noise in
            # the CPU sampling): clamp at 0 but keep the raw value for the report.
            "read_raw_ms": read_raw_ms,
            "read_ms": max(0.0, read_raw_ms),
            "network_delay_ms": statistics.fmean(run["net_overhead_p10_ms"] for run in low) / 2,
        })
    return calibration


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--phase", type=int, choices=(1, 2), required=True)
    args = parser.parse_args()

    measured = load_measured_runs(args.phase)
    calibration = calibrate(measured)
    write_table(config.SUMMARY_DIR / f"calibration_phase{args.phase}.csv", calibration)

    jobs = []
    for cal in calibration:
        settings = settings_for(cal["mechanism"], cal["c"], cpu_scale=cal["cpu_scale"], read_ms=cal["read_ms"],
                                network_delay_ms=cal["network_delay_ms"])
        cell_runs = [run for run in measured if run["mechanism"] == cal["mechanism"] and run["c"] == cal["c"]]
        for run in cell_runs:
            name = f"{cal['mechanism']}_c{cal['c']}_lam{run['lambda']:g}_rep{run['rep']}.csv"
            jobs.append(SimulationJob(settings=settings, rate_per_s=run["lambda"], duration_s=config.DURATION_S,
                                      rep=run["rep"], labels={"mechanism": cal["mechanism"], "c": cal["c"]},
                                      rows_path=config.SIM_RAW_DIR / f"phase{args.phase}" / name))
    diagnostic_jobs = []
    for cal in calibration:
        use_os_cpu = config.uses_thread_pool(cal["mechanism"])
        for run in measured:
            if run["mechanism"] != cal["mechanism"] or run["c"] != cal["c"] or not run["n_ok"]:
                continue
            measured_cpu_ms = run["server_cpu_per_req_ms"] if use_os_cpu else run["service_mean_ms"]
            diag_scale = (measured_cpu_ms / run["cpu_req_mean_ms"]
                          if not math.isnan(measured_cpu_ms) else cal["cpu_scale"])
            settings = settings_for(cal["mechanism"], cal["c"], cpu_scale=diag_scale,
                                    read_ms=cal["read_ms"], network_delay_ms=cal["network_delay_ms"])
            diagnostic_jobs.append(SimulationJob(settings=settings, rate_per_s=run["lambda"],
                                                 duration_s=config.DURATION_S, rep=run["rep"],
                                                 labels={"mechanism": cal["mechanism"], "c": cal["c"]}))
    print(f"simulating {len(jobs)} prediction runs and {len(diagnostic_jobs)} diagnostic runs ...")
    results = run_jobs(jobs + diagnostic_jobs)
    diagnostic_results = results[len(jobs):]
    results = results[:len(jobs)]
    write_table(config.SUMMARY_DIR / f"sim_runs_phase{args.phase}.csv", results)
    write_table(config.SUMMARY_DIR / f"sim_runs_phase{args.phase}_diagnostic.csv", diagnostic_results)
    for cal in calibration:
        print(f"  {cal['mechanism']:12s} c={cal['c']}: cpu_scale {cal['cpu_scale']:.3f}, "
              f"read {cal['read_raw_ms']:+.2f} ms, network {cal['network_delay_ms']:.2f} ms one way")
    print(f"done; {sum(1 for r in results if not r['conserved'])} runs failed the conservation check")


if __name__ == "__main__":
    main()
