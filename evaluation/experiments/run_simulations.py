"""Calibrate the model on the measurements, then simulate every measured cell.

    uv run python -m evaluation.experiments.run_simulations --phase 2

Calibration (dev-spec.md, section 5): for each (mechanism, c) only the runs at
the LOWEST lambda are used, to set
    cpu_scale        = measured compute time / requested CPU time
    read_ms          = measured CPU per request - measured compute time
                       (the runtime's own work: accept, read, parse, reply)
    network_delay_ms = 10th percentile of the network overhead / 2   (one way)
A low percentile, not the mean, because the overhead also contains the time a
request waits to be READ by a busy CPU, which the model produces itself.
Every higher lambda is then a prediction: nothing is tuned to fit it.

Kernel threads are different. Their compute time (cpu_end - cpu_start) is wall
time while the OS or the GIL shares the CPU between threads, so it contains
waiting and grows with the load (threads, c = 1: 1.25x the requested CPU at
lambda 10, 4.6x at lambda 45), while the CPU time the OS charges to the
process stays about 20 to 22 ms per request. Their lowest lambda can also already be
a high load: with the GIL at c = 4, lambda 40 is rho 0.8 on the one GIL. For
these two mechanisms
    read_ms          = the asyncio server's read_ms at the same c (the same
                       Python code accepts, reads and parses)
    cpu_scale        = (process CPU per request - read_ms) / requested CPU
The process CPU time comes from GetProcessTimes (real_system/windows_helpers.py).

The backlog (connections waiting to be read before the OS refuses more) is a
property of the OS, not of a mechanism. It is estimated once per phase from
the runs where connections were refused, with Little's law: connections read
per second x mean wait before the read. The servers ask for 1024; Windows
gives far less.

Each simulated run uses the same seed, hence the same arrivals and CPU
demands, as the measured run it is compared with (common random numbers).

A second, DIAGNOSTIC set of runs takes cpu_scale from each measured run itself
(its own compute time / requested CPU). It is not a prediction. It answers a
different question: if the model is given the service times the machine really
delivered in that run, is the queueing structure right? The CPU speed is not
the same in every run. With turbo on (measured 2026-11-27) the compute time per
requested ms rose with the load, 0.93 at the lowest lambda to 1.02 at the
highest on average. With the CPU locked at 99% (evaluation/measurement/,
measured 2026-12-03) that drift is gone, but in phase 2 the runs made between
00:15 and 00:42 used 5 to 12% more CPU per requested ms than the other runs of
the same mechanism (up to 1.28x the requested CPU), whatever their load: see
docs/phase2/README.md, section 6.
Output: evaluation/results/raw/sim/phase<N>/*.csv, evaluation/results/summary/calibration_phase<N>.csv
and evaluation/results/summary/sim_runs_phase<N>.csv.
"""
from __future__ import annotations

import argparse
import statistics

from evaluation.analysis.run_summary import summarize_csv, write_table
from evaluation.experiments import config
from simulation.build_model import settings_for
from simulation.run_jobs import SimulationJob, run_jobs


def load_measured_runs(phase: int) -> list[dict]:
    folder = config.REAL_RAW_DIR / f"phase{phase}"
    runs = [summarize_csv(path, config.WARMUP_S, config.DURATION_S) for path in sorted(folder.glob("*.csv"))]
    if not runs:
        raise SystemExit(f"no measurements in {folder}; run evaluation.experiments.run_measurements --phase {phase} first")
    return runs


def estimate_backlog(measured_runs: list[dict]) -> tuple[int, int]:
    """(backlog, number of runs it is based on); config.BACKLOG when nothing was refused."""
    estimates = [run["read_per_s"] * run["read_wait_mean_ms"] / 1000
                 for run in measured_runs if run["n_refused"] > 0 and run["n_ok"]]
    if not estimates:
        return config.BACKLOG, 0
    return round(statistics.median(estimates)), len(estimates)


def thread_cpu_scale(run: dict, read_ms: float) -> float:
    return (run["server_cpu_per_req_ms"] - read_ms) / run["cpu_req_mean_ms"]


