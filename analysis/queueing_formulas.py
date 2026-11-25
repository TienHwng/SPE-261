"""Closed-form queueing results used as the analytical reference.

Sources: lecture pe4 (M/M/1, M/M/c with Erlang C, Little's law) and Jain
(1991) ch. 31 (M/M/1/K, M/M/c/K). M/D/1 is the Pollaczek-Khinchine formula
with a constant service time. All times are in ms, rates in requests per ms.
Every function returns a dict with
    W   mean response time        Wq  mean waiting time
    L   mean number in system     X   throughput
    U   utilisation per server    P_block  probability of rejection
"""
from __future__ import annotations

import math


def _result(lam: float, service_ms: float, num_servers: int, L: float, P_block: float) -> dict:
    X = lam * (1 - P_block)
    W = L / X if X > 0 else float("nan")  # Little's law
    return {"W": W, "Wq": W - service_ms, "L": L, "X": X, "U": X * service_ms / num_servers, "P_block": P_block}


def mm1(lam: float, service_ms: float) -> dict:
    rho = lam * service_ms
    if rho >= 1:
        raise ValueError(f"M/M/1 is unstable at rho = {rho:.3f}")
    return _result(lam, service_ms, 1, rho / (1 - rho), 0.0)


def md1(lam: float, service_ms: float) -> dict:
    rho = lam * service_ms
    if rho >= 1:
        raise ValueError(f"M/D/1 is unstable at rho = {rho:.3f}")
    Wq = rho * service_ms / (2 * (1 - rho))
    return _result(lam, service_ms, 1, lam * (Wq + service_ms), 0.0)


def erlang_c(num_servers: int, offered_load: float) -> float:
    """Probability that an arrival has to wait in M/M/c (pe4). offered_load a = lambda * s."""
    rho = offered_load / num_servers
    if rho >= 1:
        raise ValueError(f"M/M/c is unstable at rho = {rho:.3f}")
    below_c = sum(offered_load ** k / math.factorial(k) for k in range(num_servers))
    at_c = offered_load ** num_servers / math.factorial(num_servers) / (1 - rho)
    return at_c / (below_c + at_c)


def mmc(lam: float, service_ms: float, num_servers: int) -> dict:
    p_wait = erlang_c(num_servers, lam * service_ms)
    Wq = p_wait / (num_servers / service_ms - lam)
    return _result(lam, service_ms, num_servers, lam * (Wq + service_ms), 0.0)


def mmck(lam: float, service_ms: float, num_servers: int, max_in_system: int) -> dict:
    """M/M/c/K from its birth-death chain: p(n) proportional to prod lambda / (min(k, c) mu)."""
    mu = 1 / service_ms
    probabilities = [1.0]
    for n in range(1, max_in_system + 1):
        probabilities.append(probabilities[-1] * lam / (min(n, num_servers) * mu))
    total = sum(probabilities)
    probabilities = [p / total for p in probabilities]
    L = sum(n * p for n, p in enumerate(probabilities))
    return _result(lam, service_ms, num_servers, L, probabilities[-1])


def mechanism_reference(lam: float, io_wait_ms: float, cpu_ms: float, num_cpu_servers: int,
                        num_threads: int | None, read_on_cpu: bool = False) -> dict:
    """Analytical mean response time of the server model, where one exists.

    No thread pool (asyncio, Loom): the fixed I/O wait is an infinite-server
    station, so it keeps the Poisson arrivals Poisson and in order, and the CPU
    is an M/M/c queue behind it. Exact:  W = d_io + Wq(M/M/c) + s_cpu.

    Thread pool with c >= T (threads never wait for a core): the pool is an
    M/G/T queue whose service is d_io + cpu. Only an approximation exists
    (Allen-Cunneen):  Wq ~ Wq(M/M/T) * (Ca^2 + Cs^2) / 2  with Ca^2 = 1 and
    Cs^2 = var / mean^2 = cpu^2 / (d_io + cpu)^2 (the I/O part is constant).

    Otherwise (pool and fewer cores, e.g. the GIL case) there is no closed
    form, and only the simulation can answer.

    read_on_cpu: the request is also READ by a CPU server (the real servers do
    this), so it queues for the CPU twice. The two visits are correlated and
    there is no closed form; we return the one-visit value, which is a LOWER
    BOUND (the read can only add waiting). The simulation gives the real value.
    """
    if num_threads is None:
        cpu = mmc(lam, cpu_ms, num_cpu_servers)
        if read_on_cpu:
            return {"W": io_wait_ms + cpu["W"], "Wq": cpu["Wq"], "method": "lower bound (one CPU visit)"}
        return {"W": io_wait_ms + cpu["W"], "Wq": cpu["Wq"], "method": "exact (M/M/c behind a delay)"}
    if num_cpu_servers >= num_threads:
        hold_ms = io_wait_ms + cpu_ms
        pool = mmc(lam, hold_ms, num_threads)
        cs2 = cpu_ms ** 2 / hold_ms ** 2
        Wq = pool["Wq"] * (1 + cs2) / 2
        return {"W": Wq + hold_ms, "Wq": Wq, "method": "approx (Allen-Cunneen M/G/T)"}
    return {"W": float("nan"), "Wq": float("nan"), "method": "none (simulation only)"}
