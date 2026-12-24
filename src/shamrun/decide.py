"""Turn a program's output into a yes, a no, or a refusal to guess."""
from __future__ import annotations

import json
import math
import re
from typing import Any


class DecisionError(ValueError):
    """The output does not say whether there was a finding."""


_OPS = {
    ">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b,
    "<": lambda a, b: a < b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b,
}
_TERM = re.compile(r"^\s*(.+?)\s*(>=|<=|==|!=|>|<|\bcontains\b)\s*(.+?)\s*$", re.S)


def find_json(text: str) -> Any:
    """The whole text if it is JSON, otherwise the last line that is a JSON object."""
    try:
        return json.loads(text)
    except ValueError:
        pass
    for line in reversed(text.splitlines()):
        if line.lstrip().startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                continue
    raise DecisionError("no JSON object in the output")


def lookup(obj: Any, path: str) -> Any:
    if isinstance(obj, dict) and path in obj:
        return obj[path]
    for part in path.split("."):
        try:
            obj = obj[int(part)] if isinstance(obj, (list, tuple)) else obj[part]
        except (KeyError, IndexError, TypeError, ValueError):
            raise DecisionError(f"the output has no '{path}'") from None
    return obj


def number(value: Any, name: str) -> float:
    if isinstance(value, (str, bool, bytes)) or value is None:
        raise DecisionError(f"'{name}' is {value!r}, not a number")
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise DecisionError(f"'{name}' is not a number") from None
    if math.isnan(value):
        raise DecisionError(f"'{name}' is NaN")
    return value


class Rule:
    """`p < 0.05`, `auc >= 0.7 and n > 30`, `verdict == yes`, or a bare boolean field."""

    def __init__(self, text: str):
        self.text = text
        parts = re.split(r"\s+(and|or)\s+", text.strip())
        joins = set(parts[1::2])
        if len(joins) > 1:
            raise DecisionError("A claim may use 'and' or 'or', not both.")
        self._all = joins != {"or"}
        self._terms = [self._parse(t) for t in parts[::2]]

    def _parse(self, term: str) -> tuple[str, str | None, Any]:
        m = _TERM.match(term)
        if not m:
            if not term.strip() or re.search(r"[<>=!]|\b(and|or|contains)\s*$", term):
                raise DecisionError(f"Cannot read the claim '{self.text}'. Write it like \"p < 0.05\".")
            return term.strip(), None, None
        path, op, raw = m.groups()
        if raw[0] in "<>=!":
            raise DecisionError(f"Cannot read the claim '{self.text}'. Write it like \"p < 0.05\".")
        try:
            value = json.loads(raw)
        except ValueError:
            value = raw.strip("'")
        if op in (">", "<", ">=", "<=") and (isinstance(value, bool) or not isinstance(value, (int, float))):
            raise DecisionError(f"'{op}' needs a number, and '{raw}' is not one.")
        return path, op, value

    def _one(self, obj: Any, path: str, op: str | None, want: Any) -> bool:
        got = lookup(obj, path)
        if op is None:
            if not isinstance(got, bool) and type(got).__name__ not in ("bool_", "bool"):
                raise DecisionError(f"'{path}' is {got!r}, not true or false")
            return bool(got)
        if op == "contains":
            return str(want).casefold() in str(got).casefold()
        if isinstance(want, (int, float)) and not isinstance(want, bool):
            got = number(got, path)
        elif got is None:
            raise DecisionError(f"'{path}' is null")
        return bool(_OPS[op](got, want))

    def __call__(self, obj: Any) -> bool:
        answers = [self._one(obj, *t) for t in self._terms]
        return all(answers) if self._all else any(answers)
