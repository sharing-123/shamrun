import json

import numpy as np
import pandas as pd
import pytest

from shamrun import ShamError, audit, sham


def frame(n=60):
    rng = np.random.default_rng(0)
    x = rng.normal(size=n)
    return pd.DataFrame({"x": x, "y": x + rng.normal(size=n) * 0.1})


def corr(df):
    return {"r": float(df["x"].corr(df["y"]))}


def test_function_and_decorator_agree():
    df = frame()
    keep = df.copy(deep=True)

    @sham(target="y", claim=lambda out: abs(out["r"]) > 0.5, metric="r", n=30)
    def analyse(d):
        """doc"""
        return corr(d)

    r = analyse.audit(df)
    assert r.to_json() != "" and analyse(df) == corr(df) and analyse.__doc__ == "doc"
    assert r.findings == 0 and r.p == pytest.approx(1 / 31)
    assert audit(corr, df, "y", metric="r", n=30).p == r.p
    pd.testing.assert_frame_equal(df, keep)


def test_a_function_that_edits_its_input_harms_nobody():
    df = frame()

    def vandal(d):
        d["x"] = 0
        d.loc[:, "y"] = 1
        d.index = range(len(d))
        return {"hit": True}
    assert audit(vandal, df, "y", claim="hit", n=3).findings == 3
    assert df["x"].std() > 0 and len(df) == 60


def test_the_users_random_state_is_left_alone():
    np.random.seed(1)
    want = np.random.rand()
    np.random.seed(1)
    audit(corr, frame(), "y", metric="r", n=5)
    assert np.random.rand() == want


@pytest.mark.parametrize("y", [
    pd.Categorical(["a", "b", "c"] * 20), pd.date_range("2026-01-01", periods=60), pd.array([1, None, 3] * 20, dtype="Int64"),
    np.array([1, "a", None] * 20, dtype=object), ["λ", "ß", "漢"] * 20, np.arange(60) % 2 == 0,
])
def test_dtypes_survive(y):
    df = pd.DataFrame({"x": range(60), "y": y})
    seen = []
    audit(lambda d: seen.append(d["y"]) or {"hit": False}, df, "y", claim="hit", n=4)
    assert all(s.dtype == df["y"].dtype for s in seen)
    assert not seen[1].equals(df["y"]) and seen[0].equals(df["y"])
    assert sorted(map(str, seen[1])) == sorted(map(str, df["y"]))


def test_strange_indexes_and_names():
    df = frame()
    df.index = pd.MultiIndex.from_product([range(6), range(10)])
    df = pd.concat([df, df[["x"]]], axis=1)  # two columns called x
    r = audit(lambda d: {"r": float(np.corrcoef(d.iloc[:, 0], d["y"])[0, 1])}, df, "y", metric="r", n=10)
    assert r.p == pytest.approx(1 / 11)
    wide = pd.DataFrame(np.random.default_rng(0).normal(size=(30, 2)), columns=pd.MultiIndex.from_tuples([("a", 1), ("b", 2)]))
    assert audit(lambda d: {"hit": True}, wide, [("b", 2)], claim="hit", n=3).findings == 3


def test_integer_target_stays_whole_unless_it_becomes_noise():
    df = pd.DataFrame({"x": range(60), "y": range(60)})
    kinds = []
    grab = lambda d: kinds.append(d["y"].dtype.kind) or {"hit": False}  # noqa: E731
    audit(grab, df, "y", claim="hit", n=1)
    audit(grab, df, "y", claim="hit", n=1, null="noise")
    assert kinds == ["i", "i", "i", "f"]


def test_few_rearrangements_are_admitted():
    df = pd.DataFrame({"x": range(4), "y": [0, 0, 1, 1]})
    assert "few" in [w["code"] for w in audit(lambda d: {"hit": False}, df, "y", claim="hit", n=30).warnings]


def test_nan_scores_are_failures():
    r = None
    calls = []

    def f(d):
        calls.append(1)
        return {"r": 0.5 if len(calls) < 3 else float("nan")}
    r = audit(f, frame(), "y", metric="r", n=5)
    assert r.failed == 4 and json.loads(r.to_json())["failed"] == 4


@pytest.mark.parametrize("kw,words", [
    (dict(claim="hit", n=0), "one sham"), (dict(), "counts as a finding"),
    (dict(claim="hit", max_rate=2), "between 0 and 1"),
    (dict(claim="hit", null="within", block="y"), "at once"),
])
def test_bad_options(kw, words):
    with pytest.raises(ShamError, match=words):
        audit(corr, frame(), "y", **kw)


def test_a_large_table_is_checked_quickly():
    import time
    rng = np.random.default_rng(0)
    df = pd.DataFrame(rng.normal(size=(200_000, 8))).rename(columns=str).assign(
        user=rng.integers(0, 20_000, 200_000), y=rng.random(200_000))
    start = time.time()
    r = audit(lambda d: {"hit": False}, df, "y", claim="hit", n=2)
    assert not r.warnings and time.time() - start < 25
