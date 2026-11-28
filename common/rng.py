"""
Random-variate samplers shared by the real client and the simulator.

Every seeded sampler owns its own random.Random stream (one stream per variable, non-zero odd seed), a sampler is a callable returning one variate.
"""
from __future__ import annotations
import math
import random
from typing import Iterable


class Sampler:
    """Base class: `sampler()` returns one variate, `sampler.mean` its expected value."""
    mean: float = 0.0

    def __call__(self) -> float:
        raise NotImplementedError


class ConstSampler(Sampler):
    """Deterministic value (D in Kendall notation), used by deterministic models."""

    def __init__(self, value: float):
        self.mean = float(value)

    def __call__(self) -> float:
        return self.mean


class _SeededSampler(Sampler):
    """Owns one pseudo-random stream; seed must be odd and non-zero."""

    def __init__(self, seed: int):
        if seed == 0 or seed % 2 == 0:
            raise ValueError("seed must be odd and non-zero")
        self._rng = random.Random(seed)
        self.u = lambda: 1.0 - self._rng.random()   # U(0,1], so log(u) is finite


class ExpSampler(_SeededSampler):
    """exp(a) with a = mean, inverse transform x = -a*ln(u)."""

    def __init__(self, mean: float, seed: int):
        super().__init__(seed)
        self.mean = float(mean)

    def __call__(self) -> float:
        return -self.mean * math.log(self.u())


class EmpiricalSampler(_SeededSampler):
    """
    Empirical distribution of a trace, sampled by discrete inverse transform:
    with n equally likely sorted values, the first value whose CDF k/n >= u is index ceil(u*n)-1. O(1).
    """

    def __init__(self, values: Iterable[float], seed: int):
        super().__init__(seed)
        self._values = sorted(values)
        if not self._values:
            raise ValueError("empty trace")
        self.mean = sum(self._values) / len(self._values)

    def __call__(self) -> float:
        n = len(self._values)
        return self._values[min(n - 1, math.ceil(self.u() * n) - 1)]
