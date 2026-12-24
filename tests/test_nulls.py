import numpy as np
import pytest

from shamrun.nulls import ShamError, advice, draw


def go(y, null, seed=0, **kw):
    return draw({"y": np.asarray(y, dtype=object)}, null, np.random.default_rng(seed), **kw)["y"]


def test_permute_keeps_the_values_and_moves_them():
    y = np.arange(50)
    out = go(y, "permute")
    assert sorted(out) == list(y) and list(out) != list(y)


def test_two_targets_move_together():
    out = draw({"time": np.arange(30), "event": np.arange(30) * 10}, "permute", np.random.default_rng(1))
    assert (out["event"] == out["time"] * 10).all()


def test_within_never_crosses_a_block():
    block = np.array(list("aabbbcccc") * 4)
    y = np.array([f"{b}{i}" for i, b in enumerate(block)])
    out = go(y, "within", block=block)
    assert all(v[0] == b for v, b in zip(out, block)) and list(out) != list(y)


def test_cluster_moves_labels_as_whole_units():
    cluster = np.repeat(np.arange(12), [1, 2, 3, 4] * 3)
    label = np.repeat([0, 1] * 6, [1, 2, 3, 4] * 3)
    seen = set()
    for s in range(20):
        out = go(label, "cluster", seed=s, cluster=cluster)
        per = [set(out[cluster == c]) for c in range(12)]
        assert all(len(p) == 1 for p in per)
        assert sum(p == {1} for p in per) == 6
        seen.add(tuple(out))
    assert len(seen) > 10


def test_cluster_with_varying_target_swaps_equal_sizes_in_order():
    cluster = np.repeat([0, 1, 2, 3], 5)
    y = np.arange(20)
    out = go(y, "cluster", seed=3, cluster=cluster).reshape(4, 5)
    assert sorted(r[0] // 5 for r in out) == [0, 1, 2, 3]
    assert all((np.diff(r.astype(int)) == 1).all() for r in out)


def test_cluster_without_partners_is_refused():
    with pytest.raises(ShamError, match="same size"):
        go(np.arange(6), "cluster", cluster=np.array([0, 1, 1, 2, 2, 2]))


def test_shift_is_circular_and_follows_time_not_file_order():
    time = np.random.default_rng(0).permutation(40)
    out = go(time, "shift", time=time)  # target equals its own time stamp
    steps = (out[np.argsort(time)].astype(int) - np.arange(40)) % 40
    assert len(set(steps)) == 1 and 2 <= steps[0] <= 38


def test_shift_stays_inside_each_series():
    block = np.repeat(["a", "b"], 30)
    out = go(np.arange(60), "shift", block=block)
    assert set(out[:30]) == set(range(30))


def test_chunks_keep_runs_intact():
    out = go(np.arange(60), "chunks", length=10).astype(int).reshape(6, 10)
    assert (np.diff(out, axis=1) == 1).all() and list(out[:, 0]) != sorted(out[:, 0])


def test_residual_keeps_the_covariate_effect():
    rng = np.random.default_rng(0)
    z, x = rng.normal(size=(2, 2000))
    y = 3 * z + 2 * x + rng.normal(size=2000)
    out = go(y, "residual", covariates=[z]).astype(float)
    assert np.polyfit(z, out, 1)[0] == pytest.approx(3, abs=0.2)
    assert abs(np.corrcoef(x, out - 3 * z)[0, 1]) < 0.08


def test_residual_takes_text_covariates_and_refuses_text_targets():
    g = np.array(["a", "b"] * 20)
    y = np.where(g == "a", 10.0, 0.0) + np.arange(40) * 0.01
    out = go(y, "residual", covariates=[g]).astype(float)
    assert out[g == "a"].min() > 9
    with pytest.raises(ShamError, match="numeric"):
        go(g, "residual", covariates=[y])


def test_noise_matches_moments_and_leaves_gaps_in_place():
    y = np.random.default_rng(0).normal(5, 2, 4000)
    y[7] = np.nan
    out = go(y, "noise").astype(float)
    assert np.isnan(out[7]) and np.isnan(out).sum() == 1
    assert np.nanmean(out) == pytest.approx(5, abs=0.2) and np.nanstd(out) == pytest.approx(2, abs=0.15)


def test_noise_on_classes_draws_classes():
    assert set(go(["x", "y"] * 50, "noise")) == {"x", "y"}


def test_csv_text_numbers_count_as_numeric():
    out = go(np.array(["1.5", "2.5", "", "4"] * 10, dtype=object), "noise")
    assert out[2] == "" and isinstance(float(out[0]), float)


@pytest.mark.parametrize("y", [[], [1], [1, 1, 1], [np.nan, np.nan]])
def test_nothing_to_shuffle_is_an_error(y):
    with pytest.raises(ShamError):
        go(y, "permute")


def test_blocks_that_cannot_move_are_an_error():
    with pytest.raises(ShamError, match="within"):
        go([0, 0, 1, 1], "within", block=np.array([1, 1, 2, 2]))


def test_missing_options_and_unknown_names():
    for null in ("within", "cluster", "residual", "chunks"):
        with pytest.raises(ShamError, match="needs"):
            go([1, 2, 3, 4], null)
    with pytest.raises(ShamError, match="Unknown"):
        go([1, 2, 3], "magic")


def test_same_seed_same_sham():
    assert list(go(range(30), "permute", 5)) == list(go(range(30), "permute", 5))


# advice: each warning has a case that must fire and one that must stay quiet
def codes(cols, target="y", null="permute", **kw):
    return [a["code"] for a in advice({k: np.asarray(v, dtype=object) for k, v in cols.items()}, [target], null, **kw)]


def test_repeated_subjects_draw_a_warning():
    subject = np.repeat(np.arange(20), 4)
    assert codes({"subject": subject, "y": subject % 2}) == ["grouped"]


def test_independent_rows_draw_none():
    rng = np.random.default_rng(0)
    site, x, y = rng.integers(0, 8, 80), rng.normal(size=80), rng.integers(0, 2, 80)
    assert codes({"id": np.arange(80), "site": site, "x": x, "y": y}) == []


def test_an_informative_category_is_not_mistaken_for_a_cluster():
    rng = np.random.default_rng(0)
    colour = rng.integers(0, 6, 300)
    assert codes({"colour": colour, "y": colour + rng.normal(size=300)}) == []


def test_autocorrelated_series_draws_a_warning():
    walk = np.cumsum(np.random.default_rng(0).normal(size=300))
    assert codes({"x": np.random.default_rng(1).normal(size=300), "y": walk}) == ["serial"]


def test_a_file_sorted_by_class_does_not():
    assert codes({"x": np.random.default_rng(0).normal(size=150), "y": np.repeat(["a", "b", "c"], 50)}) == []


def test_a_copy_of_the_target_draws_a_warning():
    y = np.random.default_rng(0).integers(0, 2, 100)
    assert codes({"y": y, "label": np.where(y == 1, "yes", "no")}) == ["copy"]
    assert codes({"y": y, "other": np.random.default_rng(1).integers(0, 2, 100)}) == []


def test_the_right_null_silences_the_warning():
    subject = np.repeat(np.arange(20), 4)
    assert codes({"subject": subject, "y": subject % 2}, null="cluster") == []
