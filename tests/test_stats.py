import numpy as np
import pytest
from scipy.stats import beta

from shamrun.stats import interval, p_value


@pytest.mark.parametrize("n", [1, 5, 20, 50, 999, 5000])
def test_interval_matches_the_beta_quantiles(n):
    for k in {0, 1, n // 3, n - 1, n}:
        lo, hi = interval(k, n)
        assert lo == pytest.approx(0 if k == 0 else beta.ppf(0.025, k, n - k + 1), abs=1e-9)
        assert hi == pytest.approx(1 if k == n else beta.ppf(0.975, k + 1, n - k), abs=1e-9)


def test_interval_covers_at_least_95_percent():
    from scipy.stats import binom

    for p in (0.01, 0.05, 0.3):
        ks = np.arange(51)
        inside = np.array([lo <= p <= hi for lo, hi in (interval(int(k), 50) for k in ks)])
        assert binom.pmf(ks, 50, p)[inside].sum() >= 0.95


def test_p_value_counts_ties_against_you():
    assert p_value(1.0, [1.0, 0.5, 0.2]) == 2 / 4
    assert p_value(0.1, [1.0, 0.5, 0.2], lower_is_better=True) == 1 / 4
    assert p_value(0.1 + 0.2, [0.3]) == 1.0


def test_p_value_is_uniform_under_the_null():
    rng = np.random.default_rng(0)
    p = np.array([p_value(a[0], a[1:]) for a in rng.normal(size=(4000, 20))])
    assert (p <= 0.05).mean() == pytest.approx(0.05, abs=0.011)  # three standard errors
