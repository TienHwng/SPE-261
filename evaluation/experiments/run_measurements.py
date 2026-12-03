"""Step 8 - run the measurement campaign on the real systems.

    uv run python -m evaluation.experiments.run_measurements --phase 1            # 2^3 x 3 screening, ~15 min
    uv run python -m evaluation.experiments.run_measurements --phase 2            # full grid, ~1.5 h
    uv run python -m evaluation.experiments.run_measurements --phase 2 --dry-run  # only print the plan

Runs that already have a CSV and a .json are skipped, so an interrupted
campaign can be restarted. Do not run anything CPU heavy on the machine
while this is measuring.
"""
from __future__ import annotations

import argparse
import random
import time

from evaluation.experiments import config
from real_system.measure_one_run import LOAD_GENERATOR_CORES, RunSettings, measure_one_run
from real_system.windows_helpers import count_physical_cores

PHASE1_MECHANISMS = ("asyncio", "loom")
PHASE1_CORES = (1, 4)
PHASE1_RHOS = (0.2, 0.8)
ORDER_SEED = 2026


def usable_core_levels() -> list[int]:
    """The levels of c this machine can run: c cores for the server plus the load generator's."""
    physical_cores = count_physical_cores()
    levels = []
    for c in config.CORE_LEVELS:
        if c + LOAD_GENERATOR_CORES > physical_cores:
            print(f"skipping c = {c}: needs {c + LOAD_GENERATOR_CORES} physical cores, "
                  f"this machine has {physical_cores}")
            continue
        levels.append(c)
    return levels


def build_run_list(phase: int) -> list[RunSettings]:
    if phase == 1:
        mechanisms, core_levels, rhos = PHASE1_MECHANISMS, PHASE1_CORES, PHASE1_RHOS
    else:
        mechanisms, core_levels, rhos = config.MECHANISMS, usable_core_levels(), config.RHO_LEVELS
    runs = []
    for mechanism in mechanisms:
        for c in core_levels:
            for rho in rhos:
                for rep in config.REPS:
                    runs.append(RunSettings(mechanism=mechanism, num_cores=c, rate_per_s=config.rate_for(c, rho),
                                            rep=rep, phase=f"phase{phase}"))
    # Random order, so a slow drift of the machine (heat, background jobs)
    # does not line up with one factor.
    random.Random(ORDER_SEED).shuffle(runs)
    return runs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--phase", type=int, choices=(1, 2), required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    runs = build_run_list(args.phase)
    todo = [run for run in runs if not (run.csv_path().exists() and run.csv_path().with_suffix(".json").exists())]
    minutes = len(todo) * (config.DURATION_S + config.PAUSE_S + 4) / 60
    print(f"phase {args.phase}: {len(runs)} runs, {len(runs) - len(todo)} already done, "
          f"{len(todo)} to go (about {minutes:.0f} min)")
    if args.dry_run:
        for run in todo:
            print(f"  {run.file_stem()}")
        return

    for index, run in enumerate(todo, start=1):
        started = time.monotonic()
        info = measure_one_run(run)
        print(f"[{index}/{len(todo)}] {run.file_stem():32s} sent {info['num_sent']:5d}  "
              f"errors {info['num_connection_errors']}  {time.monotonic() - started:.0f} s", flush=True)
        if info["num_connection_errors"]:
            print("    WARNING: connection errors, this run is not valid; delete its CSV and rerun it")
        time.sleep(config.PAUSE_S)


if __name__ == "__main__":
    main()
