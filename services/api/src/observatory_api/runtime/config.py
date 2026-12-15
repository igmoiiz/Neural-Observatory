"""Execution configurations, approval disclosure and canonical hashing (Security.md §5).

Clients choose a task from a fixed enum and resource limits; the server builds
the actual command. An approval is bound to the exact configuration *and* the
isolation that was disclosed when it was approved.
"""

import hashlib
import json
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from adapter_pytorch import CAPTURE_SCRIPT, GENERATION_SCRIPT, TELEMETRY_SCRIPT
from observatory_agent import AGENT_SCRIPT
from observatory_api.runtime.capabilities import Enforcement, IsolationCapabilities
from observatory_api.runtime.inspection import (
    InspectionTarget,
    Recipe,
    RecipeError,
    build_recipe,
)
from observatory_api.runtime.training import (
    GenerationRecipe,
    GenerationTarget,
    TrainingError,
    TrainingRecipe,
    TrainingTarget,
    build_training_recipe,
)
from observatory_scanner import DiscoveryReport


class Task(StrEnum):
    ENVIRONMENT_PROBE = "environment_probe"
    STRUCTURAL_INSPECTION = "structural_inspection"
    TRAINING_RUN = "training_run"
    GENERATION_TRACE = "generation_trace"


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
    Task.STRUCTURAL_INSPECTION: (
        "IMPORT AND RUN PROJECT CODE: start the selected interpreter, import the module that"
        " defines the model (running all top-level code in it and everything it imports),"
        " construct the model with the arguments shown, then run one forward pass on all-zero"
        " example inputs and trace it with torch.export (FX as fallback). Checkpoints are not"
        " loaded by Neural Observatory and tensor values are not recorded."
    ),
    Task.TRAINING_RUN: (
        "RUN THE PROJECT'S TRAINING SCRIPT: start the selected interpreter and run the script"
        " shown as __main__ with the arguments shown, with Neural Observatory's hooks installed"
        " to report training metrics and activation summaries. The script does whatever its code"
        " does: it may read datasets, load checkpoints and write checkpoints and logs, as your"
        " user. With a step limit it is stopped cleanly after that many optimizer steps. Stop and"
        " the time limit end it immediately, which can leave a file half written."
    ),
    Task.GENERATION_TRACE: (
        "RUN THE PROJECT'S GENERATION SCRIPT: start the selected interpreter and run the script"
        " shown as __main__ with the arguments shown, with Neural Observatory's hooks installed"
        " to record each call of the model, the tensors it returns (such as a KV cache), its"
        " top next-token probabilities and attention maps. The script does whatever its code"
        " does, including loading the checkpoints it names. With a call limit it is stopped"
        " cleanly after that many model calls."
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
    inspection: InspectionTarget | None = None
    """Required for, and only allowed with, ``structural_inspection``."""
    training: TrainingTarget | None = None
    """Required for, and only allowed with, ``training_run``."""
    generation: GenerationTarget | None = None
    """Required for, and only allowed with, ``generation_trace``."""

    @field_validator("working_dir")
    @classmethod
    def _relative(cls, value: str) -> str:
        path = PurePosixPath(value.replace("\\", "/"))
        if path.is_absolute() or ".." in path.parts or (value[1:2] == ":"):
            raise ValueError("working_dir must be relative to the project root")
        return path.as_posix()

    @model_validator(mode="after")
    def _inspection_matches_task(self) -> Self:
        if (self.task is Task.STRUCTURAL_INSPECTION) != (self.inspection is not None):
            raise ValueError("structural_inspection needs 'inspection'; other tasks forbid it")
        if (self.task is Task.TRAINING_RUN) != (self.training is not None):
            raise ValueError("training_run needs 'training'; other tasks forbid it")
        if (self.task is Task.GENERATION_TRACE) != (self.generation is not None):
            raise ValueError("generation_trace needs 'generation'; other tasks forbid it")
        return self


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
    recipe: Recipe | None = None
    training: TrainingRecipe | None = None
    generation: GenerationRecipe | None = None

    @property
    def script_run(self) -> TrainingRecipe | GenerationRecipe | None:
        """The observed project script, for training and generation runs."""
        return self.training or self.generation

    def config_hash(self) -> str:
        data = self.model_dump(mode="json")
        # Approvals stored before these optional fields existed must keep their hash.
        for optional in ("recipe", "training", "generation"):
            if data[optional] is None:
                del data[optional]
        canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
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
    report: DiscoveryReport | None = None,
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
    recipe = None
    if request.inspection is not None:
        if report is None:
            raise ConfigError("scan_required", "scan the project before inspecting a model")
        try:
            recipe = build_recipe(request.inspection, root, working, report)
        except RecipeError as exc:
            raise ConfigError(exc.code, str(exc)) from exc
        command += ["--capture-script", str(CAPTURE_SCRIPT), "--capture-file", "{capture_file}"]
        command += ["--recipe", recipe.model_dump_json()]
    training = None
    if request.training is not None:
        if report is None:
            raise ConfigError("scan_required", "scan the project before running training")
        try:
            training = build_training_recipe(request.training, root, working, report)
        except TrainingError as exc:
            raise ConfigError(exc.code, str(exc)) from exc
        command += ["--telemetry-script", str(TELEMETRY_SCRIPT)]
        command += ["--recipe", training.model_dump_json()]
    generation = None
    if request.generation is not None:
        if report is None:
            raise ConfigError("scan_required", "scan the project before running generation")
        try:
            generation = build_training_recipe(request.generation, root, working, report)
        except TrainingError as exc:
            raise ConfigError(exc.code, str(exc)) from exc
        command += [
            "--telemetry-script",
            str(GENERATION_SCRIPT),
            "--artifact-file",
            "{artifact_file}",
        ]
        command += ["--recipe", generation.model_dump_json()]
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
        recipe=recipe,
        training=training,
        generation=generation,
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
    files = (
        "The interpreter can read and write anything your user account can. The agent"
        " itself reads only installed package metadata and writes to a temporary run folder."
    )
    telemetry = (
        "Interpreter path, Python version and installed framework versions. Bounded stdout"
        " and stderr tails are kept with the run."
    )
    if config.recipe is not None:
        warnings.insert(1, "This run imports and executes the project's own code.")
        files += f" Project modules are imported from {config.recipe.import_root}."
        for source in config.recipe.config_sources:
            key = f" (key {source.key!r})" if source.key else ""
            files += f" Constructor arguments were read from {source.file}{key}."
        telemetry += (
            " Module names, classes and scalar settings, parameter and buffer names, shapes and"
            " dtypes, traced operations with their scalar arguments, and source line numbers."
            " No tensor values."
        )
    gpu = "hidden from CUDA (CUDA_VISIBLE_DEVICES=-1)"
    if config.generation is not None:
        g = config.generation
        warnings.insert(1, "This run executes the project's generation script.")
        if g.allow_gpu:
            gpu = "allowed; GPU memory is not limited by Neural Observatory"
        files += (
            f" The script {g.script_path} runs from {config.working_dir}; it may read"
            " checkpoints and other files, and any files it creates or changes in the project"
            " are listed after the run."
        )
        if g.vocab_file:
            files += f" Token labels are read from {g.vocab_file}."
        telemetry += (
            " Per model call: input shape and last input token ids, shapes and sizes of the"
            " tensors it returns (such as a KV cache), and the top next-token probabilities."
            f" Attention probabilities (batch item 0) for the first {g.attention_calls} calls."
        )
    if config.training is not None:
        t = config.training
        warnings.insert(1, "This run executes the project's training script.")
        if t.stop_after_steps is None:
            warnings.append(
                "No step limit: the run ends when the script ends or the time limit kills it."
            )
        if t.allow_gpu:
            gpu = "allowed; GPU memory is not limited by Neural Observatory"
        files += (
            f" The script {t.script_path} runs from {config.working_dir} and may create or change"
            " files there, such as checkpoints and logs. Files created, changed or deleted in the"
            " project are listed after the run."
        )
        telemetry += (
            " Per optimizer step (sampled to a few per second): the value .backward() was called"
            " on, learning rate, gradient norm and step time. Activation summaries (shape, dtype,"
            " min, max, mean, std, NaN and Inf counts) of the model's top two module levels, and"
            " its module paths, types and parameter shapes. No tensor values."
        )
    return Disclosure(
        config=config,
        config_hash=config.config_hash(),
        task_description=TASK_DESCRIPTIONS[config.task],
        command_line=" ".join(config.command),
        environment_variables=env_names,
        files_accessed=files,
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
            "gpu": gpu,
        },
        telemetry_collected=telemetry,
        isolation_summary=config.isolation.summary,
        warnings=warnings,
    )
