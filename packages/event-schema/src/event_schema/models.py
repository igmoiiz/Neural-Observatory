"""Runtime event envelopes (event schema :data:`EVENT_SCHEMA_VERSION`).

Every event carries a schema version, event ID, run ID, project ID, per-run
sequence number and timezone-aware timestamp. ``type`` selects the payload.
Raw tensor values are deliberately not representable in this version: tensor
data is reported as summaries only (Security.md §10).
"""

import math
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    Strict,
    StringConstraints,
    TypeAdapter,
    field_validator,
    model_validator,
)

from no_ir import EvidenceKind, Shape, is_readable, parse_version

EVENT_SCHEMA_VERSION = "0.3.0"
"""0.2.0: non-finite metric values, activations by module path. 0.3.0: generation steps."""

Identifier = Annotated[str, StringConstraints(min_length=1, max_length=256)]
NonEmptyStr = Annotated[str, StringConstraints(min_length=1)]
Count = Annotated[int, Strict(), Field(ge=0)]
MetricName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:/-]{1,128}$")]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _finite(value: float | None) -> float | None:
    if value is not None and not math.isfinite(value):
        raise ValueError("value must be finite; report NaN/Inf through counts instead")
    return value


# --------------------------------------------------------------------- payloads


class EnvironmentInfo(_Model):
    interpreter: NonEmptyStr
    python_version: NonEmptyStr
    frameworks: dict[str, str] = Field(default_factory=dict)
    """Detected framework name -> version, e.g. ``{"torch": "2.5.1"}``."""


class RunStartedPayload(_Model):
    approval_id: Identifier
    command: Annotated[list[str], Field(min_length=1)]
    working_dir: NonEmptyStr
    environment: EnvironmentInfo


class StopReason(StrEnum):
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"
    RESOURCE_LIMIT = "resource_limit"
    FAILED = "failed"


class RunStoppedPayload(_Model):
    reason: StopReason
    exit_code: Annotated[int, Strict()] | None = None
    message: str | None = None


NonFinite = Literal["nan", "inf", "-inf"]
"""How a diverged value is reported: JSON has no NaN or infinity."""


class TrainingMetricsPayload(_Model):
    step: Count
    epoch: Count | None = None
    metrics: Annotated[dict[MetricName, float | NonFinite], Field(min_length=1)]
    sampled: bool = False
    """True when the producer dropped intermediate steps (must be disclosed)."""

    @field_validator("metrics")
    @classmethod
    def _floats_finite(cls, value: dict[str, float | str]) -> dict[str, float | str]:
        for name, number in value.items():
            if isinstance(number, float) and not math.isfinite(number):
                raise ValueError(
                    f"metric {name!r}: send non-finite values as 'nan', 'inf' or '-inf'"
                )
        return value


class TensorSummary(_Model):
    shape: Shape
    dtype: NonEmptyStr
    numel: Count
    min: float | None = None
    max: float | None = None
    mean: float | None = None
    std: float | None = None
    nan_count: Count = 0
    inf_count: Count = 0

    _check_min = field_validator("min")(_finite)
    _check_max = field_validator("max")(_finite)
    _check_mean = field_validator("mean")(_finite)
    _check_std = field_validator("std")(_finite)


class NodeActivationPayload(_Model):
    """Summary of one module output. Identified by a graph node, a module path, or both."""

    graph_id: Identifier | None = None
    node_id: Identifier | None = None
    module_path: Annotated[str, StringConstraints(max_length=1000)] | None = None
    """Qualified module path in the running model; ``""`` is the root module."""
    output_index: Count = 0
    step: Count | None = None
    summary: TensorSummary

    @model_validator(mode="after")
    def _identified(self) -> Self:
        if self.module_path is None and (self.graph_id is None or self.node_id is None):
            raise ValueError("give graph_id and node_id, or module_path")
        return self


class TokenProbability(_Model):
    token_id: Count
    probability: Annotated[float, Field(ge=0.0, le=1.0)]


class CacheTensor(_Model):
    path: Annotated[str, StringConstraints(max_length=200)]
    """Position in the structure the model returned, e.g. ``output[1][0][0]``."""
    shape: Shape
    dtype: NonEmptyStr
    bytes: Count


class GenerationStepPayload(_Model):
    """One call of the model during generation, as observed by hooks.

    ``top`` is a plain softmax over the returned logits at the last position,
    before any temperature, top-k/top-p or other sampling the project applies.
    """

    call: Annotated[int, Strict(), Field(ge=1)]
    input_shape: Shape | None = None
    last_input_ids: Annotated[list[Count], Field(max_length=16)] = Field(default_factory=list)
    cache_tensors: Annotated[list[CacheTensor], Field(max_length=256)] = Field(default_factory=list)
    logits_shape: Shape | None = None
    top: Annotated[list[TokenProbability], Field(max_length=50)] = Field(default_factory=list)
    non_finite_logits: bool = False


class TraceCompletedPayload(_Model):
    graph_id: Identifier
    is_complete: bool
    limitation_count: Count


class TraceFailedPayload(_Model):
    error_code: NonEmptyStr
    message: NonEmptyStr
    partial_graph_id: Identifier | None = None


# ---------------------------------------------------------------------- events


class _EventBase(_Model):
    schema_version: str = EVENT_SCHEMA_VERSION
    event_id: UUID
    run_id: UUID
    project_id: Identifier
    sequence: Count
    timestamp: AwareDatetime

    @field_validator("schema_version")
    @classmethod
    def _readable(cls, value: str) -> str:
        parse_version(value)
        if not is_readable(value, EVENT_SCHEMA_VERSION):
            raise ValueError(
                f"event schema_version {value} cannot be read by {EVENT_SCHEMA_VERSION}"
            )
        return value


class RunStarted(_EventBase):
    type: Literal["run.started"] = "run.started"
    evidence: Literal[EvidenceKind.RUNTIME] = EvidenceKind.RUNTIME
    payload: RunStartedPayload


class RunStopped(_EventBase):
    type: Literal["run.stopped"] = "run.stopped"
    evidence: Literal[EvidenceKind.RUNTIME] = EvidenceKind.RUNTIME
    payload: RunStoppedPayload


class TrainingMetrics(_EventBase):
    type: Literal["training.metrics"] = "training.metrics"
    evidence: Literal[EvidenceKind.RUNTIME] = EvidenceKind.RUNTIME
    payload: TrainingMetricsPayload


class NodeActivation(_EventBase):
    type: Literal["node.activation"] = "node.activation"
    evidence: Literal[EvidenceKind.RUNTIME] = EvidenceKind.RUNTIME
    payload: NodeActivationPayload


class GenerationStep(_EventBase):
    type: Literal["generation.step"] = "generation.step"
    evidence: Literal[EvidenceKind.RUNTIME] = EvidenceKind.RUNTIME
    payload: GenerationStepPayload


class TraceCompleted(_EventBase):
    type: Literal["trace.completed"] = "trace.completed"
    evidence: Literal[EvidenceKind.TRACED] = EvidenceKind.TRACED
    payload: TraceCompletedPayload


class TraceFailed(_EventBase):
    type: Literal["trace.failed"] = "trace.failed"
    evidence: Literal[EvidenceKind.TRACED] = EvidenceKind.TRACED
    payload: TraceFailedPayload


Event = Annotated[
    RunStarted
    | RunStopped
    | TrainingMetrics
    | NodeActivation
    | GenerationStep
    | TraceCompleted
    | TraceFailed,
    Field(discriminator="type"),
]

EVENT_ADAPTER: TypeAdapter[Event] = TypeAdapter(Event)
