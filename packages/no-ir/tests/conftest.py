"""Schema test data.

These graphs are hand-built to exercise the NO-IR schema. They are NOT golden
graphs extracted from a real model and must not be used as such. Every element
is labelled ``user_defined`` provenance accordingly.
"""

from datetime import UTC, datetime
from typing import Any

import pytest

from no_ir import (
    EvidenceKind,
    NodeKind,
    Provenance,
    edge_id,
    node_id,
)

CAPTURED_AT = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
MODEL = "schema-test-mlp"


def user_prov() -> dict[str, Any]:
    return Provenance(
        kind=EvidenceKind.USER_DEFINED,
        method="schema_test",
        adapter="no-ir-tests",
        adapter_version="0.1.0",
        captured_at=CAPTURED_AT,
    ).model_dump()


def make_node(path: str, category: str, **overrides: Any) -> dict[str, Any]:
    node = {
        "id": node_id(MODEL, NodeKind.MODULE, path),
        "id_stable": True,
        "kind": "module",
        "name": path or "root",
        "qualified_path": path,
        "operation": category.lower(),
        "category": category,
        "provenance": [user_prov()],
    }
    node.update(overrides)
    return node


@pytest.fixture(name="make_node")
def make_node_fixture():
    return make_node


@pytest.fixture
def graph_data() -> dict[str, Any]:
    """A 2-layer MLP-shaped schema test graph (root -> fc1 -> act -> fc2)."""
    root = make_node("", "Container")
    fc1 = make_node(
        "fc1",
        "Linear",
        parent_id=root["id"],
        inputs=[{"shape": ["batch", 2], "dtype": "float32"}],
        outputs=[{"shape": ["batch", 4], "dtype": "float32"}],
        parameters=[
            {"name": "weight", "shape": [4, 2], "count": 8, "trainable": True},
            {"name": "bias", "shape": [4], "count": 4, "trainable": True},
        ],
    )
    act = make_node(
        "act",
        "Activation",
        parent_id=root["id"],
        inputs=[{"shape": ["batch", 4]}],
        outputs=[{"shape": ["batch", 4]}],
        attributes={"function": "tanh"},
    )
    fc2 = make_node(
        "fc2",
        "Linear",
        parent_id=root["id"],
        inputs=[{"shape": ["batch", 4]}],
        outputs=[{"shape": ["batch", 1]}],
    )

    def edge(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": edge_id(a["id"], 0, b["id"], 0),
            "source": a["id"],
            "target": b["id"],
            "source_slot": 0,
            "target_slot": 0,
            "tensor": {"shape": ["batch", 4], "dtype": "float32"},
            "provenance": [user_prov()],
        }

    return {
        "id": "g-schema-test-mlp",
        "project_id": "p-schema-test",
        "model_id": MODEL,
        "framework": "pytorch",
        "framework_version": None,
        "level": "model",
        "nodes": [root, fc1, act, fc2],
        "edges": [edge(fc1, act), edge(act, fc2)],
        "metadata": {"purpose": "schema test data, not a golden graph"},
    }
