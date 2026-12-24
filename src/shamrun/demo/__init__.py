"""`shamrun demo`, two scripts and a file of pure noise."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent


def noise(path: Path, rows: int = 80, columns: int = 1000, seed: int = 0) -> None:
    rng = np.random.default_rng(seed)
    X, y = rng.normal(size=(rows, columns)), rng.permutation(np.arange(rows) % 2)
    np.savetxt(path, np.column_stack([X, y]), delimiter=",", comments="", fmt=["%.4f"] * columns + ["%d"],
               header=",".join([*(f"f{i}" for i in range(columns)), "y"]))


def run(argv: list[str]) -> int:
    from ..audit import audit_command

    p = argparse.ArgumentParser(prog="shamrun demo", description="Audit a leaky script and its repair on pure noise.")
    p.add_argument("-n", type=int, default=40, help="sham runs for each script (default 40)")
    p.add_argument("--dir", default="shamrun-demo", help="folder for the demo files (default shamrun-demo)")
    args = p.parse_args(argv)
    folder = Path(args.dir)
    folder.mkdir(parents=True, exist_ok=True)
    data = folder / "noise.csv"
    noise(data)
    for name in ("leaky.py", "fixed.py"):
        script = folder / name
        script.write_text((HERE / name).read_text("utf-8"), "utf-8")
        print(f'$ shamrun -n {args.n} --data {data.as_posix()} --target y --claim "accuracy >= 0.7" --metric accuracy '
              f"-- python {script.as_posix()} {{data}}\n", flush=True)
        print(audit_command([sys.executable, str(script), "{data}"], data, "y", claim="accuracy >= 0.7",
                            metric="accuracy", n=args.n, workers=max(1, (os.cpu_count() or 2) - 2),
                            cache=folder / ".shamrun"), end="\n\n\n", flush=True)
    print(f"The data is noise, so every finding above is false. Both scripts are in {folder.as_posix()}, "
          "and what separates them is where the columns are picked.")
    return 0
