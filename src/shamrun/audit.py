"""Run something once on the real data and many times on shams."""
from __future__ import annotations

import functools
import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time as clock
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from . import __version__
from .decide import DecisionError, Rule, find_json, lookup, number
from .nulls import ShamError, advice, codes, draw
from .report import Report, Run
from .table import FrameTable, load


class Judge:
    """Decides what one output says. Output is a parsed object, or the raw result of a command."""

    def __init__(self, claim=None, metric=None, claim_regex=None, claim_exit=None, metric_regex=None, cost=None):
        if sum(x is not None for x in (claim, claim_regex, claim_exit)) > 1:
            raise ShamError("Give one claim, either a rule, a regular expression or an exit code.")
        if metric is not None and metric_regex is not None:
            raise ShamError("Give the metric as a JSON field or as a regular expression, not both.")
        if all(x is None for x in (claim, claim_regex, claim_exit, metric, metric_regex)):
            raise ShamError("Say what counts as a finding with --claim, or which score to compare with --metric.")
        self.claim = Rule(claim) if isinstance(claim, str) else claim
        self.metric, self.cost, self.claim_exit = metric, cost, claim_exit
        try:
            self.claim_regex = re.compile(claim_regex, re.M) if claim_regex is not None else None
            self.metric_regex = re.compile(metric_regex, re.M) if metric_regex is not None else None
        except re.error as e:
            raise ShamError(f"The regular expression is not valid, {e}.") from None
        self.label = (claim if isinstance(claim, str) else getattr(claim, "__name__", "claim") if claim is not None
                      else f"output matches {claim_regex}" if claim_regex is not None
                      else f"exit code {claim_exit}" if claim_exit is not None else None)
        self.has_metric = metric is not None or metric_regex is not None

    def read(self, run: Run, obj: Callable[[], Any], text: str = "", code: int = 0) -> None:
        try:
            if self.claim is not None:
                got = self.claim(obj())
                if not isinstance(got, (bool, np.bool_)):
                    raise DecisionError(f"the claim returned {got!r}, not true or false")
                run.finding = bool(got)
            elif self.claim_regex is not None:
                run.finding = self.claim_regex.search(text) is not None
            elif self.claim_exit is not None:
                run.finding = code == self.claim_exit
            if callable(self.metric):
                run.metric = number(self.metric(obj()), "metric")
            elif self.metric is not None:
                run.metric = number(lookup(obj(), self.metric), self.metric)
            elif self.metric_regex is not None:
                m = self.metric_regex.findall(text)
                if not m:
                    raise DecisionError("the metric pattern matched nothing")
                run.metric = float(m[-1][0] if isinstance(m[-1], tuple) else m[-1])
            if run.metric is not None and not math.isfinite(run.metric):
                raise DecisionError("the metric is infinite")
            if self.cost is not None:
                run.cost = number(lookup(obj(), self.cost), self.cost)
        except Exception as e:  # a claim written by the user may raise anything
            run.finding = run.metric = None
            run.error = f"{e}" if isinstance(e, (DecisionError, ShamError)) else f"{type(e).__name__} {e}"


class _Shams:
    """Builds the target of any seed on demand, so nothing big is held in memory."""

    def __init__(self, table, target, null, *, block=None, cluster=None, time=None, length=None, covariates=None):
        self.table, self.null = table, null
        self.names = [target] if isinstance(target, str) or not isinstance(target, (list, tuple)) else list(target)
        self.y = {t: table.get(t) for t in self.names}
        col = lambda c: None if c is None else table.get(c)  # noqa: E731
        self.options = dict(block=col(block), cluster=col(cluster), time=col(time), length=length,
                            covariates=[table.get(c) for c in covariates] if covariates else None)
        clash = set(self.names) & {block, cluster, time, *(covariates or ())}
        if clash:
            raise ShamError(f"'{clash.pop()}' cannot be the target and part of the design at once.")
        self.time = time

    def __call__(self, seed: int) -> dict[str, np.ndarray]:
        return draw(self.y, self.null, np.random.default_rng([20261224, seed]), **self.options)

    def warnings(self, n: int) -> list[dict]:
        self(1)  # refuses impossible requests before any advice is given
        out = advice({c: self.table.get(c) for c in dict.fromkeys(self.table.columns)
                      if self.table.columns.count(c) == 1}, self.names, self.null, self.time)
        look = min(n, 200 if len(self.table) <= 5000 else 3)  # long tables rarely run out of rearrangements
        real = [codes(v).tobytes() for v in self.y.values()]
        seen, same = set(), 0
        for s in range(1, look + 1):
            new = self(s)
            # Coded together with the original, so equal bytes mean equal columns.
            key = tuple(codes(np.concatenate([np.asarray(self.y[k], object), np.asarray(v, object)]))[len(v):].tobytes()
                        for k, v in new.items())
            seen.add(hashlib.sha256(b"".join(key)).digest())
            same += list(key) == real
        if same == look:
            raise ShamError("Every sham equals the original target, so this null cannot move anything here.")
        if same or len(seen) < 0.9 * look:
            out.append(dict(code="few", distinct=len(seen), text=(
                f"Only {len(seen)} of {look} shams differ from each other"
                + (f" and {same} equal the real data" if same else "")
                + ". The data allows few rearrangements under this null, so extra runs add little.")))
        return out


