"""Adapter contract data models (phase-0-design.md §5)."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from no_ir import Provenance, SourceRef

NonEmptyStr = Annotated[str, Field(min_length=1)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FileKind(StrEnum):
    SOURCE = "source"
    CONFIG = "config"
    NOTEBOOK = "notebook"
    CHECKPOINT = "checkpoint"
    DOCUMENTATION = "documentation"
    DATA = "data"
    OTHER = "other"


class ProjectFile(_Model):
    path: NonEmptyStr
    """Relative POSIX path inside the project root."""
    size: Annotated[int, Field(ge=0)]
    kind: FileKind
    language: str | None = None
    readable: bool
    """False when the file may be listed but must not be read (too large, binary, unsafe)."""
    note: str | None = None


class DeclaredDependency(_Model):
    name: NonEmptyStr
    """Normalized distribution name (PEP 503 style)."""
    specifier: str | None = None
    source: SourceRef
    group: str | None = None


class ImportUse(_Model):
    module: NonEmptyStr
    """Top-level imported module name, e.g. ``torch``."""
    file_count: Annotated[int, Field(ge=1)]
    first_seen: SourceRef


class AdapterCapabilities(_Model):
    framework: NonEmptyStr
    adapter: NonEmptyStr
    adapter_version: NonEmptyStr
    detect: bool
    discover: bool
    inspect: bool
    trace: bool
    runtime_instrumentation: bool
    gradients: bool
    known_limitations: list[str] = Field(default_factory=list)


class DetectionEvidence(_Model):
    reason: NonEmptyStr
    source: SourceRef | None = None


class FrameworkDetection(_Model):
    framework: NonEmptyStr
    adapter: str | None
    """The adapter that produced this detection; None when no adapter exists."""
    declared_version: str | None = None
    evidence: Annotated[list[DetectionEvidence], Field(min_length=1)]


class DiscoveryKind(StrEnum):
    MODEL_CLASS = "model_class"
    CONFIG_CLASS = "config_class"
    CONFIG_FILE = "config_file"
    ENTRY_POINT = "entry_point"
    TRAINING_SCRIPT = "training_script"
    INFERENCE_SCRIPT = "inference_script"
    CHECKPOINT = "checkpoint"


class Classification(StrEnum):
    DIRECT = "direct"
    """Determined from unambiguous syntax (e.g. a resolved ``nn.Module`` base)."""
    HEURISTIC = "heuristic"
    """Determined from names or usage patterns; may be wrong."""


class Discovery(_Model):
    kind: DiscoveryKind
    name: NonEmptyStr
    qualified_name: str | None = None
    framework: str | None = None
    source: SourceRef
    classification: Classification
    provenance: Annotated[list[Provenance], Field(min_length=1)]
    details: dict[str, JsonValue] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)
