"""Rerun an analysis on data with the signal destroyed and count how often it still finds something."""
__version__ = "0.1.0"

from .audit import audit, audit_command, sham  # noqa: E402
from .nulls import ShamError  # noqa: E402
from .report import Report, Run  # noqa: E402

__all__ = ["audit", "audit_command", "sham", "Report", "Run", "ShamError"]
