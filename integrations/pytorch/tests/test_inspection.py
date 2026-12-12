"""Golden-graph tests: real captures of small fixture models, checked against
expectations worked out by hand from the fixture source (not from past output)."""

import importlib.util
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from adapter_pytorch import CAPTURE_SCRIPT
from adapter_pytorch.normalize import CaptureFailedError, normalize_capture
from no_ir import ArchitectureGraph, EdgeType, EvidenceKind, LimitationCode

if os.environ.get("NEURAL_OBSERVATORY_REQUIRE_TORCH") != "1":
    pytest.importorskip("torch", reason="install with: uv sync --group torch")

MODELS = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "pytorch_models"
NOW = datetime(2026, 12, 12, tzinfo=UTC)


def load_script():
    spec = importlib.util.spec_from_file_location("capture_under_test", CAPTURE_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def normalize(raw: str | bytes) -> ArchitectureGraph:
    return normalize_capture(raw, project_id="p", model_id="m", graph_id="g", captured_at=NOW)


def raw_capture(
    tmp_path, module, class_name, arguments=None, shape=None, dtype="float32", device="meta"
):
    out = tmp_path / "capture.json"
    load_script().run(
        {
            "project_root": str(MODELS),
            "import_root": str(MODELS),
            "module": module,
            "class_name": class_name,
            "arguments": arguments or {},
            "inputs": [{"shape": shape, "dtype": dtype}] if shape else [],
            "device": device,
        },
        str(out),
    )
    return out.read_text("utf-8")


def inspect_model(*args, **kwargs) -> ArchitectureGraph:
    return normalize(raw_capture(*args, **kwargs))


def by_path(graph):
    return {n.qualified_path: n for n in graph.nodes}


def edges(graph):
    names = {n.id: n.qualified_path for n in graph.nodes}
    return {(names[e.source], names[e.target], e.edge_type.value) for e in graph.edges}


def kinds(element):
    return {p.kind for p in element.provenance}


def lm_arguments(n_layers=2):
    values = dict(vocab_size=32, context_length=8, d_model=16, n_layers=n_layers, n_heads=4)
    construct = {"module": "tiny_lm", "class_name": "LMConfig", "arguments": values}
    return {"config": {"$construct": construct}}


def test_mlp_golden(tmp_path):
    graph = inspect_model(tmp_path, "mlp", "MLP", shape=[1, 2])
    nodes = by_path(graph)
    assert edges(graph) == {
        ("input:x", "fc1", "data"),
        ("fc1", "act", "data"),
        ("act", "fc2", "data"),
        ("fc2", "output:output", "data"),
    }
    # (2*4 + 4) + (4*1 + 1)
    assert graph.metadata["total_parameters"] == 17
    assert [(p.name, p.shape, p.count) for p in nodes["fc1"].parameters] == [
        ("weight", [4, 2], 8),
        ("bias", [4], 4),
    ]
    assert nodes["fc1"].outputs[0].shape == [1, 4]
    assert nodes["fc1"].category == "Linear" and nodes["act"].category == "Activation"
    assert nodes["fc1"].parent_id == nodes[""].id
    assert nodes[""].provenance[0].source.path == "mlp.py"
    assert nodes[""].parameters == []  # own parameters only, never the children's


def test_residual_network_golden(tmp_path):
    graph = inspect_model(tmp_path, "resnet", "TinyResNet", shape=[1, 3, 8, 8])
    residual = [e for e in graph.edges if e.edge_type is EdgeType.RESIDUAL]
    assert len(residual) == 1
    assert ("stem", "add", "residual") in edges(graph)
    assert ("block.conv2", "add", "data") in edges(graph)
    assert kinds(residual[0]) == {EvidenceKind.TRACED, EvidenceKind.INFERRED}
    nodes = by_path(graph)
    assert nodes["add"].category == "Residual"
    assert nodes["add"].parent_id == nodes["block"].id
    # conv 3*8*9+8, two convs 8*8*9+8, batch norm 8+8, linear 8*10+10
    assert graph.metadata["total_parameters"] == 224 + 2 * 584 + 16 + 90
    assert "running_mean" in nodes["block.bn"].attributes["buffers"]


def test_tiny_transformer_golden(tmp_path):
    graph = inspect_model(tmp_path, "tiny_lm", "TinyLM", lm_arguments(), [1, 4], "int64")
    nodes = by_path(graph)
    # embeddings 32*16 + 8*16 (head is tied); per block: attention 4*16*16, two
    # layer norms 2*32, feed-forward 16*64+64 + 64*16+16
    assert graph.metadata["total_parameters"] == 640 + 2 * (1024 + 64 + 2128)
    assert nodes["lm_head"].attributes["tied_parameters"] == {"weight": "token_emb.weight"}
    residual = [e for e in edges(graph) if e[2] == "residual"]
    assert len(residual) == 4  # two per block; token + position is not a skip
    for i in range(2):
        block, attn = nodes[f"blocks.{i}"], nodes[f"blocks.{i}.attn"]
        assert block.category == "TransformerBlock" and attn.category == "Attention"
        assert EvidenceKind.INFERRED in kinds(attn)  # category comes from the class name
        assert attn.outputs[0].shape == [1, 4, 16]
        assert "forward_with_cache" in attn.provenance[-1].detail
    softmax = [n for n in graph.nodes if n.operation.startswith("aten.softmax")]
    assert [n.parent_id for n in softmax] == [nodes[f"blocks.{i}.attn"].id for i in range(2)]
    assert softmax[0].outputs[0].shape == [1, 4, 4, 4]


def test_dynamic_model_keeps_modules_and_invents_no_edges(tmp_path):
    graph = inspect_model(tmp_path, "dynamic", "DynamicNet", shape=[1, 4], device="cpu")
    assert set(by_path(graph)) == {"", "small", "large"}
    assert graph.edges == []
    assert graph.is_complete is False
    codes = [item.code for item in graph.limitations]
    assert codes.count(LimitationCode.DYNAMIC_CONTROL_FLOW) == 2  # export and FX
    nodes = by_path(graph)
    assert EvidenceKind.RUNTIME in kinds(nodes["small"])  # all-zero input takes this branch
    assert nodes["large"].outputs == []
    assert any(item.target_id == nodes["large"].id for item in graph.limitations)


def test_without_inputs_only_structure_is_reported(tmp_path):
    graph = inspect_model(tmp_path, "mlp", "MLP")
    assert graph.edges == [] and graph.metadata["trace_method"] is None
    assert all(kinds(n) <= {EvidenceKind.STRUCTURAL, EvidenceKind.INFERRED} for n in graph.nodes)
    assert all(not n.inputs and not n.outputs for n in graph.nodes)


def test_meta_shapes_are_traced_and_cpu_shapes_are_runtime(tmp_path):
    meta = by_path(inspect_model(tmp_path, "mlp", "MLP", shape=[1, 2]))["fc1"]
    cpu = by_path(inspect_model(tmp_path, "mlp", "MLP", shape=[1, 2], device="cpu"))["fc1"]
    assert EvidenceKind.RUNTIME not in kinds(meta)
    assert EvidenceKind.RUNTIME in kinds(cpu)


def test_node_ids_are_stable_across_captures(tmp_path):
    first = inspect_model(tmp_path, "tiny_lm", "TinyLM", lm_arguments(), [1, 4], "int64")
    second = inspect_model(tmp_path, "tiny_lm", "TinyLM", lm_arguments(), [1, 6], "int64")
    assert [n.id for n in first.nodes] == [n.id for n in second.nodes]
    assert {e.id for e in first.edges} == {e.id for e in second.edges}


def test_capture_records_no_tensor_values(tmp_path):
    raw = json.loads(raw_capture(tmp_path, "mlp", "MLP", shape=[1, 2], device="cpu"))
    state = raw["modules"][1]["state"][0]
    assert set(state) == {"name", "kind", "shape", "dtype", "count", "trainable", "tied_to"}


@pytest.mark.parametrize(
    ("module", "name", "code"),
    [
        ("dynamic", "BrokenInit", "construction_failed"),
        ("does_not_exist", "X", "import_failed"),
        ("tiny_lm", "LMConfig", "not_a_module"),
    ],
)
def test_unbuildable_models_fail_with_a_code(tmp_path, module, name, code):
    with pytest.raises(CaptureFailedError) as caught:
        inspect_model(tmp_path, module, name)
    assert caught.value.code == code


def test_malformed_capture_rejected(tmp_path):
    raw = json.loads(raw_capture(tmp_path, "mlp", "MLP", shape=[1, 2]))
    raw["modules"][0]["source"]["path"] = "../../etc/passwd"
    with pytest.raises(ValidationError):
        normalize(json.dumps(raw))
    with pytest.raises(ValidationError):
        normalize('{"capture_version": "9.9.9", "fatal": null}')
