"""Cross-validate, and pick the 20 columns afresh inside each fold."""
import json
import sys

import numpy as np

data = np.loadtxt(sys.argv[1], delimiter=",", skiprows=1)
X, y = data[:, :-1], data[:, -1] == 1


def best(X, y):
    gap = X[y].mean(axis=0) - X[~y].mean(axis=0)
    return np.argsort(-np.abs(gap))[:20]


right = 0
for test in np.array_split(np.arange(len(y)), 5):
    train = np.setdiff1d(np.arange(len(y)), test)
    keep = best(X[train], y[train])
    seen, new = X[train][:, keep], X[test][:, keep]
    a, b = seen[y[train]].mean(axis=0), seen[~y[train]].mean(axis=0)
    guess = ((new - a) ** 2).sum(axis=1) < ((new - b) ** 2).sum(axis=1)
    right += (guess == y[test]).sum()
print(json.dumps({"accuracy": round(right / len(y), 4)}))
