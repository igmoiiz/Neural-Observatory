"""Turn an untrusted PyTorch capture into a validated NO-IR graph.

Evidence rules:

- module tree, types, settings and parameter shapes -> ``structural``
- operations and data flow from torch.export / FX -> ``traced``
- module input/output shapes from the example forward pass -> ``runtime`` on a
  real device, ``traced`` on the ``meta`` device (shapes propagate, nothing is
  computed)
- categories guessed from a project class name and skip connections -> an extra
  ``inferred`` record

Data-flow edges come only from a trace. Without one the graph has no edges:
registration order is never presented as data flow.
"""

import re
from collections import Counter
from collections.abc import Iterable
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints

from no_ir import (
    ArchitectureEdge,
    ArchitectureGraph,
    ArchitectureNode,
    EdgeType,
    EvidenceKind,
    GraphLevel,
    Limitation,
    LimitationCode,
    LimitationTarget,
    NodeKind,
    ParameterSpec,
    Provenance,
    SourceRef,
    TensorSpec,
    edge_id,
    node_id,
)

ADAPTER = "pytorch-inspect"
ADAPTER_VERSION = "0.1.0"

Text = Annotated[str, StringConstraints(max_length=1000)]
Name = Annotated[str, StringConstraints(min_length=1, max_length=1000)]
Size = Annotated[int, Field(ge=0)]


class _Raw(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RawTensor(_Raw):
    shape: Annotated[list[Size], Field(max_length=64)]
    dtype: Name


class RawState(RawTensor):
    name: Name
    kind: Literal["parameter", "buffer"]
    count: Size
    trainable: bool
    tied_to: Text | None


class RawModule(_Raw):
    path: Text
    type_module: Text
    type_name: Name
    source: SourceRef | None
    attributes: dict[str, JsonValue]
    state: list[RawState]
    inputs: list[RawTensor]
    outputs: list[RawTensor]
    calls: Size
    entered_via: Text | None
    """Method called directly by the project code instead of ``__call__``."""


class RawOp(_Raw):
    name: Name
    kind: Literal["input", "state", "op", "module_call", "output"]
    target: Text
    owner: Text
    inputs: list[Name]
    outputs: list[RawTensor]
    arguments: Text
    source: SourceRef | None


class RawProblem(_Raw):
    stage: Name
    message: Text


class CaptureFatal(_Raw):
    code: Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,64}$")]
    message: Text


class RawCapture(_Raw):
    capture_version: Literal["0.1.0"]
    fatal: CaptureFatal | None
    torch_version: Text | None = None
    device: Literal["meta", "cpu"] = "meta"
    modules: list[RawModule] = Field(default_factory=list)
    modules_truncated: bool = False
    forward_ok: bool = False
    trace_method: Literal["torch.export", "torch.fx"] | None = None
    ops: list[RawOp] = Field(default_factory=list)
    ops_truncated: bool = False
    problems: list[RawProblem] = Field(default_factory=list)