def calibrate(measured_runs: list[dict]) -> list[dict]:
    backlog, backlog_runs = estimate_backlog(measured_runs)
    calibration = []
    pairs = sorted({(run["mechanism"], run["c"]) for run in measured_runs})
    for mechanism, c in pairs:
        runs = [run for run in measured_runs if run["mechanism"] == mechanism and run["c"] == c]
        lowest_rate = min(run["lambda"] for run in runs)
        low = [run for run in runs if run["lambda"] == lowest_rate]
        cpu_scale = statistics.fmean(run["service_mean_ms"] / run["cpu_req_mean_ms"] for run in low)
        read_raw_ms = statistics.fmean(run["server_cpu_per_req_ms"] - run["service_mean_ms"] for run in low)
        calibration.append({
            "mechanism": mechanism, "c": c, "calibrated_at_lambda": lowest_rate, "reps_used": len(low),
            "method": "compute time",
            "cpu_scale": cpu_scale,
            # Negative would mean less CPU than the measured compute time (noise in
            # the CPU sampling): clamp at 0 but keep the raw value for the report.
            "read_raw_ms": read_raw_ms,
            "read_ms": max(0.0, read_raw_ms),
            "network_delay_ms": statistics.fmean(run["net_overhead_p10_ms"] for run in low) / 2,
            "backlog": backlog, "backlog_runs": backlog_runs,
        })
    by_key = {(cal["mechanism"], cal["c"]): cal for cal in calibration}
    for cal in calibration:
        if not config.CPU_SHARING[cal["mechanism"]]:
            continue
        asyncio_cal = by_key.get(("asyncio", cal["c"]))
        cal["read_ms"] = asyncio_cal["read_ms"] if asyncio_cal else 0.0
        low = [run for run in measured_runs if run["mechanism"] == cal["mechanism"] and run["c"] == cal["c"]
               and run["lambda"] == cal["calibrated_at_lambda"]]
        cal["cpu_scale"] = statistics.fmean(thread_cpu_scale(run, cal["read_ms"]) for run in low)
        cal["method"] = "process CPU time"
    return calibration


def own_cpu_scale(run: dict, cal: dict) -> float:
    """The CPU speed one measured run itself saw (diagnostic runs)."""
    if config.CPU_SHARING[cal["mechanism"]]:
        return thread_cpu_scale(run, cal["read_ms"])
    return run["service_mean_ms"] / run["cpu_req_mean_ms"]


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
                                network_delay_ms=cal["network_delay_ms"], backlog=cal["backlog"])
        cell_runs = [run for run in measured if run["mechanism"] == cal["mechanism"] and run["c"] == cal["c"]]
        for run in cell_runs:
            name = f"{cal['mechanism']}_c{cal['c']}_lam{run['lambda']:g}_rep{run['rep']}.csv"
            jobs.append(SimulationJob(settings=settings, rate_per_s=run["lambda"], duration_s=config.DURATION_S,
                                      rep=run["rep"], labels={"mechanism": cal["mechanism"], "c": cal["c"]},
                                      rows_path=config.SIM_RAW_DIR / f"phase{args.phase}" / name))
    diagnostic_jobs = []
    for cal in calibration:
        for run in measured:
            if run["mechanism"] != cal["mechanism"] or run["c"] != cal["c"] or not run["n_ok"]:
                continue
            settings = settings_for(cal["mechanism"], cal["c"], cpu_scale=own_cpu_scale(run, cal),
                                    read_ms=cal["read_ms"], network_delay_ms=cal["network_delay_ms"],
                                    backlog=cal["backlog"])
            diagnostic_jobs.append(SimulationJob(settings=settings, rate_per_s=run["lambda"],
                                                 duration_s=config.DURATION_S, rep=run["rep"],
                                                 labels={"mechanism": cal["mechanism"], "c": cal["c"]}))
    print(f"simulating {len(jobs)} prediction runs and {len(diagnostic_jobs)} diagnostic runs ...")
    results = run_jobs(jobs + diagnostic_jobs)
    diagnostic_results = results[len(jobs):]
    results = results[:len(jobs)]
    write_table(config.SUMMARY_DIR / f"sim_runs_phase{args.phase}.csv", results)
    write_table(config.SUMMARY_DIR / f"sim_runs_phase{args.phase}_diagnostic.csv", diagnostic_results)
    print(f"  backlog {calibration[0]['backlog']} connections "
          f"(median over {calibration[0]['backlog_runs']} runs with refusals)")
    for cal in calibration:
        print(f"  {cal['mechanism']:12s} c={cal['c']}: cpu_scale {cal['cpu_scale']:.3f} ({cal['method']}), "
              f"read {cal['read_ms']:.2f} ms, network {cal['network_delay_ms']:.2f} ms one way")
    print(f"done; {sum(1 for r in results if not r['conserved'])} runs failed the conservation check")


if __name__ == "__main__":
    main()
