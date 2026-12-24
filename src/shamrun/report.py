"""What an audit found, for people and for machines."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

from .nulls import NULLS
from .stats import interval, p_value


@dataclass
class Run:
    """One execution. Seed 0 is the real data."""

    seed: int
    finding: bool | None = None
    metric: float | None = None
    error: str | None = None
    seconds: float = 0.0
    cost: float | None = None
    cached: bool = False


@dataclass
class Report:
    null: str
    target: list[str]
    claim: str | None
    real: Run
    shams: list[Run]
    requested: int
    max_rate: float = 0.05
    lower_is_better: bool = False
    has_metric: bool = False
    warnings: list[dict] = field(default_factory=list)
    stopped: str | None = None

    @property
    def usable(self) -> list[Run]:
        return [r for r in self.shams if r.error is None]

    @property
    def failed(self) -> int:
        return len(self.shams) - len(self.usable)

    @property
    def findings(self) -> int:
        return sum(bool(r.finding) for r in self.usable)

    @property
    def rate(self) -> float | None:
        return self.findings / len(self.usable) if self.claim and self.usable else None

    @property
    def ci(self) -> tuple[float, float] | None:
        return interval(self.findings, len(self.usable)) if self.claim and self.usable else None

    @property
    def p(self) -> float | None:
        if not self.has_metric or not self.usable or self.real.metric is None:
            return None
        return p_value(self.real.metric, [r.metric for r in self.usable], self.lower_is_better)

    @property
    def verdict(self) -> str:
        """'excess' when the rate is certainly above max_rate, 'ok' when certainly not, else 'undecided'."""
        if not self.usable:
            return "failed"
        if self.ci is None:
            return "ok" if self.p is not None and self.p <= 0.05 else "undecided"
        # Failed runs might have gone either way, so both bounds allow for the worst case.
        n = len(self.shams)
        if interval(self.findings, n)[0] > self.max_rate:
            return "excess"
        return "ok" if interval(self.findings + self.failed, n)[1] <= self.max_rate else "undecided"

    def to_dict(self) -> dict:
        ci = self.ci
        return {
            "verdict": self.verdict, "null": self.null, "hypothesis": NULLS[self.null], "target": self.target,
            "claim": self.claim, "requested": self.requested, "completed": len(self.shams), "failed": self.failed,
            "false_findings": self.findings if self.claim else None, "false_finding_rate": self.rate,
            "ci95": list(ci) if ci else None, "max_rate": self.max_rate, "p_value": self.p,
            "real": asdict(self.real), "shams": [asdict(r) for r in self.shams],
            "cost": sum(r.cost or 0 for r in [self.real, *self.shams] if not r.cached),
            "warnings": self.warnings, "stopped": self.stopped,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, allow_nan=False, default=str)

    def __str__(self) -> str:
        return render(self)


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def _histogram(report: Report, width: int = 40) -> list[str]:
    values = [r.metric for r in report.usable]
    lo, hi = min(values + [report.real.metric]), max(values + [report.real.metric])
    if hi == lo:
        return []
    bins, step = 9, (hi - lo) / 9
    counts = [0] * bins
    for v in values:
        counts[min(bins - 1, int((v - lo) / step))] += 1
    mark = min(bins - 1, int((report.real.metric - lo) / step))
    top = max(counts)
    return [f"  {lo + i * step:>9.4g}  {'#' * round(width * c / top):<{width}} {c:>4}{'  <- real data' * (i == mark)}"
            for i, c in enumerate(counts)]


def render(r: Report) -> str:
    n = len(r.usable)
    out = [f"shamrun  {n} sham runs, null '{r.null}'", f"  tests whether {NULLS[r.null]}", ""]
    if r.claim and r.real.finding is not None:
        out.append(f"Real data    {'finding' if r.real.finding else 'no finding'}   ({r.claim})")
    if r.rate is not None:
        lo, hi = r.ci
        out.append(f"Sham data    {r.findings} of {n} still claimed a finding, "
                   f"{_pct(r.rate)} (95% interval {_pct(lo)} to {_pct(hi)})")
    if r.p is not None:
        shams = sorted(x.metric for x in r.usable)
        out += ["", f"Real score {r.real.metric:.4g}, sham scores {shams[0]:.4g} to {shams[-1]:.4g}, "
                    f"median {shams[n // 2]:.4g}, p = {r.p:.4g}"]
        out += _histogram(r)
    out += ["", _say(r)]
    if r.failed:
        low, high = r.findings / len(r.shams), (r.findings + r.failed) / len(r.shams)
        first = next(x for x in r.shams if x.error)
        out.append(f"\n{r.failed} sham run{'s' * (r.failed > 1)} failed and were left out."
                   + (f" Had they finished, the rate would lie between {_pct(low)} and {_pct(high)}." if r.claim else "")
                   + f" The first said {first.error}")
    if r.stopped:
        out.append(f"\n{r.stopped}")
    out += [f"\nwarning [{w['code']}]  {w['text']}" for w in r.warnings]
    return "\n".join(out)


def _say(r: Report) -> str:
    if not r.usable:
        return "Every sham run failed, so there is nothing to report."
    if r.claim is None:
        if r.p is None:
            return ""
        return ("The real score stands apart from what this program gets with no signal." if r.p <= 0.05 else
                "This program scores about as well with no signal, so the real score is not evidence of one.")
    limit = _pct(r.max_rate)
    if r.verdict == "excess":
        s = f"This program finds things that are not there, more often than the {limit} you allowed."
        if r.real.finding:
            s += (" Its finding on the real data should not be trusted as it stands." if r.p is None or r.p > 0.05 else
                  " The real score still beats the shams, so judge the result by that p-value and not by the claim.")
        return s + (" The usual cause is a step that saw every row before the split, or many looks at the data "
                    "with only the best one reported.")
    if r.verdict == "ok":
        return f"The false finding rate is at most {limit}, as far as this null can tell."
    need = _runs_needed(r.max_rate)
    return (f"These runs cannot settle whether the rate is above or below {limit}. "
            + (f"With no false findings at all it would take {need} runs to show it is below."
               if r.findings + r.failed == 0 and len(r.shams) < need else "More runs would narrow the interval."))


def _runs_needed(rate: float) -> int:
    n = 1
    while interval(0, n)[1] > rate and n < 100_000:
        n = n + max(1, n // 200)
    while n > 1 and interval(0, n - 1)[1] <= rate:
        n -= 1
    return n
