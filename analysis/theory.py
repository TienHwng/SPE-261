from __future__ import annotations
from typing import Dict


def _stable(lam: float, c: int, mu: float) -> float:
    """rho_offered = lam/(c mu); infinite-buffer systems need rho_offered < 1."""
    rho_offered = lam / (c * mu)
    if not 0 <= rho_offered < 1:
        raise ValueError(f"unstable: rho_offered={rho_offered:.3f} >= 1")
    return rho_offered


def _result(rho_offered: float, n: float, n_q: float, r: float, w: float) -> Dict[str, float]:
    """Result record; with an infinite buffer and rho_offered < 1, utilization = rho_offered."""
    return {"rho_offered": rho_offered, "utilization": rho_offered, "n": n, "n_q": n_q, "r": r, "w": w}


def mm1(lam: float, mu: float) -> Dict[str, float]:
    """
    M/M/1: with x = rho_offered, E[n] = x/(1-x), E[n_q] = x^2/(1-x),
    E[r] = (1/mu)/(1-x), E[w] = x (1/mu)/(1-x), U = x.
    """
    x = _stable(lam, 1, mu)
    return _result(x, x / (1 - x), x ** 2 / (1 - x), (1 / mu) / (1 - x), x * (1 / mu) / (1 - x))


def erlang_c(c: int, lam: float, mu: float) -> float:
    """
    Erlang C = P(all c busy) = (c x)^c / (c! (1-x)) * p_0, x = rho_offered,
    p_0 = [sum_{k<c} (c x)^k/k! + (c x)^c/(c!(1-x))]^-1 accumulated term by term in O(c).
    """
    x = _stable(lam, c, mu)
    a, term, head = c * x, 1.0, 0.0
    for k in range(c):
        head += term
        term *= a / (k + 1)                 
    tail = term / (1 - x)                  
    return tail / (head + tail)


def mmc(lam: float, mu: float, c: int) -> Dict[str, float]:
    """
    M/M/c, x = rho_offered: E[n_q] = x C/(1-x), E[n] = c x + E[n_q],
    E[w] = C/(c mu (1-x)), E[r] = E[w] + 1/mu, U = x.
    """
    x = _stable(lam, c, mu)
    cc = erlang_c(c, lam, mu)
    n_q, w = x * cc / (1 - x), cc / (c * mu * (1 - x))
    return _result(x, c * x + n_q, n_q, w + 1 / mu, w)


def mminf(lam: float, mu: float) -> Dict[str, float]:
    """M/M/inf (delay centre): E[n]=lam/mu, E[n_q]=0, E[r]=E[s]=1/mu. Holds for M/G/inf (Jain Box 31.8)."""
    return _result(0.0, lam / mu, 0.0, 1 / mu, 0.0)


def md1(lam: float, mu: float) -> Dict[str, float]:
    """M/D/1: E[n]=x+x^2/(2(1-x)), E[r]=1/mu+x/(2 mu (1-x)), x = rho_offered; E[w] = E[r] - 1/mu, E[n_q] = E[n] - x."""
    x = _stable(lam, 1, mu)
    r = 1 / mu + x / (2 * mu * (1 - x))
    n = x + x ** 2 / (2 * (1 - x))
    return _result(x, n, n - x, r, r - 1 / mu)


def tandem_delay_then(node: Dict[str, float], lam: float, d_io: float) -> Dict[str, float]:
    """
    Constant I/O delay (IS node) followed by a CPU node: E[r] = d_io + E[r]_node, E[n] = lam E[r].
    Treating the delayed stream as the same Poisson stream is an assumption outside the slides.
    """
    r = d_io + node["r"]
    return {**node, "n": lam * r, "r": r}


def is_covered(c: int, deterministic_service: bool) -> bool:
    """Deterministic service with c > 1 has no formula in the sources: simulation only."""
    return not (deterministic_service and c > 1)


def reference(lam: float, mu: float, c: int, d_io: float, deterministic_service: bool):
    """Analytical reference for one cell, or None when no formula exists (deterministic service, c > 1)."""
    if not is_covered(c, deterministic_service):
        return None
    node = md1(lam, mu) if deterministic_service else mmc(lam, mu, c)
    return tandem_delay_then(node, lam, d_io)
