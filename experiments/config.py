"""Every fixed parameter and every factor level of the evaluation, in one place.

See docs/phase2/dev-spec.md for why each value was chosen.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
RAW_DIR = RESULTS_DIR / "raw"
REAL_RAW_DIR = RAW_DIR / "real"   # measured on the real systems
SIM_RAW_DIR = RAW_DIR / "sim"     # produced by the simulation
SUMMARY_DIR = RESULTS_DIR / "summary"
FIGURES_DIR = RESULTS_DIR / "figures"

# --- workload (the same for every mechanism) ---
IO_WAIT_MS = 100.0       # d_io, fixed
CPU_MEAN_MS = 20.0       # s_cpu, mean of an exponential demand

# --- system parameters ---
MAX_IN_SYSTEM = 200      # K, admission limit; beyond it the server answers REJ
NUM_THREADS = 16         # T, pool size of mechanism 2 (and 2')

# --- one measurement ---
DURATION_S = 30.0        # how long the load generator sends requests
WARMUP_S = 5.0           # requests sent before this are not analysed
PAUSE_S = 5.0            # rest between two measurements
REQUEST_TIMEOUT_S = 30.0
REPS = (1, 2, 3)         # r; the rep number is also the seed

# --- factors ---
MECHANISMS = ("asyncio", "threads", "threads_gil", "loom")
CORE_LEVELS = (1, 2, 4, 6)          # c
RHO_LEVELS = (0.2, 0.5, 0.8, 0.9)   # rho = lambda * s_cpu / c
MIN_PHYSICAL_CORES_FOR_6 = 8        # c = 6 also needs 2 free cores for the load generator

MECHANISM_LABELS = {
    "asyncio": "1. event loop (asyncio)",
    "threads": "2. kernel threads (3.14t, no GIL)",
    "threads_gil": "2'. kernel threads (3.14, GIL)",
    "loom": "3. virtual threads (Java Loom)",
}


# Queue order on the CPU in the model (simulation/cpu_lp.py). Decided from
# the phase 1 traces, not tuned: see docs/phase2/campaign-report.md.
COMPUTE_FIRST = {
    "asyncio": True,
    "threads": False,
    "threads_gil": False,
    "loom": True,
}


def cpu_servers(mechanism: str, num_cores: int) -> int:
    """How many requests can compute at once, given c pinned cores.

    asyncio has one loop, and the GIL lets only one thread compute at a time.
    """
    if mechanism in ("asyncio", "threads_gil"):
        return 1
    return num_cores


def uses_thread_pool(mechanism: str) -> bool:
    return mechanism in ("threads", "threads_gil")


def rate_for(num_cores: int, rho: float) -> float:
    """lambda in req/s that puts c cores at utilisation rho."""
    return round(rho * num_cores / (CPU_MEAN_MS / 1000), 6)
