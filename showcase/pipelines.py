"""Six analyses that go wrong in a known way, each next to its repair. All return a p-value.

Every one works on data without signal, so a p-value below 0.05 is a false finding, and a sound
analysis should produce one about 5% of the time or less.
"""
from math import comb

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier


def features(n=80, p=100, seed=1):
    rng = np.random.default_rng(seed)
    return pd.DataFrame(rng.normal(size=(n, p))).rename(columns=str).assign(y=rng.permutation(np.arange(n) % 2))


def binomial(right, n, base=0.5):
    return sum(comb(n, k) * base**k * (1 - base) ** (n - k) for k in range(int(right), n + 1))


def _strongest(X, y, k=20):
    return np.argsort(-np.abs(X[y == 1].mean(0) - X[y == 0].mean(0)))[:k]


def _split(df):
    X, y = df.drop(columns="y").to_numpy(float), df["y"].to_numpy(int)
    cut = len(y) // 2
    return X, y, slice(None, cut), slice(cut, None)


def select_all(df):
    X, y, tr, te = _split(df)
    X = X[:, _strongest(X, y)]
    right = LogisticRegression().fit(X[tr], y[tr]).predict(X[te]) == y[te]
    return binomial(right.sum(), len(right))


def select_train(df):
    X, y, tr, te = _split(df)
    X = X[:, _strongest(X[tr], y[tr])]
    right = LogisticRegression().fit(X[tr], y[tr]).predict(X[te]) == y[te]
    return binomial(right.sum(), len(right))


def _each(df, k=20):
    X, y = df.drop(columns="y").to_numpy(float)[:, :k], df["y"].to_numpy(int)
    return stats.ttest_ind(X[y == 1], X[y == 0]).pvalue


def best_of_20(df):
    return _each(df).min()


def bonferroni(df):
    return min(1.0, 20 * _each(df).min())


def peek(df):
    x, y = df["0"].to_numpy(), df["y"].to_numpy(int)
    p = 1.0
    for stop in range(20, len(y) + 1, 5):
        p = stats.ttest_ind(x[:stop][y[:stop] == 1], x[:stop][y[:stop] == 0]).pvalue
        if p < 0.05:
            break
    return p


def fixed_size(df):
    return _each(df, 1)[0]


def imbalanced(seed=2):
    rng = np.random.default_rng(seed)
    return pd.DataFrame(rng.normal(size=(150, 5))).rename(columns=str).assign(y=rng.permutation(np.arange(150) % 5 == 0).astype(int))


def _balance(rows, y, rng):
    rare = rows[y[rows] == 1]
    return np.concatenate([rows, rng.choice(rare, (y[rows] == 0).sum() - len(rare))])


def _hits(X, y, tr, te):
    """Of the rare rows in the test set, how many were called rare more often than common rows were."""
    said = KNeighborsClassifier(1).fit(X[tr], y[tr]).predict(X[te])
    table = [[((said == a) & (y[te] == b)).sum() for b in (1, 0)] for a in (1, 0)]
    return stats.fisher_exact(table, alternative="greater")[1]


def oversample_first(df):
    X, y, *_ = _split(df)
    rng = np.random.default_rng(0)
    rows = rng.permutation(_balance(np.arange(len(y)), y, rng))
    return _hits(X, y, rows[: len(rows) // 2], rows[len(rows) // 2:])


def oversample_train(df):
    X, y, *_ = _split(df)
    rng = np.random.default_rng(0)
    rows = rng.permutation(len(y))
    return _hits(X, y, _balance(rows[:75], y, rng), rows[75:])


def categories(seed=3):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({"shop": rng.integers(0, 60, 200), "y": rng.normal(size=200)})


def encode_all(df):
    code = df.groupby("shop")["y"].transform("mean").to_numpy()
    return stats.pearsonr(code[100:], df["y"].to_numpy()[100:], alternative="greater").pvalue


def encode_train(df):
    train = df.iloc[:100]
    code = df["shop"].map(train.groupby("shop")["y"].mean()).fillna(train["y"].mean()).to_numpy()
    return stats.pearsonr(code[100:], df["y"].to_numpy()[100:], alternative="greater").pvalue


def patients(seed=4):
    """24 patients, 10 readings each. The treatment belongs to the patient, and so does most of the variation."""
    rng = np.random.default_rng(seed)
    who = np.repeat(np.arange(24), 10)
    level = rng.normal(size=24)[who] + 0.5 * rng.normal(size=240)
    return pd.DataFrame({"patient": who, "level": level, "y": rng.permutation(np.arange(24) % 2)[who]})


def reading_level(df):
    return stats.ttest_ind(df["level"][df["y"] == 1], df["level"][df["y"] == 0]).pvalue


def patient_level(df):
    m = df.groupby("patient").agg(level=("level", "mean"), y=("y", "first"))
    return stats.ttest_ind(m["level"][m["y"] == 1], m["level"][m["y"] == 0]).pvalue


def walks(seed=5):
    rng = np.random.default_rng(seed)
    ar = np.zeros((2, 400))
    for t in range(1, 400):
        ar[:, t] = 0.95 * ar[:, t - 1] + rng.normal(size=2)
    return pd.DataFrame({"x": ar[0], "y": ar[1]})


def correlate(df):
    return stats.pearsonr(df["x"], df["y"]).pvalue


ROW = {}
PAIRS = [
    ("features picked on all rows", "features picked on the training rows", features, select_all, select_train, ROW),
    ("best of 20 tests reported", "Bonferroni over the 20 tests", features, best_of_20, bonferroni, ROW),
    ("test repeated until significant", "one test at the planned size", features, peek, fixed_size, ROW),
    ("rare class duplicated before the split", "rare class duplicated in training only", imbalanced, oversample_first, oversample_train, ROW),
    ("target encoding fitted on all rows", "target encoding fitted on the training rows", categories, encode_all, encode_train, ROW),
    ("readings treated as patients", "one mean per patient", patients, reading_level, patient_level, {"null": "cluster", "cluster": "patient"}),
]
