"""What isolation this machine can actually enforce (Security.md §5 and §6, ADR 0001).

Probed once per process with the platform's own trusted interpreter; never by
launching a project's interpreter.
"""

import functools
import subprocess
import sys
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class Enforcement(StrEnum):
    ENFORCED = "enforced"
    NOT_ENFORCED = "not_enforced"


class IsolationCapabilities(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    platform: str
    process_separation: Enforcement
    timeout: Enforcement
    kill_process_tree: Enforcement
    memory_limit: Enforcement
    process_count_limit: Enforcement
    network_block: Enforcement
    environment_scrubbing: Enforcement
    filesystem_restriction: Enforcement
    summary: str

    def at_least(self, other: "IsolationCapabilities") -> bool:
        """True if every protection enforced in ``other`` is enforced here too."""
        mine, theirs = self.model_dump(), other.model_dump()
        return all(
            mine[k] == Enforcement.ENFORCED for k, v in theirs.items() if v == Enforcement.ENFORCED
        )


_UNSHARE_PROBE = "import os; os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNET)"

E, N = Enforcement.ENFORCED, Enforcement.NOT_ENFORCED
SUMMARY = (
    "Limited isolation for trusted code only: the code runs as your user and can read your"
    " files. This is not a sandbox for untrusted repositories."
)


def _linux_network_block() -> bool:
    try:
        result = subprocess.run(  # trusted platform interpreter, fixed code
            [sys.executable, "-I", "-c", _UNSHARE_PROBE], capture_output=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


@functools.cache
def probe_capabilities() -> IsolationCapabilities:
    if sys.platform == "win32":
        return IsolationCapabilities(
            platform="windows",
            process_separation=E,
            timeout=E,
            kill_process_tree=E,
            memory_limit=E,
            process_count_limit=E,
            network_block=N,
            environment_scrubbing=E,
            filesystem_restriction=N,
            summary=SUMMARY,
        )
    network = E if sys.platform.startswith("linux") and _linux_network_block() else N
    return IsolationCapabilities(
        platform=sys.platform,
        process_separation=E,
        timeout=E,
        kill_process_tree=E,
        memory_limit=N,
        process_count_limit=N,
        network_block=network,
        environment_scrubbing=E,
        filesystem_restriction=N,
        summary=SUMMARY,
    )