def _collect(one: Callable[[int], Run], n: int, workers: int, max_cost: float | None,
             tick: Callable[[int, int], None] | None) -> tuple[Run, list[Run], str | None]:
    real = one(0)
    if real.error:
        raise ShamError(f"The run on the real data did not give an answer. It said {real.error}")
    lock, spent, dearest, flying, done = threading.Lock(), 0.0, 0.0, 0, 0
    stopped: str | None = None

    def bill(run: Run) -> None:
        nonlocal spent, dearest
        if not run.cached:
            spent += run.cost or 0.0
        dearest = max(dearest, run.cost or 0.0)

    bill(real)

    def step(seed: int) -> Run | None:
        nonlocal flying, done, stopped
        with lock:
            if stopped:
                return None
            if max_cost is not None and spent + (flying + 1) * dearest > max_cost:
                stopped = f"Stopped before the cost could pass {max_cost:g}. {spent:g} was spent."
                return None
            flying += 1
        run = one(seed)
        with lock:
            flying -= 1
            done += 1
            bill(run)
            if max_cost is not None and run.cost is None and not run.cached:
                stopped = f"Stopped because sham run {seed} did not report its cost."
            if tick:
                tick(done, n)
        return run

    pool = ThreadPoolExecutor(max(1, workers))
    try:
        shams = [r for r in pool.map(step, range(1, n + 1)) if r is not None]
    except BaseException:
        stopped = "interrupted"
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    pool.shutdown()
    return real, shams, stopped


def audit(fn: Callable[[Any], Any], data, target, *, claim=None, metric=None, n: int = 50, null: str = "permute",
          block=None, cluster=None, time=None, length: int | None = None, covariates: Sequence | None = None,
          lower_is_better: bool = False, max_rate: float = 0.05, workers: int = 1) -> Report:
    """Call `fn` on a copy of `data` and on `n` shams of it.

    `claim` is a rule such as "p < 0.05" or a function of what `fn` returns. `metric` is a field name or a function.
    `data` is a pandas DataFrame. It is copied for every call and never changed.
    """
    _check(n, max_rate, workers)
    judge = Judge(claim=claim, metric=metric)
    table = FrameTable(data)
    shams = _Shams(table, target, null, block=block, cluster=cluster, time=time, length=length, covariates=covariates)
    warnings = shams.warnings(n)

    def one(seed: int) -> Run:
        run, start = Run(seed), clock.perf_counter()
        try:
            result = fn(table.replace(shams(seed) if seed else {}))
        except Exception as e:
            run.error = f"{type(e).__name__} {e}"
        else:
            judge.read(run, lambda: result)
        run.seconds = clock.perf_counter() - start
        return run

    real, runs, stopped = _collect(one, n, workers, None, None)
    return Report(null, shams.names, judge.label, real, runs, n, max_rate, lower_is_better, judge.has_metric,
                  warnings, stopped)


def sham(**options) -> Callable:
    """Decorator that leaves the function as it is and adds `.audit(data)`."""
    def wrap(fn):
        @functools.wraps(fn)
        def call(*args, **kwargs):
            return fn(*args, **kwargs)

        call.audit = lambda data, **more: audit(fn, data, **{**options, **more})
        return call
    return wrap


def _check(n: int, max_rate: float, workers: int) -> None:
    if n < 1:
        raise ShamError("At least one sham run is needed.")
    if not 0 < max_rate < 1:
        raise ShamError("The maximum rate must lie between 0 and 1.")
    if workers < 1:
        raise ShamError("At least one worker is needed.")


def _kill(p: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    else:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    p.kill()


def _execute(argv: list[str], timeout: float | None) -> dict:
    own_group = {} if os.name == "nt" else {"start_new_session": True}
    start = clock.perf_counter()
    p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **own_group)
    late = False
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        late = True
        _kill(p)
        out, err = p.communicate()
    except BaseException:
        _kill(p)
        raise
    return dict(stdout=out.decode("utf-8", "replace"), stderr=err.decode("utf-8", "replace")[-4000:],
                code=p.returncode, late=late, seconds=clock.perf_counter() - start)


