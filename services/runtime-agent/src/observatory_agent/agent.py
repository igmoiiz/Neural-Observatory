"""Neural Observatory runtime agent (ADR 0005).

Runs inside the target project's own interpreter, launched by file path with
``python -I``. Standard library only; compatible with Python 3.9+. It never
installs anything.

The agent is untrusted from the supervisor's point of view: it writes plain
``{"type": ..., "payload": ...}`` JSON lines to ``--events-file`` and the
supervisor validates them and stamps the event envelope (IDs, sequence,
timestamps). stdout/stderr are left for project code and are only logged.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from importlib import metadata

AGENT_VERSION = "0.1.0"
PROBED_DISTRIBUTIONS = (
    "torch",
    "transformers",
    "numpy",
    "safetensors",
    "accelerate",
    "tensorflow",
    "jax",
    "onnx",
)


class Channel:
    def __init__(self, path: str) -> None:
        self._file = open(path, "a", encoding="utf-8")  # noqa: SIM115

    def send(self, message_type: str, payload: dict) -> None:
        self._file.write(json.dumps({"type": message_type, "payload": payload}) + "\n")
        self._file.flush()

    def close(self) -> None:
        self._file.close()


def probe_environment() -> dict:
    """Interpreter facts and installed framework versions, read from package
    metadata only: nothing is imported, so no project or framework code runs."""
    frameworks = {}
    for name in PROBED_DISTRIBUTIONS:
        try:
            frameworks[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    return {
        "interpreter": sys.executable,
        "python_version": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": sys.platform,
        "agent_version": AGENT_VERSION,
        "frameworks": frameworks,
    }


TASKS = {"environment_probe": lambda channel: channel.send("environment", probe_environment())}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="observatory-agent")
    parser.add_argument("--task", required=True, choices=sorted(TASKS))
    parser.add_argument("--events-file", required=True)
    args = parser.parse_args(argv)
    channel = Channel(args.events_file)
    try:
        TASKS[args.task](channel)
    finally:
        channel.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
