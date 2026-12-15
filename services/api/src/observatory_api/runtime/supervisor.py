"""Run supervisor: launches an approved configuration with limits and owns its events.

- One run at a time (ADR 0007 efficiency rule; keeps resource use predictable).
- The child gets a scrubbed environment and a private temp folder that is removed after.
- stdout/stderr are drained continuously into bounded tails (project output, untrusted).
- The agent writes ``{"type", "payload"}`` lines to a dedicated events file. The
  supervisor validates them and stamps every event envelope itself.
- ``run.stopped`` is always synthesized by the supervisor (completed/failed/timeout/...).
"""

import contextlib
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from event_schema import (
    EnvironmentInfo,
    GenerationStep,
    GenerationStepPayload,
    NodeActivation,
    NodeActivationPayload,
    RunStarted,
    RunStartedPayload,
    RunStopped,
    RunStoppedPayload,
    StopReason,
    TraceCompleted,
    TraceCompletedPayload,
    TraceFailed,
    TraceFailedPayload,
    TrainingMetrics,
    TrainingMetricsPayload,
)
from no_ir import ArchitectureGraph
from observatory_api.errors import ApiError
from observatory_api.graph_store import save_graph
from observatory_api.orm import ExecutionApproval, ExecutionEvent, ExecutionRun
from observatory_api.runtime.artifacts import store_artifact
from observatory_api.runtime.capabilities import IsolationCapabilities
from observatory_api.runtime.config import ExecutionConfig, NetworkPolicy
from observatory_api.runtime.file_changes import diff_files, snapshot_files
from observatory_api.runtime.telemetry import GenerationSummary, ModelStructure, TelemetrySummary

log = logging.getLogger("observatory_api.runtime")

TAIL_BYTES = 64 * 1024
MAX_OUTPUT_BYTES = 32 * 1024 * 1024
MAX_EVENTS_BYTES = 512 * 1024 * 1024
"""Total agent output allowed per run; telemetry is rate-limited well below this."""
READ_CHUNK_BYTES = 4 * 1024 * 1024
MESSAGES_PER_SECOND = 40.0
MESSAGE_BURST = 200.0
RATE_LIMITED = frozenset({"training_step", "activation", "generation_step"})
"""Telemetry beyond the rate limit is dropped and counted, never fatal."""
PROGRESS_SECONDS = 2.0
MAX_EVENT_LINE_BYTES = 64 * 1024
MAX_CAPTURE_BYTES = 64 * 1024 * 1024
MAX_PROTOCOL_ERRORS = 20
POLL_SECONDS = 0.05
ACTIVE_RUN_STATES = ("starting", "running")
POSIX_LAUNCHER = Path(__file__).with_name("posix_launcher.py")
ISOLATION_FAILED_EXIT = 126

_WINDOWS_ENV_KEEP = (
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE",
    "OS",
)


class _RateLimit:
    """Token bucket: ``rate`` messages per second, bursts of up to ``burst``."""

    def __init__(self, rate: float, burst: float) -> None:
        self.rate, self.burst, self.tokens = rate, burst, burst
        self.at = time.monotonic()

    def take(self) -> bool:
        now = time.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self.at) * self.rate)
        self.at = now
        if self.tokens < 1:
            return False
        self.tokens -= 1
        return True


