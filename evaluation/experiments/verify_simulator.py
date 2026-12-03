"""Step 6a - verification: is the simulation model implemented correctly?

Runs the model with no runtime overhead and no network delay, on cases where
an analytical answer exists, and checks the answer against the simulation.
The exact cases switch off the read step on the CPU (read_on_cpu = False),
because the closed forms assume one CPU visit per request:

- exact cases (formula must fall inside the 95% CI of the replications):
    asyncio-like  c = 1      ->  d_io + M/M/1
    Loom-like     c = 2, 4   ->  d_io + M/M/c
    constant CPU  c = 1      ->  d_io + M/D/1   (degeneracy: cpu_scale = 0)
    admission     d_io = 0, K = 5  ->  M/M/1/K, also checks P(block)
    processor sharing (kernel threads), c = 1  ->  d_io + s / (1 - rho), for
                  exponential AND constant demands (PS is insensitive to the
                  demand distribution, a second degeneracy check)
    processor sharing, c = 2, exponential  ->  d_io + M/M/2 (same birth-death
                  chain as two FIFO servers)
- approximate case (must be within 5%):
    thread pool with c >= T  ->  Allen-Cunneen M/G/T
- the read step on the CPU has no closed form (the two CPU visits of a
  request are correlated), so it is checked request by request against an
  independent implementation that does not use bkitevsim
  (simulation/reference_queue.py), with both queue orders, with processor
  sharing and a thread pool, with the GIL wait before a read, and in overload
  where K (REJ) and the backlog (REFUSED) both act
- consistency: a pool with T = 10 000 threads must give exactly the same
  rows as no pool at all, and every run must conserve requests.

    uv run python -m evaluation.experiments.verify_simulator [--duration-s 300] [--reps 5]
"""
from __future__ import annotations

import argparse
import csv
import math

from evaluation.analysis import queueing_formulas as qf
from evaluation.analysis.confidence_interval import mean_ci
from evaluation.experiments import config
from evaluation.experiments.workload import make_workload
from simulation.build_model import ModelSettings, run_simulation
from simulation.reference_queue import simulate_reference
from simulation.run_jobs import SimulationJob, run_jobs

WARMUP_MS = 20_000.0
S_MS = config.CPU_MEAN_MS
D_IO_MS = config.IO_WAIT_MS


def build_cases() -> list[dict]:
    cases = []
    for rho in (0.2, 0.5, 0.8):
        lam = rho / S_MS
        cases.append({"name": f"M/M/1 behind d_io, rho={rho}", "kind": "exact",
                      "settings": ModelSettings(num_cpu_servers=1, read_on_cpu=False, warmup_ms=WARMUP_MS),
                      "formula": D_IO_MS + qf.mm1(lam, S_MS)["W"], "lam": lam})
    for c, rho in ((2, 0.8), (4, 0.8), (4, 0.9)):
        lam = rho * c / S_MS
        cases.append({"name": f"M/M/{c} behind d_io, rho={rho}", "kind": "exact",
                      "settings": ModelSettings(num_cpu_servers=c, read_on_cpu=False, warmup_ms=WARMUP_MS),
                      "formula": D_IO_MS + qf.mmc(lam, S_MS, c)["W"], "lam": lam})
    lam = 0.8 / S_MS
    cases.append({"name": "M/D/1 behind d_io, rho=0.8", "kind": "exact",
                  "settings": ModelSettings(num_cpu_servers=1, read_on_cpu=False, cpu_fixed_ms=S_MS,
                                            warmup_ms=WARMUP_MS),
                  "formula": D_IO_MS + qf.md1(lam, S_MS)["W"], "lam": lam})
    lam = 0.9 / S_MS
    mm1k = qf.mmck(lam, S_MS, 1, 5)
    cases.append({"name": "M/M/1/K, K=5, rho=0.9 (d_io=0)", "kind": "exact",
                  "settings": ModelSettings(num_cpu_servers=1, io_wait_ms=0.0, max_in_system=5,
                                            read_on_cpu=False, warmup_ms=WARMUP_MS),
                  "formula": mm1k["W"], "formula_block": mm1k["P_block"], "lam": lam})
    lam = 0.8 / S_MS
    for label, fixed in (("M/M/1-PS", None), ("M/D/1-PS", S_MS)):
        cases.append({"name": f"{label} behind d_io, rho=0.8", "kind": "exact",
                      "settings": ModelSettings(num_cpu_servers=1, read_on_cpu=False, sharing=True,
                                                cpu_fixed_ms=fixed, warmup_ms=WARMUP_MS),
                      "formula": D_IO_MS + S_MS / (1 - 0.8), "lam": lam})
    lam = 0.8 * 2 / S_MS
    cases.append({"name": "M/M/2-PS behind d_io, rho=0.8", "kind": "exact",
                  "settings": ModelSettings(num_cpu_servers=2, read_on_cpu=False, sharing=True, warmup_ms=WARMUP_MS),
                  "formula": D_IO_MS + qf.mmc(lam, S_MS, 2)["W"], "lam": lam})
    threads = config.NUM_THREADS
    lam = 0.8 * threads / (D_IO_MS + S_MS)
    cases.append({"name": f"M/G/{threads} pool, c={threads}, pool load 0.8", "kind": "approx",
                  "settings": ModelSettings(num_cpu_servers=threads, num_threads=threads, read_on_cpu=False,
                                            warmup_ms=WARMUP_MS),
                  "formula": qf.mechanism_reference(lam, D_IO_MS, S_MS, threads, threads)["W"],
                  "lam": lam})
    return cases


