"""Every fixed parameter and every factor level of the evaluation, in one place.

See docs/phase2/dev-spec.md for why each value was chosen.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # the repo root
RESULTS_DIR = ROOT / "evaluation" / "results"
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
# A level of c runs only when the machine has c + 2 physical cores (2 for the
# load generator); run_measurements skips the others, e.g. c = 6 below 8 cores.

MECHANISM_LABELS = {
    "asyncio": "1. event loop (asyncio)",
    "threads": "2. kernel threads (3.14t, no GIL)",
    "threads_gil": "2'. kernel threads (3.14, GIL)",
    "loom": "3. virtual threads (Java Loom)",
}


# Queue order on the CPU in the model (simulation/cpu_lp.py). Decided from
# the phase 1 traces, not tuned: see docs/phase2/README.md, section 4.
COMPUTE_FIRST = {
    "asyncio": True,
    "threads": False,
    "threads_gil": False,
    "loom": True,
}


# How the CPU is shared (simulation/cpu_lp.py). Kernel threads are preempted by
# the OS (or take turns on the GIL), so they share the cores; a coroutine or a
# virtual thread keeps its loop or carrier until it yields.
CPU_SHARING = {
    "asyncio": False,
    "threads": True,
    "threads_gil": True,
    "loom": False,
}

# Connections that can wait to be read before the OS refuses new ones. The
# servers ask for 1024, but the overloaded runs on this Windows machine show a
# much smaller queue. evaluation/experiments/run_simulations.py estimates it from the
# measurements (Little's law) and passes it to the model; this default is only
# for ad hoc runs.
BACKLOG = 280


# The GIL (mechanism 2'): a thread that wants the GIL back while another thread
# computes waits for the switch interval, sys.getswitchinterval() = 5 ms by
# default. The main thread of real_system/servers/thread_server.py lets the GIL
# go twice per request (listener.accept and conn.recv), so it waits twice.
GIL_SWITCH_INTERVAL_MS = 5.0
GIL_RELEASES_PER_READ = 2


def read_gil_wait_ms(mechanism: str) -> float:
    return GIL_RELEASES_PER_READ * GIL_SWITCH_INTERVAL_MS if mechanism == "threads_gil" else 0.0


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
