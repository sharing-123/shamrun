"""The two numbers in a report."""
from __future__ import annotations

import math
from collections.abc import Sequence


def _at_most(k: int, n: int, p: float) -> float:
    """P(X <= k) for a binomial, summed in logs so large n does not underflow."""
    if k < 0:
        return 0.0
    if k >= n or p <= 0:
        return 1.0
    if p >= 1:
        return 0.0
    lp, lq, ln = math.log(p), math.log1p(-p), math.lgamma(n + 1)
    return min(1.0, math.fsum(
        math.exp(ln - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq) for i in range(k + 1)))


def _solve(k: int, n: int, level: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _at_most(k, n, mid) > level else (lo, mid)
    return (lo + hi) / 2


def interval(k: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    """Two-sided Clopper-Pearson interval for k findings in n runs."""
    if n == 0:
        return 0.0, 1.0
    tail = (1 - confidence) / 2
    return (0.0 if k == 0 else _solve(k - 1, n, 1 - tail)), (1.0 if k == n else _solve(k, n, tail))


def p_value(real: float, shams: Sequence[float], lower_is_better: bool = False) -> float:
    """(b + 1) / (m + 1), where b counts shams at least as good as the real score.

    A sham within rounding error of the real score is a tie, and ties count.
    """
    sign = -1 if lower_is_better else 1
    slack = 1e-12 * max(1.0, abs(real))
    b = sum(sign * s >= sign * real - slack for s in shams)
    return (b + 1) / (len(shams) + 1)
