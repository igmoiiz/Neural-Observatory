"""Untrusted telemetry from training runs, validated, and matching runs to graphs."""

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

from no_ir import ArchitectureGraph, NodeKind

Text = Annotated[str, Field(max_length=1000)]
Count = Annotated[int, Field(ge=0)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StructureModule(_Model):
    path: Text
    type: Text
    parameters: Annotated[
        list[tuple[Text, Annotated[list[Count], Field(max_length=64)]]], Field(max_length=1000)
    ]


class ModelStructure(_Model):
    """Modules of the model the training script ran, with own parameter shapes."""

    modules: Annotated[list[StructureModule], Field(max_length=5000)]
    truncated: bool


class TelemetrySummary(_Model):
    optimizer_steps: Count
    metric_messages: Count
    hook_seconds: Annotated[float, Field(ge=0)]
    wall_seconds: Annotated[float, Field(ge=0)]
    stopped_at_limit: bool


class GenerationSummary(_Model):
    model_calls: Count
    attention_maps: Count
    skipped_maps: Count
    hook_seconds: Annotated[float, Field(ge=0)]
    wall_seconds: Annotated[float, Field(ge=0)]
    stopped_at_limit: bool


def _module_name(script_path: str) -> str:
    """``train.py`` -> ``train``; ``pkg/train.py`` -> ``pkg.train``."""
    return script_path.removesuffix(".py").replace("/", ".")


def graph_mismatch(
    telemetry: dict[str, Any], graph: ArchitectureGraph, script_path: str | None = None
) -> str | None:
    """Why this run's activations must not be drawn on this graph, or None if they may.

    The running model must have exactly the graph's module paths, module types and
    own parameter shapes. A graph captured with another config does not match.
    Classes defined in the training script itself run as ``__main__``; they match the
    same classes imported from the script's module.
    """
    main = f"{_module_name(script_path)}." if script_path else None
    structure = telemetry.get("model_structure")
    if structure is None:
        return "the run never reported its model structure"
    if structure["truncated"]:
        return "the run's model is too large to compare"
    running = {
        m["path"]: (
            f"{main}{m['type'].removeprefix('__main__.')}"
            if main and m["type"].startswith("__main__.")
            else m["type"],
            sorted((n, list(s)) for n, s in m["parameters"]),
        )
        for m in structure["modules"]
    }
    captured = {
        n.qualified_path: (n.operation, sorted((p.name, list(p.shape)) for p in n.parameters))
        for n in graph.nodes
        if n.kind is NodeKind.MODULE and n.qualified_path is not None
    }
    if set(running) != set(captured):
        missing = sorted(set(running) ^ set(captured))
        return f"module paths differ (for example {missing[0]!r})"
    for path, (kind, params) in running.items():
        if captured[path][0] != kind:
            return f"{path or 'the root'} is {kind} in the run but {captured[path][0]} in the graph"
        if captured[path][1] != params:
            return f"parameter shapes of {path or 'the root'} differ"
    return None
