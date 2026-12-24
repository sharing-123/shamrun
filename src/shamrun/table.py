"""Read and rewrite a data file while touching nothing except the target.

CSV cells are kept as text. Going through floats would turn 1.10 into 1.1 and 007 into 7, and a pipeline can notice.
"""
from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

import numpy as np

from .nulls import ShamError


class CsvTable:
    def __init__(self, path: Path, sep: str | None = None):
        raw = path.read_bytes()
        self.bom = raw.startswith(b"\xef\xbb\xbf")
        try:
            text = raw.decode("utf-8-sig")
            self.encoding = "utf-8"
        except UnicodeDecodeError:
            text, self.encoding = raw.decode("latin-1"), "latin-1"
        self.newline = "\r\n" if "\r\n" in text[:100_000] else "\n"
        self.sep = sep or ("\t" if path.suffix.lower() in (".tsv", ".tab") else ",")
        limit = csv.field_size_limit()
        csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
        try:
            rows = [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=self.sep) if r]
        finally:
            csv.field_size_limit(limit)
        if not rows:
            raise ShamError(f"{path.name} is empty.")
        self.columns, self.rows = rows[0], rows[1:]
        for i, r in enumerate(self.rows, 2):
            if len(r) != len(self.columns):
                raise ShamError(f"Row {i} of {path.name} has {len(r)} fields and the header has {len(self.columns)}. "
                                f"If the separator is not '{self.sep}', pass --sep.")

    def __len__(self) -> int:
        return len(self.rows)

    def get(self, name: str) -> np.ndarray:
        i = locate(self.columns, name)
        out = np.empty(len(self.rows), dtype=object)
        out[:] = [r[i] for r in self.rows]
        return out

    def write(self, path: Path, new: dict[str, np.ndarray]) -> None:
        at = {locate(self.columns, k): v.tolist() for k, v in new.items()}
        with open(path, "w", encoding=self.encoding, newline="") as f:
            if self.bom:
                f.write("\ufeff")
            w = csv.writer(f, delimiter=self.sep, lineterminator=self.newline)
            w.writerow(self.columns)
            for i, row in enumerate(self.rows):
                if at:
                    row = row.copy()
                    for j, values in at.items():
                        row[j] = values[i]
                w.writerow(row)


class FrameTable:
    """A pandas DataFrame, from memory or from parquet."""

    def __init__(self, frame):
        self.frame = frame
        self.columns = list(frame.columns)

    def __len__(self) -> int:
        return len(self.frame)

    def get(self, name) -> np.ndarray:
        return self.frame.iloc[:, locate(self.columns, name)].to_numpy()

    def replace(self, new: dict):
        import pandas as pd

        out = self.frame.copy(deep=True)
        for k, v in new.items():
            i = locate(self.columns, k)
            old = self.frame.iloc[:, i]
            col = pd.Series(v, index=self.frame.index)
            try:
                kept = col.astype(old.dtype)
                if old.dtype.kind in "iu" and np.asarray(v).dtype.kind == "f" and np.nan_to_num(np.mod(v, 1)).any():
                    raise ValueError
                col = kept
            except (TypeError, ValueError):
                pass  # an integer target that became noise has to stay fractional
            out.isetitem(i, col)
        return out

    def write(self, path: Path, new: dict) -> None:
        self.replace(new).to_parquet(path)


def locate(columns: list, name) -> int:
    hits = [i for i, c in enumerate(columns) if c == name]
    if not hits:
        shown = ", ".join(map(str, columns[:12])) + (" ..." if len(columns) > 12 else "")
        raise ShamError(f"There is no column '{name}'. The columns are {shown}.")
    if len(hits) > 1:
        raise ShamError(f"{len(hits)} columns are called '{name}', so the choice is ambiguous.")
    return hits[0]


def load(path: Path, sep: str | None = None):
    if not path.is_file():
        raise ShamError(f"There is no file at {path}.")
    if path.suffix.lower() in (".parquet", ".pq"):
        try:
            import pandas as pd
        except ImportError:
            raise ShamError("Reading parquet needs pandas and pyarrow. Install shamrun[parquet].") from None
        return FrameTable(pd.read_parquet(path))
    if path.suffix.lower() in (".xlsx", ".xls", ".json", ".feather", ".gz", ".zip", ".pkl"):
        raise ShamError(f"{path.suffix} files are not supported. Convert the data to CSV or parquet first.")
    return CsvTable(path, sep)