def check_pool_degeneracy(duration_s: float) -> bool:
    workload = make_workload(120, duration_s, S_MS, seed=1)
    without_pool = run_simulation(ModelSettings(num_cpu_servers=4, read_ms=0.5), workload).rows
    huge_pool = run_simulation(ModelSettings(num_cpu_servers=4, read_ms=0.5, num_threads=10_000), workload).rows
    return without_pool == huge_pool


def check_against_reference(settings: ModelSettings, rho: float, duration_s: float) -> tuple[bool, float]:
    """Same workload through the LP model and the independent implementation.

    Every request must get the same status (OK, REJ, REFUSED) and, when OK,
    the same response time. Returns (passed, largest difference in ms). The
    rows are rounded to 0.001 ms, hence the small tolerance.
    """
    rate_per_s = rho * settings.num_cpu_servers / S_MS * 1000
    workload = make_workload(rate_per_s, duration_s, S_MS, seed=7)
    rows = run_simulation(settings, workload).rows
    reference = simulate_reference(workload, settings.num_cpu_servers, settings.io_wait_ms, settings.read_ms,
                                   settings.max_in_system, settings.compute_first, settings.sharing,
                                   settings.num_threads, settings.backlog, settings.read_gil_wait_ms)
    largest_gap = 0.0
    for row in rows:
        expected = reference.get(row["req_id"])
        if isinstance(expected, str) or row["status"] != "OK":
            if row["status"] != expected:
                return False, float("inf")
            continue
        largest_gap = max(largest_gap, abs(row["t_recv_client"] - row["t_send"] - expected))
    # Processor sharing updates the work left of every job at every event, so over a
    # 120 s overloaded run float rounding adds up to about 0.01 ms (1e-7 relative).
    tolerance_ms = 0.05 if settings.sharing else 0.01
    return largest_gap < tolerance_ms and len(rows) == len(reference), largest_gap


