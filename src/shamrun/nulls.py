"""Ways to destroy the signal, and the hypothesis each one tests."""
from __future__ import annotations

import re
from collections.abc import Sequence

import numpy as np

NULLS = {
    "permute": "the target is independent of every other column, and rows are exchangeable",
    "within": "the target is independent of the other columns inside each block",
    "cluster": "the target is independent of the other columns, and whole clusters are exchangeable",
    "shift": "the target and the other columns are unrelated stationary series",
    "chunks": "the target and the other columns are unrelated once dependence is confined to one chunk",
    "residual": "nothing beyond a linear effect of the covariates explains the target (approximate)",
    "noise": "the target is independent noise that resembles the original",
}
_BLANK = {"", "na", "n/a", "nan", "null", "none"}
_UNIT = re.compile(r"(^|_|\b)(id|subject|patient|participant|donor|user|customer|group|cluster|batch|site|"
                   r"school|household|animal|mouse|family|plate|session|store|hospital|clinic)(_|\b|$|id)", re.I)


class ShamError(ValueError):
    """The requested sham cannot be built from this data."""


def blank(col: np.ndarray) -> np.ndarray:
    return np.array([v is None or v != v or (isinstance(v, str) and v.strip().lower() in _BLANK)
                     or type(v).__name__ in ("NAType", "NaTType") for v in col.tolist()], dtype=bool)


def numeric(col: np.ndarray) -> np.ndarray | None:
    """The column as floats with NaN for blanks, or None when it holds anything else."""
    col = np.asarray(col)
    if col.dtype.kind in "fiu":
        return col.astype(float)
    gaps, out = blank(col), np.full(len(col), np.nan)
    try:
        out[~gaps] = [float(v) for v in col[~gaps].tolist()]
    except (TypeError, ValueError):
        return None
    return out


def codes(col: np.ndarray) -> np.ndarray:
    """Integers that are equal where the values are equal. Survives mixed types."""
    seen: dict = {}
    gaps = blank(np.asarray(col))
    return np.array([seen.setdefault(("gap",) if g else (type(v) is str, v), len(seen))
                     for v, g in zip(np.asarray(col).tolist(), gaps)], dtype=int)


def _groups(key: np.ndarray) -> list[np.ndarray]:
    c = codes(key)
    order = np.argsort(c, kind="stable")
    return np.split(order, np.flatnonzero(np.diff(c[order])) + 1)


def _order(time, n: int) -> np.ndarray:
    if time is None:
        return np.arange(n)
    if blank(np.asarray(time)).any():
        raise ShamError("The time column has gaps, so the rows cannot be put in order.")
    as_num = numeric(time)
    if as_num is not None:
        return np.argsort(as_num, kind="stable")
    values = np.asarray(time)
    if values.dtype.kind == "M":
        return np.argsort(values, kind="stable")
    text = [str(v) for v in values.tolist()]
    try:
        return np.argsort(np.array([t.replace(" ", "T", 1) for t in text], dtype="datetime64[ns]"), kind="stable")
    except ValueError:
        raise ShamError("The time column is neither numeric nor ISO dates such as 2026-01-31.") from None


def _swap_clusters(targets: dict, cluster, rng) -> np.ndarray:
    groups = _groups(cluster)
    n = sum(map(len, groups))
    take = np.arange(n)
    if all(len(set(codes(y)[g])) == 1 for y in targets.values() for g in groups):
        for g, h in zip(groups, rng.permutation(len(groups))):
            take[g] = groups[h][0]
        return take
    by_size: dict[int, list[np.ndarray]] = {}
    for g in groups:
        by_size.setdefault(len(g), []).append(g)
    if all(len(v) == 1 for v in by_size.values()):
        raise ShamError("The target varies inside clusters and no two clusters have the same size, "
                        "so none can trade places. Try 'shift' or 'residual'.")
    for same in by_size.values():
        for g, h in zip(same, rng.permutation(len(same))):
            take[g] = same[h]
    return take


