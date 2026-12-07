"""Execution configurations, approval disclosure and canonical hashing (Security.md §5).

Clients choose a task from a fixed enum and resource limits; the server builds
the actual command. An approval is bound to the exact configuration *and* the
isolation that was disclosed when it was approved.
"""

import hashlib
import json
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from observatory_agent import AGENT_SCRIPT
from observatory_api.runtime.capabilities import Enforcement, IsolationCapabilities


class Task(StrEnum):
    ENVIRONMENT_PROBE = "environment_probe"


class NetworkPolicy(StrEnum):
    BLOCKED = "blocked"
    UNRESTRICTED = "unrestricted"


TASK_DESCRIPTIONS = {
    Task.ENVIRONMENT_PROBE: (
        "Start the selected interpreter with the Neural Observatory agent and report the Python"
        " version and installed ML framework versions from package metadata. Project modules are"
        " not imported. Starting the interpreter runs its site initialisation (.pth files,"
        " sitecustomize), which can execute code installed in that environment."
    ),
}


class ExecutionRequest(BaseModel):
    """What the client asks to run."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    task: Task
    interpreter: Annotated[str, Field(min_length=1, max_length=4096)]
    working_dir: Annotated[str, Field(max_length=4096)] = "."
    """Relative to the project root."""
    timeout_seconds: Annotated[int, Field(ge=1, le=3600)] = 120
    memory_mb: Annotated[int, Field(ge=256, le=262_144)] = 4096
    max_processes: Annotated[int, Field(ge=4, le=256)] = 16
    """At least 4: Windows venv launchers start the base interpreter as a child."""
    network: NetworkPolicy = NetworkPolicy.BLOCKED

    @field_validator("working_dir")
    @classmethod
    def _relative(cls, value: str) -> str:
        path = PurePosixPath(value.replace("\\", "/"))
        if path.is_absolute() or ".." in path.parts or (value[1:2] == ":"):
            raise ValueError("working_dir must be relative to the project root")
        return path.as_posix()


class ExecutionConfig(BaseModel):
    """The resolved, server-built configuration that an approval covers."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    project_id: str
    project_root: str
    task: Task
    interpreter: str
    """Absolute, resolved interpreter path."""
    working_dir: str
    """Absolute, resolved working directory inside the project root."""
    command: list[str]
    timeout_seconds: int
    memory_mb: int
    max_processes: int
    network: NetworkPolicy
    isolation: IsolationCapabilities

    def config_hash(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class Disclosure(BaseModel):
    """Everything Security.md §5 requires the user to see before approving."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    config: ExecutionConfig
    config_hash: str
    task_description: str
    command_line: str
    environment_variables: list[str]
    files_accessed: str
    network: str
    limits: dict[str, str]
    telemetry_collected: str
    isolation_summary: str
    warnings: list[str]


class ConfigError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def resolve_config(
    request: ExecutionRequest,
    project_id: str,
    project_root: str,
    isolation: IsolationCapabilities,
) -> ExecutionConfig:
    root = Path(project_root).resolve(strict=True)
    interpreter_path = Path(request.interpreter)
    if not interpreter_path.is_absolute():
        raise ConfigError("invalid_interpreter", "interpreter must be an absolute path")
    try:
        interpreter = interpreter_path.resolve(strict=True)
    except OSError as exc:
        raise ConfigError("invalid_interpreter", "interpreter does not exist") from exc
    if not interpreter.is_file():
        raise ConfigError("invalid_interpreter", "interpreter is not a file")
    # A POSIX venv's python is a symlink out of the project; keep the path the user chose
    # (the venv entry point) for execution and disclose the resolved target separately.
    working = (root / request.working_dir).resolve()
    if not working.is_relative_to(root) or not working.is_dir():
        raise ConfigError("invalid_working_dir", "working_dir must be a directory inside the root")
    if (
        request.network is NetworkPolicy.BLOCKED
        and isolation.network_block is not Enforcement.ENFORCED
    ):
        raise ConfigError(
            "network_block_unavailable",
            "this machine cannot block network access for runs; request network='unrestricted'"
            " to acknowledge that the code will have network access",
        )
    command = [
        str(interpreter_path),
        "-I",
        "-X",
        "utf8",
        str(AGENT_SCRIPT),
        "--task",
        request.task.value,
        "--events-file",
        "{events_file}",
    ]
    return ExecutionConfig(
        project_id=project_id,
        project_root=str(root),
        task=request.task,
        interpreter=str(interpreter_path),
        working_dir=str(working),
        command=command,
        timeout_seconds=request.timeout_seconds,
        memory_mb=request.memory_mb,
        max_processes=request.max_processes,
        network=request.network,
        isolation=isolation,
    )


def build_disclosure(config: ExecutionConfig, env_names: list[str]) -> Disclosure:
    resolved = str(Path(config.interpreter).resolve())
    warnings = [config.isolation.summary]
    if config.network is NetworkPolicy.UNRESTRICTED:
        warnings.append("Network access is NOT blocked for this run.")
    if resolved != config.interpreter:
        warnings.append(f"The interpreter path resolves to {resolved}.")
    for name, value in config.isolation.model_dump().items():
        if value == Enforcement.NOT_ENFORCED:
            warnings.append(f"Not enforced on this machine: {name.replace('_', ' ')}.")
    return Disclosure(
        config=config,
        config_hash=config.config_hash(),
        task_description=TASK_DESCRIPTIONS[config.task],
        command_line=" ".join(config.command),
        environment_variables=env_names,
        files_accessed=(
            "The interpreter can read and write anything your user account can. The agent"
            " itself reads only installed package metadata and writes to a temporary run folder."
        ),
        network=config.network.value,
        limits={
            "timeout": f"{config.timeout_seconds} s",
            "memory": f"{config.memory_mb} MiB"
            + ("" if config.isolation.memory_limit == Enforcement.ENFORCED else " (not enforced)"),
            "processes": str(config.max_processes)
            + (
                ""
                if config.isolation.process_count_limit == Enforcement.ENFORCED
                else " (not enforced)"
            ),
            "gpu": "not requested",
        },
        telemetry_collected=(
            "Interpreter path, Python version and installed framework versions. Bounded stdout"
            " and stderr tails are kept with the run."
        ),
        isolation_summary=config.isolation.summary,
        warnings=warnings,
    )
