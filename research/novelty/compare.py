"""Run the closest tools on one leaky pipeline fed pure noise.

python compare.py --placebokit PATH/src [--dowhy]
The honest answer on this data is that nothing was found.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_selection import SelectKBest
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import permutation_test_score
from sklearn.pipeline import make_pipeline

HERE = Path(__file__).parent
ap = argparse.ArgumentParser()
ap.add_argument("--placebokit")
ap.add_argument("--dowhy", action="store_true")
ap.add_argument("--csv", help="also save the noise data here, with a batch column, for nullgarden")
args = ap.parse_args()

rng = np.random.default_rng(0)
X = rng.normal(size=(80, 1000))
y = rng.permutation(np.repeat([0, 1], 40))
Xsel = SelectKBest(k=20).fit_transform(X, y)
out = {}


def run_script(labels, folder, i):
    path = Path(folder) / f"{i}.csv"
    pd.DataFrame(X, columns=[f"f{j}" for j in range(X.shape[1])]).assign(y=labels).to_csv(path, index=False)
    done = subprocess.run([sys.executable, HERE / "pipeline_leaky.py", path], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)["accuracy"]


if args.csv:
    d = pd.DataFrame(X, columns=[f"f{j}" for j in range(X.shape[1])])
    d.insert(0, "label", y)
    d.insert(0, "batch", np.arange(80) % 4)
    d.insert(0, "sample_id", [f"s{i}" for i in range(80)])
    d.to_csv(args.csv, index=False)

lr = LogisticRegression(max_iter=1000)
s, _, p = permutation_test_score(lr, Xsel, y, cv=5, n_permutations=99, random_state=0)
out["sklearn, matrix the script hands it"] = dict(score=s, p=p)
s, _, p = permutation_test_score(make_pipeline(SelectKBest(k=20), lr), X, y, cv=5, n_permutations=99, random_state=0)
out["sklearn, after rewriting as a Pipeline"] = dict(score=s, p=p)

if args.placebokit:
    sys.path.insert(0, args.placebokit)
    from placebokit import PermutedWeights, ShuffledLabels, run_controls

    order = np.random.default_rng(1).permutation(80)
    print(run_controls(
        Xsel, y, fit=lambda a, b: LogisticRegression(max_iter=1000).fit(a, b).predict,
        score=lambda t, q: float(np.mean(t == q)), train_idx=order[:56], test_idx=order[56:],
        controls=[ShuffledLabels(), PermutedWeights()], B=99, seed=0))

if args.dowhy:
    from dowhy import CausalModel

    best = int(np.argmax(np.abs([np.corrcoef(X[:, j], y)[0, 1] for j in range(X.shape[1])])))
    df = pd.DataFrame({"t": X[:, best], "y": y.astype(float), "w": X[:, 0]})
    m = CausalModel(df, treatment="t", outcome="y", common_causes=["w"])
    est = m.identify_effect(proceed_when_unidentifiable=True)
    eff = m.estimate_effect(est, method_name="backdoor.linear_regression", test_significance=True)
    ref = m.refute_estimate(est, eff, method_name="placebo_treatment_refuter", placebo_type="permute", num_simulations=99)
    out["dowhy placebo refuter, best noise feature"] = dict(
        effect=float(eff.value), effect_p=float(np.ravel(eff.test_stat_significance()["p_value"])[0]),
        placebo_effect=float(ref.new_effect), refuter_p=float(ref.refutation_result["p_value"]))

with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(6) as pool:
    real = run_script(y, tmp, "real")
    shams = list(pool.map(lambda i: run_script(np.random.default_rng(100 + i).permutation(y), tmp, i), range(40)))
out["whole script rerun on permuted labels"] = dict(
    score=real, sham_mean=float(np.mean(shams)), shams_claiming_070=int(sum(a >= 0.7 for a in shams)), runs=len(shams),
    p=(1 + sum(a >= real for a in shams)) / (len(shams) + 1))
print(json.dumps(out, indent=1, default=float))
