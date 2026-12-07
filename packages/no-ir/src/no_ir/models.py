"""NO-IR Pydantic models (schema version :data:`no_ir.version.SCHEMA_VERSION`).

Every node and edge carries at least one :class:`Provenance` record. Graphs are
validated for referential integrity on construction (see :mod:`no_ir.validation`).
"""

import re
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    Strict,
    StringConstraints,
    field_validator,
    model_validator,
)

from no_ir.version import SCHEMA_VERSION, is_readable, parse_version

# --------------------------------------------------------------------------- enums


class EvidenceKind(StrEnum):
    STATIC = "static"
    STRUCTURAL = "structural"
    TRACED = "traced"
    RUNTIME = "runtime"
    INFERRED = "inferred"
    USER_DEFINED = "user_defined"


class NodeKind(StrEnum):
    MODULE = "module"
    OP = "op"
    SYNTHETIC = "synthetic"
    COMPONENT = "component"


class EdgeType(StrEnum):
    DATA = "data"
    RESIDUAL = "residual"
    CONTROL = "control"
    PARAMETER = "parameter"


class GraphLevel(StrEnum):
    APPLICATION = "application"
    PIPELINE = "pipeline"
    MODEL = "model"
    BLOCK = "block"
    OPERATION = "operation"
    TENSOR = "tensor"


class LimitationCode(StrEnum):
    DYNAMIC_CONTROL_FLOW = "dynamic_control_flow"
    UNSUPPORTED_OPERATION = "unsupported_operation"
    MISSING_SOURCE_MAPPING = "missing_source_mapping"
    MISSING_SHAPE = "missing_shape"
    CAPTURE_TRUNCATED = "capture_truncated"
    RESOURCE_LIMIT = "resource_limit"
    ADAPTER_ERROR = "adapter_error"
    OTHER = "other"


class LimitationTarget(StrEnum):
    GRAPH = "graph"
    NODE = "node"
    EDGE = "edge"


KNOWN_NODE_CATEGORIES: frozenset[str] = frozenset(
    {
        "Input",
        "Output",
        "Linear",
        "Convolution",
        "Activation",
        "Normalization",
        "Attention",
        "Embedding",
        "Pooling",
        "Dropout",
        "Residual",
        "FeedForward",
        "Router",
        "Expert",
        "Loss",
        "Optimizer",
        "TransformerBlock",
        "Container",
        "CustomOperation",
    }
)
CUSTOM_CATEGORY_PREFIX = "custom:"

# ------------------------------------------------------------------ scalar types