def audit_command(command: Sequence[str], data: str | Path, target, *, claim=None, metric=None, claim_regex=None,
                  claim_exit=None, metric_regex=None, cost=None, n: int = 50, null: str = "permute", block=None,
                  cluster=None, time=None, length: int | None = None, covariates: Sequence[str] | None = None,
                  lower_is_better: bool = False, max_rate: float = 0.05, workers: int | None = None,
                  timeout: float | None = None, max_cost: float | None = None, sep: str | None = None,
                  cache: str | Path | None = ".shamrun", fresh: bool = False, tick=None) -> Report:
    """Run a command once on a copy of `data` and `n` times on shams. `{data}` in the command becomes the path."""
    workers = workers or min(8, max(1, (os.cpu_count() or 2) // 2))
    _check(n, max_rate, workers)
    judge = Judge(claim, metric, claim_regex, claim_exit, metric_regex, cost)
    command = list(command)
    if not any("{data}" in a for a in command):
        raise ShamError("The command never mentions {data}, so it would read the same file every time. "
                        "Put {data} where the file name goes.")
    if max_cost is not None and cost is None:
        raise ShamError("--max-cost needs --cost, the field of the output that holds what a run cost.")
    program = shutil.which(command[0])
    if program is None:
        raise ShamError(f"The program '{command[0]}' was not found.")
    data = Path(data)
    table = load(data, sep)
    shams = _Shams(table, target, null, block=block, cluster=cluster, time=time, length=length, covariates=covariates)
    warnings = shams.warnings(n)
    wants_out = any("{out}" in a for a in command)

    store = None
    if cache is not None:
        key = hashlib.sha256(json.dumps([__version__, command, shams.names, null, block, cluster, time, length,
                                         list(covariates or ()), table.sep if hasattr(table, "sep") else None,
                                         str(Path.cwd())]).encode())
        key.update(data.read_bytes())
        for token in command:
            if "{" not in token and Path(token).is_file():
                key.update(Path(token).read_bytes())
        store = Path(cache) / key.hexdigest()[:20]
        store.mkdir(parents=True, exist_ok=True)
        (Path(cache) / ".gitignore").write_text("*\n")

    allowed = {0, judge.claim_exit} if judge.claim_exit else {0, 1} if judge.claim_exit == 0 else {0}

    def one(seed: int) -> Run:
        saved = store / f"{seed}.json" if store else None
        got = None
        if saved and not fresh and saved.exists():
            try:
                got = json.loads(saved.read_text("utf-8"))
            except ValueError:
                got = None  # a write cut short by a crash
        if got is not None and got["code"] not in allowed:
            got = None  # a failure may have been a passing one, so it is tried again
        run = Run(seed, cached=got is not None)
        if got is None:
            # The folder name is random and the file keeps its name, so a program cannot tell a sham from the original.
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
                place, result = Path(folder) / data.name, Path(folder) / "result.json"
                table.write(place, shams(seed) if seed else {})
                argv = [program, *(a.replace("{data}", str(place)).replace("{out}", str(result)) for a in command[1:])]
                got = _execute(argv, timeout)
                if wants_out and result.exists():
                    got["out"] = result.read_text("utf-8", "replace")
            if saved and not got["late"]:
                part = saved.with_suffix(f".{os.getpid()}.part")
                part.write_text(json.dumps(got), "utf-8")
                part.replace(saved)
        run.seconds = got["seconds"]
        text = got.get("out", got["stdout"])
        crashed = "Traceback (most recent call last)" in got["stderr"] and got["code"] != 0
        if got["late"]:
            run.error = f"no answer within {timeout:g} seconds"
        elif crashed or got["code"] not in allowed:
            last = next((x for x in reversed(got["stderr"].strip().splitlines()) if x.strip()), "nothing on stderr")
            run.error = f"exit code {got['code']}, {last.strip()[:300]}"
        elif wants_out and "out" not in got:
            run.error = "the command wrote nothing to {out}"
        else:
            judge.read(run, lambda: find_json(text), text, got["code"])
        run.__dict__["_text"] = text
        return run

    real, runs, stopped = _collect(one, n, workers, max_cost, tick)
    usable = [r for r in runs if r.error is None]
    if len(usable) >= 3 and all(r.__dict__["_text"] == real.__dict__["_text"] for r in usable):
        warnings.append(dict(code="unmoved", text=(
            "Every sham run printed exactly what the real run printed. Check that the program reads the path given by "
            "{data} and not a file name written into the code.")))
    return Report(null, shams.names, judge.label, real, runs, n, max_rate, lower_is_better, judge.has_metric,
                  warnings, stopped)
