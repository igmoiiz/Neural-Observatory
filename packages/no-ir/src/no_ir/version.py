"""NO-IR schema versioning and the compatibility rule.

A reader at version ``R`` can read a graph at version ``G`` when they share a
major version and ``G.minor <= R.minor``. Minor bumps are additive and optional
only; patch bumps never change the shape. Major bumps require a migration.
"""

import re

SCHEMA_VERSION = "0.1.0"

_SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def parse_version(version: str) -> tuple[int, int, int]:
    """Parse ``MAJOR.MINOR.PATCH``; raise ``ValueError`` on anything else."""
    match = _SEMVER.match(version)
    if match is None:
        raise ValueError(f"schema_version must be MAJOR.MINOR.PATCH, got {version!r}")
    major, minor, patch = (int(part) for part in match.groups())
    return major, minor, patch


def is_readable(graph_version: str, reader_version: str = SCHEMA_VERSION) -> bool:
    """Return whether a reader at ``reader_version`` can read ``graph_version``."""
    g_major, g_minor, _ = parse_version(graph_version)
    r_major, r_minor, _ = parse_version(reader_version)
    return g_major == r_major and g_minor <= r_minor
