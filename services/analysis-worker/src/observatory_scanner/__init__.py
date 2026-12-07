"""Safe repository scanning and static discovery. Never executes project code."""

from observatory_scanner.report import DiscoveryReport, ScanSummary, analyze_project
from observatory_scanner.scanner import (
    ExcludedPath,
    ExclusionReason,
    ScanLimits,
    ScanResult,
    scan_project,
)

__all__ = [
    "DiscoveryReport",
    "ExcludedPath",
    "ExclusionReason",
    "ScanLimits",
    "ScanResult",
    "ScanSummary",
    "analyze_project",
    "scan_project",
]
