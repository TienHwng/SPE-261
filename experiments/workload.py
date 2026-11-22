"""The request stream, shared by the real load generator and the simulation.

Same seed -> same arrival times and same CPU demands, for every mechanism
(common random numbers). Arrivals and CPU demands come from two separate
random streams, so request number i asks for the same CPU time at every
lambda too.
"""
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Request:
    req_id: int
    send_at_s: float   # offset from the start of the run
    cpu_ms: float


def make_workload(rate_per_s: float, duration_s: float, cpu_mean_ms: float, seed: int) -> list[Request]:
    arrival_rng = random.Random(f"arrivals-{seed}")
    cpu_rng = random.Random(f"cpu-{seed}")
    requests = []
    t = 0.0
    while True:
        t += arrival_rng.expovariate(rate_per_s)
        if t >= duration_s:
            break
        cpu_ms = cpu_rng.expovariate(1 / cpu_mean_ms)
        requests.append(Request(req_id=len(requests), send_at_s=t, cpu_ms=cpu_ms))
    return requests