Identifier = Annotated[str, StringConstraints(min_length=1, max_length=256)]
NonEmptyStr = Annotated[str, StringConstraints(min_length=1)]
Symbol = Annotated[str, StringConstraints(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$", max_length=64)]
ConcreteDim = Annotated[int, Strict(), Field(ge=0)]

Dim = ConcreteDim | Symbol | None
"""One dimension: a concrete size, a named symbol (``batch``), or unknown (``None``)."""

Shape = list[Dim]

_DRIVE = re.compile(r"^[A-Za-z]:")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ----------------------------------------------------------------------- records


class SourceRef(_Model):
    """A location inside the project, as a relative POSIX path."""

    path: NonEmptyStr
    line_start: Annotated[int, Strict(), Field(ge=1)] | None = None
    line_end: Annotated[int, Strict(), Field(ge=1)] | None = None
    column: Annotated[int, Strict(), Field(ge=0)] | None = None

    @field_validator("path")
    @classmethod
    def _relative_posix(cls, value: str) -> str:
        if "\\" in value:
            raise ValueError("path must use '/' separators, not backslashes")
        if value.startswith("/") or _DRIVE.match(value):
            raise ValueError("path must be relative to the project root")
        if any(part in ("", ".", "..") for part in value.split("/")):
            raise ValueError("path must not contain empty, '.' or '..' segments")
        return value

    @model_validator(mode="after")
    def _line_order(self) -> Self:
        if self.line_end is not None:
            if self.line_start is None:
                raise ValueError("line_end requires line_start")
            if self.line_end < self.line_start:
                raise ValueError("line_end must be >= line_start")
        return self


class Provenance(_Model):
    """One piece of evidence supporting a node or edge."""

    kind: EvidenceKind
    method: NonEmptyStr
    adapter: NonEmptyStr
    adapter_version: NonEmptyStr
    source: SourceRef | None = None
    captured_at: AwareDatetime
    detail: str | None = None

    @model_validator(mode="after")
    def _static_needs_source(self) -> Self:
        if self.kind is EvidenceKind.STATIC and self.source is None:
            raise ValueError("static provenance must include a source reference")
        return self


class TensorSpec(_Model):
    name: str | None = None
    shape: Shape | None = None
    """``None`` means the rank itself is unknown."""
    dtype: str | None = None


class ParameterSpec(_Model):
    name: NonEmptyStr
    shape: Shape
    dtype: str | None = None
    count: Annotated[int, Strict(), Field(ge=0)] | None = None
    trainable: bool | None = None


class Limitation(_Model):
    code: LimitationCode
    message: NonEmptyStr
    target_kind: LimitationTarget = LimitationTarget.GRAPH
    target_id: Identifier | None = None

    @model_validator(mode="after")
    def _target_consistency(self) -> Self:
        if self.target_kind is LimitationTarget.GRAPH and self.target_id is not None:
            raise ValueError("graph-level limitations must not set target_id")
        if self.target_kind is not LimitationTarget.GRAPH and self.target_id is None:
            raise ValueError(f"{self.target_kind.value}-level limitations need target_id")
        return self


Provenances = Annotated[list[Provenance], Field(min_length=1)]


class ArchitectureNode(_Model):
    id: Identifier
    id_stable: bool
    kind: NodeKind
    name: NonEmptyStr
    qualified_path: str | None = None
    parent_id: Identifier | None = None
    subgraph_ref: Identifier | None = None
    operation: NonEmptyStr
    category: NonEmptyStr
    inputs: list[TensorSpec] = Field(default_factory=list)
    outputs: list[TensorSpec] = Field(default_factory=list)
    parameters: list[ParameterSpec] = Field(default_factory=list)
    attributes: dict[str, JsonValue] = Field(default_factory=dict)
    provenance: Provenances
    confidence: Annotated[float, Field(ge=0.0, le=1.0)] | None = None

    @field_validator("category")
    @classmethod
    def _known_or_custom(cls, value: str) -> str:
        if value in KNOWN_NODE_CATEGORIES:
            return value
        if value.startswith(CUSTOM_CATEGORY_PREFIX) and len(value) > len(CUSTOM_CATEGORY_PREFIX):
            return value
        raise ValueError(
            f"unknown category {value!r}; use a known category or '{CUSTOM_CATEGORY_PREFIX}<name>'"
        )

    @model_validator(mode="after")
    def _not_own_parent(self) -> Self:
        if self.parent_id == self.id:
            raise ValueError("a node cannot be its own parent")
        return self


class ArchitectureEdge(_Model):
    id: Identifier
    source: Identifier
    target: Identifier
    source_slot: Annotated[int, Strict(), Field(ge=0)] | None = None
    target_slot: Annotated[int, Strict(), Field(ge=0)] | None = None
    tensor: TensorSpec | None = None
    edge_type: EdgeType = EdgeType.DATA
    attributes: dict[str, JsonValue] = Field(default_factory=dict)
    provenance: Provenances


class ArchitectureGraph(_Model):
    schema_version: str = SCHEMA_VERSION
    id: Identifier
    project_id: Identifier
    model_id: Identifier
    framework: NonEmptyStr
    framework_version: str | None = None
    level: GraphLevel
    nodes: list[ArchitectureNode] = Field(default_factory=list)
    edges: list[ArchitectureEdge] = Field(default_factory=list)
    limitations: list[Limitation] = Field(default_factory=list)
    is_complete: bool = False
    """Never assumed: a producer must assert completeness explicitly."""
    metadata: dict[str, JsonValue] = Field(default_factory=dict)

    @field_validator("schema_version")
    @classmethod
    def _readable(cls, value: str) -> str:
        parse_version(value)
        if not is_readable(value):
            raise ValueError(
                f"schema_version {value} cannot be read by NO-IR {SCHEMA_VERSION}; migrate it first"
            )
        return value

    @model_validator(mode="after")
    def _graph_integrity(self) -> Self:
        from no_ir.validation import find_graph_issues

        issues = find_graph_issues(self)
        if issues:
            raise ValueError("graph validation failed:\n" + "\n".join(map(str, issues)))
        return self
