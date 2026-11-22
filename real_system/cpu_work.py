"""Real CPU work of a requested length, used by the two Python servers."""
from __future__ import annotations

import statistics
import time


def spin(num_iterations: int) -> int:
    x = 0
    for i in range(num_iterations):
        x ^= i
    return x


class CpuBurner:
    """Burns CPU for roughly `us` microseconds.

    The work is a fixed number of loop iterations, calibrated once at start-up.
    It is NOT "spin until the clock says so": when threads share a core, or
    fight for the GIL, the same request really takes longer, which is exactly
    the effect we want to measure.
    """

    def __init__(self, trial_ms: float = 20.0, num_trials: int = 15):
        spin(200_000)  # warm-up
        num_iterations = 100_000
        rates = []
        for _ in range(num_trials):
            start = time.perf_counter()
            spin(num_iterations)
            elapsed_s = time.perf_counter() - start
            rates.append(num_iterations / elapsed_s)
            num_iterations = max(10_000, int(rates[-1] * trial_ms / 1000))
        # Median, so one trial disturbed by the OS does not skew the speed.
        self.iterations_per_us = statistics.median(rates) / 1e6

    def burn_us(self, us: float) -> int:
        return spin(int(us * self.iterations_per_us))