def reference_cases() -> list[tuple[str, ModelSettings, float]]:
    K = config.MAX_IN_SYSTEM
    cases = []
    for compute_first in (False, True):
        order = "compute first" if compute_first else "FIFO"
        for c, rho in ((1, 0.5), (1, 0.9), (4, 0.9)):
            cases.append((f"read step, {order}, c={c}, rho={rho}",
                          ModelSettings(num_cpu_servers=c, read_ms=0.5, max_in_system=K, compute_first=compute_first),
                          rho))
    for c, rho in ((1, 0.9), (4, 0.9)):
        cases.append((f"sharing + pool T=16, c={c}, rho={rho}",
                      ModelSettings(num_cpu_servers=c, num_threads=config.NUM_THREADS, read_ms=0.3, sharing=True,
                                    max_in_system=K), rho))
    cases.append(("sharing + pool + GIL wait 10 ms, rho=0.9",
                  ModelSettings(num_cpu_servers=1, num_threads=config.NUM_THREADS, read_ms=0.3, sharing=True,
                                read_gil_wait_ms=10.0, max_in_system=K, backlog=config.BACKLOG), 0.9))
    for sharing in (False, True):
        cases.append((f"overload rho=2, K and backlog, {'sharing + pool' if sharing else 'compute first'}",
                      ModelSettings(num_cpu_servers=1, num_threads=config.NUM_THREADS if sharing else None,
                                    # 0.37, not 0.5: back-to-back reads of 0.5 ms end exactly when an
                                    # I/O wait of 100 ms does, and the two programs may order such
                                    # simultaneous events differently (both are correct).
                                    read_ms=0.37, sharing=sharing, compute_first=not sharing,
                                    read_gil_wait_ms=10.0 if sharing else 0.0,
                                    max_in_system=K, backlog=config.BACKLOG), 2.0))
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--duration-s", type=float, default=300.0)
    parser.add_argument("--reps", type=int, default=5)
    args = parser.parse_args()

    cases = build_cases()
    jobs = []
    for index, case in enumerate(cases):
        for rep in range(1, args.reps + 1):
            jobs.append(SimulationJob(settings=case["settings"], rate_per_s=case["lam"] * 1000,
                                      duration_s=args.duration_s, rep=rep, labels={"case": index}))
    results = run_jobs(jobs)

    table = []
    all_passed = True
    for index, case in enumerate(cases):
        runs = [r for r in results if r["case"] == index]
        mean, half = mean_ci([r["R_mean_ms"] for r in runs])
        if case["kind"] == "exact":
            passed = abs(mean - case["formula"]) <= half
        else:
            passed = abs(mean - case["formula"]) <= 0.05 * case["formula"]
        line = {"case": case["name"], "kind": case["kind"], "formula_W_ms": round(case["formula"], 3),
                "sim_W_ms": round(mean, 3), "ci_half_ms": round(half, 3),
                "rel_error": round((mean - case["formula"]) / case["formula"], 4),
                "conserved": all(r["conserved"] for r in runs)}
        if "formula_block" in case:
            block_mean, block_half = mean_ci([r["not_done_fraction"] for r in runs])
            line["formula_P_block"] = round(case["formula_block"], 4)
            line["sim_P_block"] = f"{block_mean:.4f} +- {block_half:.4f}"
            passed = passed and abs(block_mean - case["formula_block"]) <= block_half
        # Little's law: the time-weighted N must equal X * R (pe4).
        little_gap = max(abs(r["N_time_weighted"] - r["N_little"]) / r["N_little"] for r in runs)
        line["little_max_rel_gap"] = round(little_gap, 4)
        passed = passed and line["conserved"] and little_gap < 0.02
        line["passed"] = passed
        all_passed = all_passed and passed
        table.append(line)

    for name, settings, rho in reference_cases():
        passed, gap = check_against_reference(settings, rho, min(args.duration_s, 120.0))
        table.append({"case": f"{name}: = independent code", "kind": "consistency",
                      "max_gap_ms": round(gap, 4), "passed": passed})
        all_passed = all_passed and passed

    degenerate_ok = check_pool_degeneracy(min(args.duration_s, 120.0))
    table.append({"case": "pool with T = 10000 gives the same rows as no pool", "kind": "consistency",
                  "passed": degenerate_ok})
    all_passed = all_passed and degenerate_ok

    config.SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    out_path = config.SUMMARY_DIR / "verification.csv"
    columns = []
    for line in table:
        for name in line:
            if name not in columns:
                columns.append(name)
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(table)

    for line in table:
        status = "PASS" if line["passed"] else "FAIL"
        detail = ""
        if "formula_W_ms" in line:
            detail = (f"formula {line['formula_W_ms']:8.2f} | sim {line['sim_W_ms']:8.2f} +- "
                      f"{line['ci_half_ms']:.2f} ms | err {100 * line['rel_error']:+.2f}%")
        elif "max_gap_ms" in line:
            detail = f"largest per-request gap {line['max_gap_ms']} ms"
        print(f"[{status}] {line['case']:62s} {detail}")
    print(f"\n{'all checks passed' if all_passed else 'SOME CHECKS FAILED'}; table in {out_path}")
    if not all_passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