def draw(targets: dict[str, np.ndarray], null: str, rng: np.random.Generator, *, block=None, cluster=None,
         time=None, length: int | None = None, covariates: Sequence[np.ndarray] | None = None) -> dict[str, np.ndarray]:
    """One sham version of the target columns. Several targets move together."""
    if null not in NULLS:
        raise ShamError(f"Unknown null '{null}'. Choose from {', '.join(NULLS)}.")
    needs = {"within": ("block", block), "cluster": ("cluster", cluster), "chunks": ("length", length),
             "residual": ("covariates", covariates)}
    if null in needs and needs[null][1] is None:
        raise ShamError(f"The '{null}' null needs --{needs[null][0]}.")
    targets = {k: np.asarray(v) for k, v in targets.items()}
    n = len(next(iter(targets.values())))
    if n < 2:
        raise ShamError(f"The data has {n} row{'s' * (n != 1)}, which leaves nothing to shuffle.")
    if all(len(set(codes(y).tolist())) < 2 for y in targets.values()):
        raise ShamError("The target has a single value, so every sham would equal the original.")

    if null == "noise":
        return {k: _noise(y, rng) for k, y in targets.items()}
    if null == "residual":
        return _freedman_lane(targets, covariates, rng)

    take = np.arange(n)
    if null == "permute":
        take = rng.permutation(n)
    elif null == "within":
        groups = _groups(block)
        if all(len(set(codes(y)[g].tolist())) < 2 for y in targets.values() for g in groups):
            raise ShamError("The target never varies within a block, so 'within' cannot move it. Try 'cluster'.")
        for g in groups:
            take[g] = rng.permutation(g)
    elif null == "cluster":
        take = _swap_clusters(targets, cluster, rng)
    else:
        order = _order(time, n)
        rank = np.empty(n, int)
        rank[order] = np.arange(n)
        for g in _groups(block) if block is not None else [order]:
            g = g[np.argsort(rank[g], kind="stable")]
            m = len(g)
            if null == "shift":
                # A small offset leaves a slow series almost where it was, so the first and last 5% are skipped.
                gap = max(1, m // 20)
                if m > 2 * gap:
                    take[g] = np.roll(g, int(rng.integers(gap, m - gap + 1)))
            else:
                if length < 1:
                    raise ShamError("--length must be at least 1.")
                runs = [g[i:i + length] for i in range(0, m, length)]
                take[g] = np.concatenate([runs[i] for i in rng.permutation(len(runs))])
        if (take == np.arange(n)).all() and (length or 0) >= n:
            raise ShamError(f"A chunk of {length} rows covers the whole file, so nothing can move.")
    return {k: y[take] for k, y in targets.items()}


def _like(original: np.ndarray, values: np.ndarray, gaps: np.ndarray) -> np.ndarray:
    if original.dtype.kind in "fiu":
        return values
    out = original.astype(object).copy()
    text = any(isinstance(v, str) for v in original.tolist())
    out[~gaps] = [repr(v) if text else v for v in values[~gaps].tolist()]
    return out


def _noise(y: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    gaps, num = blank(y), numeric(y)
    if num is None or len(set(num[~gaps].tolist())) <= 10:
        out = y.copy()
        out[~gaps] = rng.choice(y[~gaps], size=int((~gaps).sum()))
        return out
    values = np.where(gaps, np.nan, rng.normal(np.nanmean(num), np.nanstd(num), len(y)))
    return _like(y, values, gaps)


def _freedman_lane(targets, covariates, rng) -> dict[str, np.ndarray]:
    n = len(next(iter(targets.values())))
    cols = [np.ones(n)]
    for z in covariates:
        num = numeric(z)
        if num is not None:
            if np.isnan(num).any():
                raise ShamError("A covariate has gaps. Fill or drop them before using the 'residual' null.")
            cols.append(num)
        else:
            c = codes(z)
            cols += [(c == level).astype(float) for level in range(1, c.max() + 1)]
    design = np.column_stack(cols)
    if np.linalg.matrix_rank(design) >= n:
        raise ShamError("The covariates fit the target exactly, so no residual is left to shuffle.")
    move, out = rng.permutation(n), {}
    for name, y in targets.items():
        num = numeric(y)
        if num is None or np.isnan(num).any():
            raise ShamError(f"The 'residual' null needs a numeric target without gaps, and '{name}' is not.")
        fit = design @ np.linalg.lstsq(design, num, rcond=None)[0]
        out[name] = _like(y, fit + (num - fit)[move], np.zeros(n, bool))
    return out


def _between(y: np.ndarray, g: np.ndarray) -> float:
    size = np.maximum(np.bincount(g), 1)
    mean = np.bincount(g, y) / size
    return float((size * (mean - y.mean()) ** 2).sum())


def advice(columns: dict[str, np.ndarray], targets: Sequence[str], null: str, time: str | None = None) -> list[dict]:
    """Reasons to doubt that the chosen null suits this data."""
    out: list[dict] = []
    y_raw = np.asarray(columns[targets[0]])
    n, y_codes = len(y_raw), codes(y_raw)
    y = numeric(y_raw)
    y = y_codes.astype(float) if y is None else np.where(np.isnan(y), np.nanmean(y), y)
    levels = y_codes.max() + 1
    others = {k: np.asarray(v) for k, v in columns.items() if k not in targets}
    coded = {k: codes(v) for k, v in others.items()}

    for name, c in coded.items():
        k = c.max() + 1
        if n >= 20 and 2 <= levels <= n / 2 and k == levels and len(set(zip(c.tolist(), y_codes.tolist()))) == levels:
            out.append(dict(code="copy", column=name, text=(
                f"'{name}' matches the target one to one and stays where it is. If it is another form of the "
                f"target, pass it as a second --target so that both move together.")))
    copies = {a["column"] for a in out}

    if null in ("permute", "noise", "residual"):
        for name, c in coded.items():
            k, sizes = c.max() + 1, np.bincount(c)
            num = numeric(others[name])
            fractional = num is not None and np.any(np.mod(num[~np.isnan(num)], 1) != 0)
            if name in copies or fractional or not 5 <= k <= n / 2 or np.median(sizes) < 2:
                continue
            spread = _between(y, c)
            total = float(((y - y.mean()) ** 2).sum())
            constant = total > 0 and spread >= total * (1 - 1e-9)
            if not constant and not _UNIT.search(name):
                continue
            rng = np.random.default_rng(0)
            if total == 0 or any(_between(rng.permutation(y), c) >= spread for _ in range(199)):
                continue
            out.append(dict(code="grouped", column=name, share=spread / total, text=(
                f"Rows sharing a '{name}' have similar targets ({spread / total:.0%} of the variance lies between its "
                f"{k} groups). Shuffling single rows breaks that and makes the null too easy to beat. "
                f"Use --null cluster --cluster {name}.")))
            break
        order = _order(columns[time], n) if time else np.arange(n)
        s = y[order]
        few_runs = levels <= n / 5 and np.count_nonzero(np.diff(y_codes[order])) <= 2 * levels
        monotone = (np.diff(s) >= 0).all() or (np.diff(s) <= 0).all()
        if n >= 30 and s.std() > 0 and not (few_runs or monotone) and not any(a["code"] == "grouped" for a in out):
            d = s - s.mean()
            r = float((d[1:] * d[:-1]).sum() / (d * d).sum())
            if r > max(0.2, 4 / np.sqrt(n)):
                out.append(dict(code="serial", column=targets[0], autocorrelation=r, text=(
                    f"Neighbouring rows have similar targets (lag 1 autocorrelation {r:.2f}). If the file is a time "
                    f"series, shuffling rows destroys that and makes the null too easy to beat. Use --null shift.")))
    return out
