import json

import pytest
from pydantic import ValidationError

from no_ir import (
    ROOT_PATH,
    SCHEMA_VERSION,
    ArchitectureGraph,
    NodeKind,
    edge_id,
    is_readable,
    node_id,
)
from no_ir.schema_export import build_json_schema, schema_path

# ------------------------------------------------------------------------ IDs


def test_node_id_is_deterministic():
    assert node_id("m", NodeKind.MODULE, "enc.0") == node_id("m", NodeKind.MODULE, "enc.0")


def test_node_id_depends_on_every_input():
    base = node_id("m", NodeKind.MODULE, "enc.0")
    assert base != node_id("m2", NodeKind.MODULE, "enc.0")
    assert base != node_id("m", NodeKind.OP, "enc.0")
    assert base != node_id("m", NodeKind.MODULE, "enc.1")


def test_root_module_uses_reserved_path():
    assert node_id("m", NodeKind.MODULE, "") == node_id("m", NodeKind.MODULE, ROOT_PATH)


def test_node_id_rejects_empty_model():
    with pytest.raises(ValueError):
        node_id("", NodeKind.MODULE, "x")


def test_edge_id_depends_on_slots_and_direction():
    a, b = "n-a", "n-b"
    assert edge_id(a, 0, b, 0) == edge_id(a, 0, b, 0)
    assert edge_id(a, 0, b, 0) != edge_id(a, 1, b, 0)
    assert edge_id(a, 0, b, 0) != edge_id(b, 0, a, 0)
    assert edge_id(a, None, b, None) != edge_id(a, 0, b, 0)


# -------------------------------------------------------------------- versions


@pytest.mark.parametrize(
    ("graph", "reader", "ok"),
    [
        ("0.1.0", "0.1.0", True),
        ("0.1.5", "0.1.0", True),
        ("0.0.9", "0.1.0", True),
        ("0.2.0", "0.1.0", False),
        ("1.0.0", "0.1.0", False),
    ],
)
def test_compatibility_rule(graph, reader, ok):
    assert is_readable(graph, reader) is ok


@pytest.mark.parametrize("version", ["0.2.0", "1.0.0", "0.1", "v0.1.0", "01.0.0"])
def test_graph_rejects_unreadable_or_malformed_version(graph_data, version):
    graph_data["schema_version"] = version
    with pytest.raises(ValidationError):
        ArchitectureGraph.model_validate(graph_data)


# ---------------------------------------------------------------- JSON Schema


def test_committed_json_schema_matches_models():
    """Drift check (ADR 0004). Regenerate: uv run python -m no_ir.schema_export"""
    committed = json.loads(schema_path().read_text("utf-8"))
    assert committed == build_json_schema()


def test_json_schema_is_versioned():
    schema = build_json_schema()
    assert schema["$id"] == f"no-ir-{SCHEMA_VERSION}.schema.json"
    assert {"nodes", "edges", "provenance"} & set(json.dumps(schema).split('"'))
