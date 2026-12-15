"""Approved training runs: which script, with which arguments (Security.md §5).

The script must be one the latest scan found (an entry point or a training
script). Its command-line arguments are the project's own interface, so they
are passed as a bounded list of strings, shown in full and hashed into the
approval. They are never interpreted by a shell.
"""

from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from adapter_sdk import DiscoveryKind
from observatory_scanner import DiscoveryReport

SCRIPT_KINDS = (DiscoveryKind.ENTRY_POINT, DiscoveryKind.TRAINING_SCRIPT)
Argument = Annotated[str, StringConstraints(max_length=1024, pattern=r"^[^\x00\r\n]*$")]


class TrainingTarget(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    script_path: Annotated[str, Field(min_length=1, max_length=1024)]
    arguments: Annotated[list[Argument], Field(max_length=64)] = Field(default_factory=list)
    stop_after_steps: Annotated[int, Field(ge=1, le=10_000_000)] | None = 100
    """Stop cleanly after this many optimizer steps. ``None`` lets the script decide."""
    activation_every: Annotated[int, Field(ge=1, le=1_000_000)] = 50
    allow_gpu: bool = False


class GenerationTarget(BaseModel):
    """Run a project script that generates, and observe each model call."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    script_path: Annotated[str, Field(min_length=1, max_length=1024)]
    arguments: Annotated[list[Argument], Field(max_length=64)] = Field(default_factory=list)
    max_model_calls: Annotated[int, Field(ge=1, le=100_000)] | None = 64
    """Stop cleanly after this many calls of the model. ``None`` lets the script decide."""
    attention_calls: Annotated[int, Field(ge=0, le=64)] = 4
    """Attention maps are kept for this many first calls."""
    top_k: Annotated[int, Field(ge=1, le=50)] = 10
    allow_gpu: bool = False
    vocab_file: Annotated[str, Field(max_length=1024)] | None = None
    """A project JSON vocabulary (token -> id), used only to label token ids."""


class GenerationRecipe(GenerationTarget):
    project_root: str
    import_root: str


class TrainingRecipe(TrainingTarget):
    project_root: str
    import_root: str


class TrainingError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def build_training_recipe(
    target: TrainingTarget | GenerationTarget,
    root: Path,
    working_dir: Path,
    report: DiscoveryReport,
) -> TrainingRecipe | GenerationRecipe:
    scripts = {d.source.path for d in report.discoveries if d.kind in SCRIPT_KINDS}
    if target.script_path not in scripts:
        raise TrainingError(
            "script_not_discovered",
            f"{target.script_path} is not an entry point or training script"
            " found by the latest scan",
        )
    script = root / target.script_path
    if script.resolve() != script or not script.is_file():
        raise TrainingError("script_not_discovered", f"{target.script_path} is not a regular file")
    if isinstance(target, GenerationTarget) and target.vocab_file is not None:
        vocab = root / target.vocab_file
        if (
            not target.vocab_file.endswith(".json")
            or vocab.resolve() != vocab
            or not vocab.is_file()
        ):
            raise TrainingError(
                "invalid_vocab_file", "vocab_file must be a JSON file in the project"
            )
    kind = GenerationRecipe if isinstance(target, GenerationTarget) else TrainingRecipe
    return kind(**target.model_dump(), project_root=str(root), import_root=str(working_dir))
