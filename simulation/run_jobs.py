"""Run many independent simulation runs in parallel, one per CPU core.

Each replication is a separate process with its own seed, so the runs are
independent (pe7) and a long batch finishes several times faster.
"""
from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from evaluation.analysis.run_summary import summarize_run
from evaluation.experiments import config
from evaluation.experiments.workload import make_workload
from simulation.build_model import ModelSettings, run_simulation, write_rows


@dataclass
class SimulationJob:
    settings: ModelSettings
    rate_per_s: float
    duration_s: float
    rep: int
    cpu_mean_ms: float = config.CPU_MEAN_MS
    labels: dict = field(default_factory=dict)   # copied into the result, e.g. mechanism and c
    rows_path: Path | None = None                 # also save the per-request rows here


def run_job(job: SimulationJob) -> dict:
    workload = make_workload(job.rate_per_s, job.duration_s, job.cpu_mean_ms, job.rep)
    result = run_simulation(job.settings, workload)
    if job.rows_path is not None:
        write_rows(job.rows_path, job.labels.get("mechanism", ""), job.labels.get("c", ""), job.rate_per_s,
                   job.rep, result.rows)
    summary = summarize_run(result.rows, job.settings.warmup_ms / 1000, job.duration_s)
    socket = result.lp_stats["socket"]
    return {
        **job.labels,
        "lambda": job.rate_per_s,
        "rep": job.rep,
        **summary,
        "N_time_weighted": result.mean_in_system,
        # Anti-bugging check (pe7): every request that came in has left, as OK or REJ.
        "conserved": socket["received"] == len(workload) == socket["replied"] == len(result.rows),
    }


def run_jobs(jobs: list[SimulationJob], max_workers: int | None = None) -> list[dict]:
    if max_workers is None:
        max_workers = max(1, (os.cpu_count() or 2) - 1)
    if max_workers == 1 or len(jobs) == 1:
        return [run_job(job) for job in jobs]
    with ProcessPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(run_job, jobs))