class CaptureFailedError(Exception):
    """The capture ran but could not build the model."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------- categories

_CONTAINERS = {"Sequential", "ModuleList", "ModuleDict"}
_TORCH_CATEGORIES = (
    (r"(Linear|Bilinear)$", "Linear"),
    (r"Conv", "Convolution"),
    (r"Norm", "Normalization"),
    (r"^Embedding", "Embedding"),
    (r"Pool", "Pooling"),
    (r"Dropout", "Dropout"),
    (r"^MultiheadAttention$", "Attention"),
    (r"^Transformer(En|De)coderLayer$", "TransformerBlock"),
    (r"Loss$", "Loss"),
)
_PROJECT_CATEGORIES = (
    (r"(Attention|Attn)", "Attention"),
    (r"(Transformer|Encoder|Decoder)(Block|Layer)$", "TransformerBlock"),
    (r"Norm$", "Normalization"),
    (r"Embedding", "Embedding"),
    (r"(FeedForward|FFN|MLP)", "FeedForward"),
    (r"Router", "Router"),
    (r"Expert", "Expert"),
)
_OP_CATEGORIES = (
    (r"^linear$", "Linear"),
    (r"^conv", "Convolution"),
    (
        r"^(relu|gelu|silu|tanh|sigmoid|softmax|log_softmax|elu|leaky_relu|softplus)_?$",
        "Activation",
    ),
    (r"norm$", "Normalization"),
    (r"^embedding$", "Embedding"),
    (r"pool", "Pooling"),
    (r"dropout_?$", "Dropout"),
    (r"^scaled_dot_product_attention$", "Attention"),
)


def _match(table: Iterable[tuple[str, str]], name: str) -> str | None:
    return next((category for pattern, category in table if re.search(pattern, name)), None)


def _is_builtin(module: RawModule) -> bool:
    return module.type_module == "torch.nn" or module.type_module.startswith("torch.nn.")


def _module_category(module: RawModule, has_children: bool) -> tuple[str, bool]:
    """Return (category, inferred-from-class-name)."""
    name = module.type_name.rsplit(".", 1)[-1]
    if _is_builtin(module):
        if name in _CONTAINERS:
            return "Container", False
        if module.type_module == "torch.nn.modules.activation" and name != "MultiheadAttention":
            return "Activation", False
        if name == "Identity":
            return "custom:Identity", False
        return _match(_TORCH_CATEGORIES, name) or f"custom:{name}", False
    guessed = _match(_PROJECT_CATEGORIES, name)
    if guessed is not None:
        return guessed, True
    return ("Container" if has_children else f"custom:{name}"), False


def _op_name(target: str) -> str:
    """``aten.add.Tensor`` -> ``add``; ``add`` -> ``add``."""
    parts = target.split(".")
    return parts[1] if len(parts) >= 2 and parts[0] == "aten" else parts[-1]


# ------------------------------------------------------------- normalization


def _specs(raw: list[RawTensor]) -> list[TensorSpec]:
    return [TensorSpec(shape=list(t.shape), dtype=t.dtype) for t in raw]


def _parent_path(path: str) -> str | None:
    if not path:
        return None
    return path.rpartition(".")[0]


class _Normalizer:
    def __init__(self, capture: RawCapture, model_id: str, captured_at: datetime) -> None:
        self.capture = capture
        self.model_id = model_id
        self.captured_at = captured_at
        self.modules = {m.path: m for m in capture.modules}
        self.children: dict[str, list[str]] = {}
        for path in self.modules:
            parent = _parent_path(path)
            if parent is not None:
                self.children.setdefault(parent, []).append(path)
        self.limitations: list[Limitation] = []

    def prov(
        self, kind: EvidenceKind, method: str, detail: str | None = None,
        source: SourceRef | None = None,
    ) -> Provenance:  # fmt: skip
        return Provenance(
            kind=kind,
            method=method,
            adapter=ADAPTER,
            adapter_version=ADAPTER_VERSION,
            source=source,
            captured_at=self.captured_at,
            detail=detail,
        )

    def limit(self, code: LimitationCode, message: str, node: str | None = None) -> None:
        target = LimitationTarget.GRAPH if node is None else LimitationTarget.NODE
        self.limitations.append(
            Limitation(code=code, message=message, target_kind=target, target_id=node)
        )

    def module_id(self, path: str) -> str:
        return node_id(self.model_id, NodeKind.MODULE, path)

    # ---------------------------------------------------------------- modules

    def module_nodes(self) -> list[ArchitectureNode]:
        nodes = []
        on_meta = self.capture.device == "meta"
        for path, module in self.modules.items():
            category, guessed = _module_category(module, path in self.children)
            provenance = [
                self.prov(EvidenceKind.STRUCTURAL, "module_traversal", source=module.source)
            ]
            if guessed:
                provenance.append(
                    self.prov(
                        EvidenceKind.INFERRED,
                        "class_name",
                        f"category {category} guessed from class name {module.type_name}",
                    )
                )
            if module.calls:
                provenance.append(
                    self.prov(
                        EvidenceKind.TRACED if on_meta else EvidenceKind.RUNTIME,
                        "forward_hook",
                        "input and output shapes from one example forward pass"
                        + (" on the meta device (no values computed)" if on_meta else " on CPU")
                        + (
                            f"; the project calls {module.entered_via}() directly"
                            if module.entered_via
                            else ""
                        ),
                    )
                )
            attributes: dict[str, Any] = dict(module.attributes)
            tied = {s.name: s.tied_to for s in module.state if s.tied_to}
            if tied:
                attributes["tied_parameters"] = tied
            buffers = [s.name for s in module.state if s.kind == "buffer"]
            if buffers:
                attributes["buffers"] = buffers
            parent = _parent_path(path)
            identifier = self.module_id(path)
            nodes.append(
                ArchitectureNode(
                    id=identifier,
                    id_stable=True,
                    kind=NodeKind.MODULE,
                    name=path.rpartition(".")[2] or module.type_name,
                    qualified_path=path,
                    parent_id=self.module_id(parent) if parent in self.modules else None,
                    operation=f"{module.type_module}.{module.type_name}",
                    category=category,
                    inputs=_specs(module.inputs),
                    outputs=_specs(module.outputs),
                    parameters=[
                        ParameterSpec(
                            name=s.name,
                            shape=list(s.shape),
                            dtype=s.dtype,
                            count=s.count,
                            trainable=s.trainable,
                        )
                        for s in module.state
                    ],
                    attributes=attributes,
                    provenance=provenance,
                )
            )
            if module.calls > 1:
                self.limit(
                    LimitationCode.OTHER,
                    f"called {module.calls} times in one forward pass; shapes are from the first"
                    " call and all calls share this node",
                    identifier,
                )
        return nodes

    # ------------------------------------------------------------------- ops

    def _descendants(self, path: str) -> Iterable[str]:
        for child in self.children.get(path, ()):
            yield child
            yield from self._descendants(child)

    def _op_owner(self, op: RawOp) -> str:
        """Innermost captured module the trace recorded for this op."""
        owner = op.owner
        while owner not in self.modules and owner:
            owner = _parent_path(owner) or ""
        return owner

    def trace(self) -> tuple[list[ArchitectureNode], list[ArchitectureEdge]]:
        capture = self.capture
        method = capture.trace_method
        if method is None:
            return [], []
        ops = {op.name: op for op in capture.ops}
        represent: dict[str, str] = {}
        """op name -> NO-IR node ID that stands for it"""
        nodes: list[ArchitectureNode] = []
        data_inputs = {
            op.name: [i for i in op.inputs if i in ops and ops[i].kind != "state"]
            for op in capture.ops
        }
        skips = self._skip_inputs(ops, data_inputs)

        for op in capture.ops:
            if op.kind == "state":
                continue
            owner = self._op_owner(op)
            owner_module = self.modules.get(owner)
            if (
                op.kind in ("op", "module_call")
                and owner_module is not None
                and _is_builtin(owner_module)
                and owner not in self.children
            ):
                # One node per built-in leaf layer: the module node stands for its ops.
                represent[op.name] = self.module_id(owner)
                continue
            nodes.append(self._op_node(op, ops, data_inputs, owner, op.name in skips, method))
            represent[op.name] = nodes[-1].id

        edges: dict[str, ArchitectureEdge] = {}
        collapsed = {self.module_id(p) for p in self.modules}
        for op in capture.ops:
            if op.name not in represent:
                continue
            target = represent[op.name]
            for slot, name in enumerate(data_inputs[op.name]):
                source = represent[name]
                if source == target:
                    continue
                target_slot = None if target in collapsed else slot
                identifier = edge_id(source, None, target, target_slot)
                if identifier in edges:
                    continue
                skip = skips.get(op.name) == name
                provenance = [self.prov(EvidenceKind.TRACED, method)]
                if skip:
                    provenance.append(
                        self.prov(
                            EvidenceKind.INFERRED,
                            "skip_path_analysis",
                            "this input also reaches the same addition through the other operand",
                        )
                    )
                produced = ops[name].outputs
                edges[identifier] = ArchitectureEdge(
                    id=identifier,
                    source=source,
                    target=target,
                    target_slot=target_slot,
                    tensor=_specs(produced)[0] if len(produced) == 1 else None,
                    edge_type=EdgeType.RESIDUAL if skip else EdgeType.DATA,
                    provenance=provenance,
                )
        return nodes, list(edges.values())

    def _skip_inputs(
        self, ops: dict[str, RawOp], data_inputs: dict[str, list[str]]
    ) -> dict[str, str]:
        """addition op -> operand that also feeds its other operand (a skip connection)."""
        index = {name: i for i, name in enumerate(ops)}
        out = {}
        for name, operands in data_inputs.items():
            if _op_name(ops[name].target) not in ("add", "add_", "iadd") or len(operands) != 2:
                continue
            shapes = [ops[o].outputs[0].shape if ops[o].outputs else None for o in operands]
            if shapes[0] is None or shapes[0] != shapes[1]:
                continue
            for skip, other in (operands, operands[::-1]):
                # Everything is in topological order, so stop below the candidate's index.
                stack, seen = [other], {other}
                while stack and skip not in seen:
                    for parent in data_inputs[stack.pop()]:
                        if parent not in seen and index[parent] >= index[skip]:
                            seen.add(parent)
                            stack.append(parent)
                if skip in seen:
                    out[name] = skip
                    break
        return out

    def _op_node(
        self, op: RawOp, ops: dict[str, RawOp], data_inputs: dict[str, list[str]],
        owner: str, is_skip: bool, method: str,
    ) -> ArchitectureNode:  # fmt: skip
        synthetic = op.kind in ("input", "output")
        kind = NodeKind.SYNTHETIC if synthetic else NodeKind.OP
        path = f"{op.kind}:{op.name}" if synthetic else op.name
        detail = "source is the nearest enclosing forward() line" if op.source else None
        provenance = [self.prov(EvidenceKind.TRACED, method, detail, op.source)]
        if synthetic:
            category = op.kind.capitalize()
        else:
            name = _op_name(op.target)
            category = _match(_OP_CATEGORIES, name) or f"custom:{name}"
        if is_skip:
            category = "Residual"
            provenance.append(
                self.prov(
                    EvidenceKind.INFERRED,
                    "skip_path_analysis",
                    "an addition whose one operand also feeds the other operand",
                )
            )
        attributes: dict[str, Any] = {}
        if not synthetic:
            attributes["arguments"] = op.arguments
            state = [ops[i].target for i in op.inputs if i in ops and ops[i].kind == "state"]
            if state:
                attributes["state_inputs"] = state
        inputs = [
            _specs(ops[i].outputs)[0] if len(ops[i].outputs) == 1 else TensorSpec()
            for i in data_inputs[op.name]
        ]
        return ArchitectureNode(
            id=node_id(self.model_id, kind, path),
            # Trace names are numbered by position, so editing the model renumbers them.
            id_stable=synthetic,
            kind=kind,
            name=op.name,
            qualified_path=path,
            parent_id=None if synthetic or owner not in self.modules else self.module_id(owner),
            operation=op.target,
            category=category,
            inputs=inputs,
            outputs=_specs(op.outputs),
            attributes=attributes,
            provenance=provenance,
        )

    # ----------------------------------------------------------- limitations

    def record_limitations(self) -> None:
        capture = self.capture
        for problem in capture.problems:
            code = (
                LimitationCode.DYNAMIC_CONTROL_FLOW
                if "control flow" in problem.message or "data-dependent" in problem.message
                else LimitationCode.ADAPTER_ERROR
            )
            self.limit(code, f"{problem.stage} failed: {problem.message}")
        if not capture.forward_ok:
            why = (
                "the example forward pass failed" if capture.problems else "no example input given"
            )
            self.limit(LimitationCode.MISSING_SHAPE, f"no input/output shapes: {why}")
        if capture.trace_method is None:
            self.limit(
                LimitationCode.OTHER,
                "no trace: the graph shows the module hierarchy only and has no data-flow edges",
            )
        else:
            self.limit(
                LimitationCode.OTHER,
                f"{capture.trace_method} captured one path in eval mode for the example input"
                " shapes; other branches, methods and shapes are not shown",
            )
        if capture.modules_truncated or capture.ops_truncated:
            self.limit(LimitationCode.CAPTURE_TRUNCATED, "module or operation limit reached")
        if capture.forward_ok:
            for path, module in self.modules.items():
                if module.calls or (_is_builtin(module) and module.type_name in _CONTAINERS):
                    continue
                used = any(self.modules[d].calls for d in self._descendants(path))
                self.limit(
                    LimitationCode.MISSING_SHAPE,
                    "not entered as a module during the example forward pass although its children"
                    " were, so its own input and output shapes are unknown"
                    if used
                    else "not called during the example forward pass",
                    self.module_id(path),
                )


def normalize_capture(
    raw: bytes | str,
    *,
    project_id: str,
    model_id: str,
    graph_id: str,
    captured_at: datetime,
    metadata: dict[str, JsonValue] | None = None,
) -> ArchitectureGraph:
    """Validate an untrusted capture and build its NO-IR graph.

    Raises ``pydantic.ValidationError`` for malformed captures and
    :class:`CaptureFailedError` when the model could not be built.
    """
    capture = RawCapture.model_validate_json(raw)
    if capture.fatal is not None:
        raise CaptureFailedError(capture.fatal.code, capture.fatal.message)
    duplicates = [p for p, n in Counter(m.path for m in capture.modules).items() if n > 1]
    if duplicates or not capture.modules:
        raise CaptureFailedError("invalid_capture", "missing or duplicate module paths")
    work = _Normalizer(capture, model_id, captured_at)
    modules = work.module_nodes()
    ops, edges = work.trace()
    work.record_limitations()
    unique = [
        s for m in capture.modules for s in m.state if s.kind == "parameter" and s.tied_to is None
    ]
    return ArchitectureGraph(
        id=graph_id,
        project_id=project_id,
        model_id=model_id,
        framework="pytorch",
        framework_version=capture.torch_version,
        level=GraphLevel.MODEL,
        nodes=modules + ops,
        edges=edges,
        limitations=work.limitations,
        is_complete=False,
        metadata={
            **(metadata or {}),
            "device": capture.device,
            "trace_method": capture.trace_method,
            "total_parameters": sum(s.count for s in unique),
            "trainable_parameters": sum(s.count for s in unique if s.trainable),
        },
    )
