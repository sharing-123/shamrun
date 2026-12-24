"""Measure everything the README claims and write docs/evidence.json.

python showcase/evidence.py          two to four minutes on 12 cores
"""
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = os.environ["OMP_NUM_THREADS"] = "1"  # twelve processes share the cores

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "showcase")]

import pipelines as pl  # noqa: E402

import shamrun  # noqa: E402
from shamrun.demo import noise  # noqa: E402
from shamrun.report import _runs_needed  # noqa: E402
from shamrun.stats import interval  # noqa: E402

RUNS = 1000


def rate(job):
    i, side, seed, n = job
    names, make, fns, opts = pl.PAIRS[i][:2], pl.PAIRS[i][2], pl.PAIRS[i][3:5], pl.PAIRS[i][5]
    r = shamrun.audit(lambda d: {"p": float(fns[side](d))}, make(seed=seed), "y", claim="p < 0.05", n=n, **opts)
    return dict(pair=i, side=side, seed=seed, name=names[side], findings=r.findings, runs=len(r.usable), failed=r.failed,
                rate=r.rate, ci=r.ci, verdict=r.verdict)


def design(job):
    """The same analysis audited with a careless null and with the right one."""
    name, make, fn, null, opts = job
    out = {}
    for label, o in (("permute", {}), (null, opts)):
        r = shamrun.audit(lambda d: {"p": float(fn(d))}, make(), "y", claim="p < 0.05", n=RUNS, **o)
        out[label] = dict(findings=r.findings, runs=RUNS, rate=r.rate, ci=r.ci, warnings=[w["code"] for w in r.warnings])
    return name, out


def p_uniform(seed):
    """Whole audits on fresh null data. Their p-values should fall below a level that often and no more."""
    rng = np.random.default_rng([7, seed])
    out = []
    for _ in range(125):
        df = pd.DataFrame({"x": rng.normal(size=30), "y": rng.normal(size=30)})
        s = shamrun.audit(lambda d: {"r": abs(float(np.corrcoef(d["x"], d["y"])[0, 1]))}, df, "y", metric="r", n=39)
        out.append(s.p)
    return out


def command(script, data, n, *extra):
    cmd = [sys.executable, "-m", "shamrun", "--data", str(data), "--target", "y", "-n", str(n), "--json", "--no-cache",
           *extra, "--", sys.executable, str(script), "{data}"]
    return json.loads(subprocess.run(cmd, capture_output=True, text=True, check=False).stdout)


