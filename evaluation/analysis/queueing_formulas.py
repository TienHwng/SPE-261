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
