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
import importlib.util
import json
import os
import platform
import runpy
import sys
from importlib import metadata

AGENT_VERSION = "0.3.0"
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
        """Never raises: telemetry must not break the code it observes."""
        try:
            line = json.dumps({"type": message_type, "payload": payload}, allow_nan=False)
            self._file.write(line + "\n")
            self._file.flush()
        except (TypeError, ValueError, OSError):
            pass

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


TASKS = ("environment_probe", "structural_inspection", "training_run", "generation_trace")


def structural_inspection(args: argparse.Namespace) -> None:
    """Run the adapter's capture script. This imports and runs project code."""
    spec = importlib.util.spec_from_file_location("observatory_capture", args.capture_script)
    if spec is None or spec.loader is None:
        raise RuntimeError("capture script could not be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.run(json.loads(args.recipe), args.capture_file)


def script_run(args: argparse.Namespace, channel: Channel) -> int:
    """Run a project script as ``__main__`` with the adapter's observer installed.

    Used by ``training_run`` and ``generation_trace``. The script's own exit code is
    returned. Stopping at the approved limit is a clean exit (0) reported through
    the observer's summary.
    """
    recipe = json.loads(args.recipe)
    spec = importlib.util.spec_from_file_location("observatory_observer", args.telemetry_script)
    if spec is None or spec.loader is None:
        raise RuntimeError("telemetry script could not be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    script = os.path.join(recipe["project_root"], *recipe["script_path"].split("/"))
    # ``python -I`` leaves the project off sys.path; add only the approved import root.
    sys.path.insert(0, recipe["import_root"])
    sys.argv = [script, *recipe["arguments"]]
    exit_code = 0

    def train() -> None:
        nonlocal exit_code
        try:
            runpy.run_path(script, run_name="__main__")
        except SystemExit as exc:
            code = exc.code
            exit_code = code if isinstance(code, int) else (0 if code is None else 1)
            if code is not None and not isinstance(code, int):
                sys.stderr.write(f"{code}\n")

    if args.task == "generation_trace":
        module.run(recipe, channel.send, train, args.artifact_file)
    else:
        module.run(recipe, channel.send, train)
    return exit_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="observatory-agent")
    parser.add_argument("--task", required=True, choices=TASKS)
    parser.add_argument("--events-file", required=True)
    parser.add_argument("--capture-script")
    parser.add_argument("--capture-file")
    parser.add_argument("--recipe")
    parser.add_argument("--telemetry-script")
    parser.add_argument("--artifact-file")
    args = parser.parse_args(argv)
    inspecting = args.task == "structural_inspection"
    if inspecting and not (args.capture_script and args.capture_file and args.recipe):
        parser.error("structural_inspection needs --capture-script, --capture-file and --recipe")
    if args.task == "training_run" and not (args.telemetry_script and args.recipe):
        parser.error("training_run needs --telemetry-script and --recipe")
    if args.task == "generation_trace" and not (
        args.telemetry_script and args.recipe and args.artifact_file
    ):
        parser.error("generation_trace needs --telemetry-script, --recipe and --artifact-file")
    channel = Channel(args.events_file)
    try:
        channel.send("environment", probe_environment())
        if inspecting:
            structural_inspection(args)
        if args.task in ("training_run", "generation_trace"):
            return script_run(args, channel)
    finally:
        channel.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