def main():
    t0, ev = time.time(), {}
    with ProcessPoolExecutor(12) as pool:
        # One dataset gives one conditional rate, so sound pipelines are also checked on twenty more.
        pairs = [pool.submit(rate, (i, s, pl.PAIRS[i][2].__defaults__[-1], RUNS)) for i in range(len(pl.PAIRS)) for s in (0, 1)]
        extra = [pool.submit(rate, (i, s, 100 + k, 100)) for i in range(len(pl.PAIRS)) for s in (0, 1) for k in range(20)]
        wrong = [pool.submit(design, j) for j in (
            ("patients", pl.patients, pl.reading_level, "cluster", {"null": "cluster", "cluster": "patient"}),
            ("series", pl.walks, pl.correlate, "shift", {"null": "shift"}))]
        uni = [pool.submit(p_uniform, k) for k in range(8)]
        ev["pipelines"] = [f.result() for f in pairs]
        many = [f.result() for f in extra]
        ev["datasets"] = [dict(pair=i, side=s, name=pl.PAIRS[i][s], datasets=20, runs=2000,
                               rate=sum(m["findings"] for m in many if (m["pair"], m["side"]) == (i, s)) / 2000)
                          for i in range(len(pl.PAIRS)) for s in (0, 1)]
        ev["designs"] = dict(f.result() for f in wrong)
        ps = np.array([p for f in uni for p in f.result()])
    ev["p_calibration"] = [dict(level=a, share=float((ps <= a + 1e-12).mean()), se=float(np.sqrt(a * (1 - a) / len(ps))),
                                audits=len(ps)) for a in (0.05, 0.1, 0.25, 0.5)]

    from scipy.stats import binom
    ks = np.arange(51)
    bounds = np.array([interval(int(k), 50) for k in ks])
    grid = np.linspace(0.001, 0.999, 999)
    ev["coverage_n50"] = float(min(binom.pmf(ks, 50, p)[(bounds[:, 0] <= p) & (p <= bounds[:, 1])].sum() for p in grid))
    ev["zero_findings"] = [dict(runs=n, upper=interval(0, n)[1]) for n in (5, 10, 20, 30, 50, _runs_needed(0.05), 100, 200)]
    ev["runs_needed_05"] = _runs_needed(0.05)

    demo = ROOT / "src/shamrun/demo"
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "noise.csv"
        noise(data)
        ev["demo"] = {}
        for name in ("leaky", "fixed"):
            r = command(demo / f"{name}.py", data, 40, "--claim", "accuracy >= 0.7", "--metric", "accuracy")
            ev["demo"][name] = dict(real=r["real"]["metric"], shams=[s["metric"] for s in r["shams"]], findings=r["false_findings"],
                                    runs=r["completed"], ci=r["ci95"], p=r["p_value"], verdict=r["verdict"])

        text = subprocess.run([sys.executable, "-m", "shamrun", "--data", "noise.csv", "--target", "y", "-n", "40", "--no-cache", "--claim",
                               "accuracy >= 0.7", "--metric", "accuracy", "--", sys.executable, str(demo / "leaky.py"), "{data}"],
                              capture_output=True, text=True, cwd=tmp, check=False).stdout
        ev["demo"]["text"] = ('$ shamrun -n 40 --data noise.csv --target y --claim "accuracy >= 0.7" \\\n          --metric accuracy '
                              "-- python leaky.py {data}\n\n" + text.strip())

        # Real measurements with a real signal. Wisconsin breast cancer data, CC BY 4.0, shipped with scikit-learn.
        from sklearn.datasets import load_breast_cancer
        bc = load_breast_cancer(as_frame=True).frame.rename(columns={"target": "y"})

        def nearest(d):
            X, y, tr, te = pl._split(d)
            X = (X - X[tr].mean(0)) / X[tr].std(0)
            keep = pl._strongest(X[tr], y[tr], 5)
            a, b = (X[tr][y[tr] == c][:, keep].mean(0) for c in (1, 0))
            right = (((X[te][:, keep] - a) ** 2).sum(1) < ((X[te][:, keep] - b) ** 2).sum(1)) == (y[te] == 1)
            return {"accuracy": float(right.mean())}
        r = shamrun.audit(nearest, bc, "y", metric="accuracy", claim="accuracy >= 0.7", n=999)
        ev["real_signal"] = dict(rows=len(bc), real=r.real.metric, shams=[x.metric for x in r.usable], findings=r.findings,
                                 runs=999, ci=r.ci, p=r.p)

        # Cost of the tool itself. The audited program does nothing, so what remains is shamrun.
        idle = Path(tmp) / "idle.py"
        idle.write_text("print('{\"hit\": false}')")
        bare, tool = [], []
        for _ in range(5):
            t = time.perf_counter()
            for _ in range(10):
                subprocess.run([sys.executable, str(idle), str(data)], capture_output=True, check=True)
            bare.append(time.perf_counter() - t)
            t = time.perf_counter()
            shamrun.audit_command([sys.executable, str(idle), "{data}"], data, "y", claim="hit", n=9, workers=1, cache=None)
            tool.append(time.perf_counter() - t)
        ev["overhead"] = dict(bare=statistics.median(bare) / 10, tool=statistics.median(tool) / 10, rows=80, columns=1001,
                              per_run=(statistics.median(tool) - statistics.median(bare)) / 10)
    ev["versions"] = {"shamrun": shamrun.__version__, "python": platform.python_version(), "numpy": np.__version__,
                      "system": platform.system()}
    ev["seconds"] = round(time.time() - t0, 1)
    (ROOT / "docs/evidence.json").write_text(json.dumps(ev, indent=1), "utf-8")
    for r in ev["pipelines"]:
        print(f"{r['name']:<46}{r['rate']:.3f}  {r['ci'][0]:.3f} {r['ci'][1]:.3f} {r['verdict']}")
    for r in ev["datasets"]:
        print(f"20 datasets  {r['name']:<46}{r['rate']:.3f}")
    for k in ("designs", "p_calibration", "coverage_n50", "zero_findings", "overhead", "versions", "seconds"):
        print(k, json.dumps(ev[k])[:700])
    for k, v in [("leaky", ev["demo"]["leaky"]), ("fixed", ev["demo"]["fixed"]), ("breast cancer", ev["real_signal"])]:
        print(k, v["real"], v["findings"], v["runs"], v["ci"], v["p"], min(v["shams"]), max(v["shams"]))


if __name__ == "__main__":
    main()