class RunError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class CaptureRejectedError(Exception):
    """The capture could not become a graph. ``code`` is stable, ``message`` is shown."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


CaptureHandler = Callable[[ExecutionConfig, str, bytes], ArchitectureGraph]
"""(config, run_id, raw capture) -> validated graph; raises CaptureRejectedError."""


def _read_capture(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise CaptureRejectedError("capture_missing", "the run produced no capture file")
    with path.open("rb") as fh:
        raw = fh.read(MAX_CAPTURE_BYTES + 1)
    if len(raw) > MAX_CAPTURE_BYTES:
        raise CaptureRejectedError("capture_too_large", "the capture exceeds the size limit")
    return raw


def scrubbed_environment(interpreter: str, run_dir: Path) -> dict[str, str]:
    """Allowlisted environment: no inherited secrets, tokens or PYTHON* variables."""
    home = run_dir / "home"
    tmp = run_dir / "tmp"
    home.mkdir(exist_ok=True)
    tmp.mkdir(exist_ok=True)
    interp_dir = str(Path(interpreter).parent)
    env = {
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "CUDA_VISIBLE_DEVICES": "-1",
        "HOME": str(home),
        "TMPDIR": str(tmp),
        "TEMP": str(tmp),
        "TMP": str(tmp),
    }
    if sys.platform == "win32":
        for key in _WINDOWS_ENV_KEEP:
            if key in os.environ:
                env[key] = os.environ[key]
        system32 = str(Path(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32"))
        env["PATH"] = os.pathsep.join([interp_dir, system32])
        env["USERPROFILE"] = str(home)
        env["APPDATA"] = str(home / "AppData" / "Roaming")
        env["LOCALAPPDATA"] = str(home / "AppData" / "Local")
    else:
        env["PATH"] = os.pathsep.join([interp_dir, "/usr/bin", "/bin"])
        env["LANG"] = "C.UTF-8"
    return env


@dataclass
class _Tail:
    data: bytearray = field(default_factory=bytearray)
    total: int = 0

    def add(self, chunk: bytes) -> None:
        self.total += len(chunk)
        self.data += chunk
        if len(self.data) > TAIL_BYTES:
            del self.data[: len(self.data) - TAIL_BYTES]

    def text(self) -> str:
        return self.data.decode("utf-8", errors="replace")


def _drain(stream, tail: _Tail) -> None:
    for chunk in iter(lambda: stream.read(8192), b""):
        tail.add(chunk)


class _Process:
    """Platform wrapper: start with limits, kill the whole tree, release resources."""

    def __init__(self, config: ExecutionConfig, argv: list[str], env: dict[str, str]) -> None:
        self.job = None
        common = dict(
            cwd=config.working_dir,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if sys.platform == "win32":
            from observatory_api.runtime import win_job

            self.job = win_job.JobObject(config.memory_mb * 1024 * 1024, config.max_processes)
            flags = win_job.CREATE_SUSPENDED | win_job.CREATE_NEW_PROCESS_GROUP
            flags |= win_job.CREATE_NO_WINDOW
            try:
                self.proc = subprocess.Popen(argv, creationflags=flags, **common)
                self.job.assign_and_resume(int(self.proc._handle))  # type: ignore[attr-defined]
            except BaseException:
                self.job.terminate()
                self.job.close()
                raise
        else:
            limits = {
                "block_network": config.network is NetworkPolicy.BLOCKED,
                "cpu_seconds": config.timeout_seconds + 5,
            }
            launcher = [sys.executable, "-I", str(POSIX_LAUNCHER), json.dumps(limits), "--"]
            self.proc = subprocess.Popen(launcher + argv, start_new_session=True, **common)

    def kill_tree(self) -> None:
        if self.job is not None:
            self.job.terminate()
        else:
            import signal

            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(self.proc.pid, signal.SIGKILL)

    def close(self) -> None:
        self.kill_tree()
        if self.job is not None:
            self.job.close()


class RunSupervisor:
    def __init__(
        self,
        factory: sessionmaker[Session],
        capabilities: Callable[[], IsolationCapabilities],
        capture_handler: CaptureHandler,
    ) -> None:
        self._capture_handler = capture_handler
        self._factory = factory
        self._capabilities = capabilities
        self._lock = threading.Lock()
        self._active: dict[str, threading.Event] = {}
        self._threads: dict[str, threading.Thread] = {}

    # ----------------------------------------------------------------- lifecycle

    def recover_interrupted(self) -> int:
        """Mark runs left active by a previous process as failed. Never kills by stored PID."""
        with self._factory() as session:
            result = session.execute(
                update(ExecutionRun)
                .where(ExecutionRun.status.in_(ACTIVE_RUN_STATES))
                .values(
                    status="failed",
                    finished_at=datetime.now(UTC),
                    error_code="interrupted",
                    error_message="the server stopped while the run was active; its process"
                    " tree was killed with the server's job/session if still alive",
                )
            )
            session.commit()
            return result.rowcount or 0

    def start(self, session: Session, run: ExecutionRun) -> None:
        if run.status != "created":
            raise RunError(409, "run_not_startable", f"run is {run.status}")
        approval = session.get(ExecutionApproval, run.approval_id)
        if approval is None:
            raise RunError(409, "approval_missing", "the run's approval no longer exists")
        config = ExecutionConfig.model_validate_json(approval.config)
        if config.config_hash() != approval.config_hash:
            raise RunError(409, "approval_tampered", "approval does not match its hash")
        current = self._capabilities()
        if not current.at_least(config.isolation):
            raise RunError(
                409,
                "isolation_weaker_than_approved",
                "this machine cannot currently enforce the isolation that was approved",
            )
        with self._lock:
            active = session.scalars(
                select(ExecutionRun.id).where(ExecutionRun.status.in_(ACTIVE_RUN_STATES))
            ).first()
            if active is not None or self._active:
                raise RunError(409, "run_already_active", "another run is active; stop it first")
            run.status = "starting"
            run.started_at = datetime.now(UTC)
            run.isolation = current.model_dump_json()
            session.commit()
            stop = threading.Event()
            self._active[run.id] = stop
            thread = threading.Thread(
                target=self._execute,
                args=(run.id, config, approval.id, stop),
                name=f"run-{run.id[:8]}",
                daemon=True,
            )
            self._threads[run.id] = thread
            thread.start()

    def stop(self, run_id: str) -> bool:
        with self._lock:
            flag = self._active.get(run_id)
        if flag is None:
            return False
        flag.set()
        return True

    def is_active(self, run_id: str) -> bool:
        with self._lock:
            return run_id in self._active

    def wait(self, run_id: str, timeout: float = 60.0) -> None:
        thread = self._threads.get(run_id)
        if thread is not None:
            thread.join(timeout)

    def shutdown(self) -> None:
        with self._lock:
            flags = list(self._active.values())
        for flag in flags:
            flag.set()
        for thread in list(self._threads.values()):
            thread.join(10)

    # ----------------------------------------------------------------- execution

    def _execute(
        self, run_id: str, config: ExecutionConfig, approval_id: str, stop: threading.Event
    ) -> None:
        run_dir = Path(tempfile.mkdtemp(prefix="no-run-"))
        events_file = run_dir / "events.jsonl"
        events_file.touch()
        capture_file = run_dir / "capture.json"
        artifact_file = run_dir / "artifact.json"
        paths = {
            "{events_file}": str(events_file),
            "{capture_file}": str(capture_file),
            "{artifact_file}": str(artifact_file),
        }
        argv = [paths.get(part, part) for part in config.command]
        sequence = 0
        stdout, stderr = _Tail(), _Tail()
        protocol_errors: list[str] = []
        reason, error_code, exit_code = StopReason.COMPLETED, None, None
        batch: list[ExecutionEvent] = []
        telemetry: dict[str, Any] = {"dropped_messages": 0}
        budget = _RateLimit(MESSAGES_PER_SECOND, MESSAGE_BURST)

        def emit(event) -> None:
            nonlocal sequence
            batch.append(
                ExecutionEvent(
                    run_id=run_id,
                    sequence=event.sequence,
                    event_id=str(event.event_id),
                    type=event.type,
                    timestamp=event.timestamp,
                    payload=event.model_dump_json(),
                )
            )
            sequence += 1

        def flush() -> None:
            """One commit per poll, not one per event."""
            if batch:
                with self._factory() as s:
                    s.add_all(batch)
                    s.commit()
                batch.clear()

        def envelope() -> dict:
            return dict(
                event_id=uuid4(),
                run_id=UUID(run_id),
                project_id=config.project_id,
                sequence=sequence,
                timestamp=datetime.now(UTC),
            )

        def on_environment(payload: dict) -> None:
            environment = EnvironmentInfo(
                interpreter=str(payload["interpreter"]),
                python_version=str(payload["python_version"]),
                frameworks={str(k): str(v) for k, v in dict(payload["frameworks"]).items()},
            )
            emit(
                RunStarted(
                    **envelope(),
                    payload=RunStartedPayload(
                        approval_id=approval_id,
                        command=argv,
                        working_dir=config.working_dir,
                        environment=environment,
                    ),
                )
            )

        def on_training_step(payload: dict) -> None:
            emit(
                TrainingMetrics(
                    **envelope(), payload=TrainingMetricsPayload.model_validate(payload)
                )
            )

        def on_activation(payload: dict) -> None:
            emit(
                NodeActivation(**envelope(), payload=NodeActivationPayload.model_validate(payload))
            )

        def on_structure(payload: dict) -> None:
            if "model_structure" in telemetry:
                raise ValueError("model_structure sent twice")
            telemetry["model_structure"] = ModelStructure.model_validate(payload).model_dump()

        def on_summary(payload: dict) -> None:
            telemetry["summary"] = TelemetrySummary.model_validate(payload).model_dump()

        def on_generation_step(payload: dict) -> None:
            emit(
                GenerationStep(**envelope(), payload=GenerationStepPayload.model_validate(payload))
            )

        def on_generation_summary(payload: dict) -> None:
            telemetry["summary"] = GenerationSummary.model_validate(payload).model_dump()

        handlers: dict[str, Callable[[dict], None]] = {"environment": on_environment}
        if config.training is not None:
            handlers |= {
                "training_step": on_training_step,
                "activation": on_activation,
                "model_structure": on_structure,
                "telemetry_summary": on_summary,
            }
        if config.generation is not None:
            handlers |= {
                "generation_step": on_generation_step,
                "generation_summary": on_generation_summary,
            }

        def handle_message(line: bytes) -> None:
            if len(line) > MAX_EVENT_LINE_BYTES:
                protocol_errors.append("oversized message")
                return
            try:
                message = json.loads(line)
                if not isinstance(message, dict) or message.get("type") not in handlers:
                    kind = message.get("type") if isinstance(message, dict) else None
                    raise ValueError(f"unsupported message type {kind!r}")
                if message["type"] in RATE_LIMITED and not budget.take():
                    telemetry["dropped_messages"] += 1
                    return
                handlers[message["type"]](message.get("payload") or {})
            except (ValueError, KeyError, TypeError, ValidationError) as exc:
                protocol_errors.append(f"{type(exc).__name__}: {str(exc)[:200]}")

        def store_capture() -> None:
            """Normalize the capture server-side and store the graph, then report it."""
            graph = self._capture_handler(config, run_id, _read_capture(capture_file))
            with self._factory() as s:
                record = save_graph(s, config.project_id, graph)
            self._set(run_id, graph_record_id=record.id)
            emit(
                TraceCompleted(
                    **envelope(),
                    payload=TraceCompletedPayload(
                        graph_id=graph.id,
                        is_complete=graph.is_complete,
                        limitation_count=len(graph.limitations),
                    ),
                )
            )

        proc = None
        failure_message: str | None = None
        before = snapshot_files(config.project_root) if config.script_run is not None else None
        try:
            env = scrubbed_environment(config.interpreter, run_dir)
            if config.script_run is not None and config.script_run.allow_gpu:
                del env["CUDA_VISIBLE_DEVICES"]
            proc = _Process(config, argv, env)
            self._set(run_id, status="running")
            drains = [
                threading.Thread(target=_drain, args=(proc.proc.stdout, stdout), daemon=True),
                threading.Thread(target=_drain, args=(proc.proc.stderr, stderr), daemon=True),
            ]
            for t in drains:
                t.start()
            deadline = time.monotonic() + config.timeout_seconds
            offset, pending, events_bytes = 0, b"", 0
            next_progress = time.monotonic() + PROGRESS_SECONDS
            while True:
                exited = proc.proc.poll() is not None
                with events_file.open("rb") as fh:
                    fh.seek(offset)
                    chunk = fh.read(READ_CHUNK_BYTES)
                offset += len(chunk)
                events_bytes += len(chunk)
                pending += chunk
                *lines, pending = pending.split(b"\n")
                for line in lines:
                    if line.strip():
                        handle_message(line)
                flush()
                if time.monotonic() >= next_progress:
                    # Live output for long runs; the final values are written at the end.
                    self._set(run_id, stdout_tail=stdout.text(), stderr_tail=stderr.text())
                    next_progress = time.monotonic() + PROGRESS_SECONDS
                if (
                    events_bytes > MAX_EVENTS_BYTES
                    or stdout.total + stderr.total > MAX_OUTPUT_BYTES
                ):
                    reason, error_code = StopReason.RESOURCE_LIMIT, "output_limit"
                elif len(protocol_errors) > MAX_PROTOCOL_ERRORS:
                    reason, error_code = StopReason.FAILED, "protocol_violation"
                elif stop.is_set():
                    reason = StopReason.CANCELLED
                elif time.monotonic() > deadline:
                    reason, error_code = StopReason.TIMEOUT, "timeout"
                elif not exited or chunk:
                    if not chunk:
                        time.sleep(POLL_SECONDS)
                    continue
                break
            proc.kill_tree()
            exit_code = proc.proc.wait(timeout=30)
            for t in drains:
                t.join(5)
            if reason is StopReason.COMPLETED and exit_code != 0:
                reason = StopReason.FAILED
                error_code = (
                    "isolation_setup_failed"
                    if exit_code == ISOLATION_FAILED_EXIT and sys.platform != "win32"
                    else "nonzero_exit"
                )
            if reason is StopReason.COMPLETED and config.recipe is not None:
                try:
                    store_capture()
                except (CaptureRejectedError, ApiError) as exc:
                    reason, error_code = StopReason.FAILED, exc.code
                    failure_message = exc.message[:1000]
                    emit(
                        TraceFailed(
                            **envelope(),
                            payload=TraceFailedPayload(
                                error_code=exc.code, message=failure_message
                            ),
                        )
                    )
        except Exception as exc:
            log.exception("run %s failed to execute", run_id)
            reason, error_code = StopReason.FAILED, f"launch_failed:{type(exc).__name__}"
        finally:
            if proc is not None:
                proc.close()
            if config.generation is not None:
                try:
                    store_artifact(self._factory, run_id, "attention", artifact_file)
                except (OSError, ValueError, ValidationError):
                    log.exception("run %s: attention maps could not be stored", run_id)
                    telemetry["attention_error"] = "the attention maps could not be read"
            if before is not None:
                try:
                    telemetry["files_changed"] = diff_files(before, config.project_root)
                except OSError:
                    log.exception("run %s: could not list changed files", run_id)
            message = failure_message or "; ".join(protocol_errors[:5]) or None
            try:
                emit(
                    RunStopped(
                        **envelope(),
                        payload=RunStoppedPayload(
                            reason=reason, exit_code=exit_code, message=message
                        ),
                    )
                )
                flush()
            finally:
                status = {
                    StopReason.COMPLETED: "succeeded",
                    StopReason.CANCELLED: "cancelled",
                    StopReason.TIMEOUT: "timeout",
                }.get(reason, "failed")
                self._set(
                    run_id,
                    status=status,
                    finished_at=datetime.now(UTC),
                    exit_code=exit_code,
                    stop_reason=reason.value,
                    error_code=error_code,
                    error_message=message,
                    stdout_tail=stdout.text(),
                    stderr_tail=stderr.text(),
                    telemetry=json.dumps(telemetry) if config.script_run is not None else None,
                )
                shutil.rmtree(run_dir, ignore_errors=True)
                with self._lock:
                    self._active.pop(run_id, None)

    def _set(self, run_id: str, **values) -> None:
        with self._factory() as session:
            session.execute(update(ExecutionRun).where(ExecutionRun.id == run_id).values(**values))
            session.commit()
