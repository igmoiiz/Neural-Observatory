import copy
from typing import Any

import pytest
from pydantic import ValidationError

from no_ir import ArchitectureGraph, find_graph_issues

from .conftest import make_node


def build(data: dict[str, Any]) -> ArchitectureGraph:
    return ArchitectureGraph.model_validate(data)


def assert_rejected(data: dict[str, Any], fragment: str) -> None:
    with pytest.raises(ValidationError) as excinfo:
        build(data)
    assert fragment in str(excinfo.value)


def test_valid_graph_builds_and_has_no_issues(graph_data):
    graph = build(graph_data)
    assert find_graph_issues(graph) == []
    assert graph.schema_version == "0.1.0"
    assert len(graph.nodes) == 4 and len(graph.edges) == 2


def test_is_complete_defaults_to_false(graph_data):
    assert build(graph_data).is_complete is False


def test_json_round_trip_is_lossless(graph_data):
    graph = build(graph_data)
    again = ArchitectureGraph.model_validate_json(graph.model_dump_json())
    assert again == graph


def test_duplicate_node_id_rejected(graph_data):
    graph_data["nodes"].append(copy.deepcopy(graph_data["nodes"][1]))
    assert_rejected(graph_data, "duplicate_node_id")


def test_duplicate_edge_id_rejected(graph_data):
    graph_data["edges"].append(copy.deepcopy(graph_data["edges"][0]))
    assert_rejected(graph_data, "duplicate_edge_id")


def test_dangling_edge_rejected(graph_data):
    graph_data["edges"][0]["target"] = "n-missing"
    assert_rejected(graph_data, "dangling_edge")


def test_slot_out_of_range_rejected(graph_data):
    graph_data["edges"][0]["source_slot"] = 3
    assert_rejected(graph_data, "slot_out_of_range")


def test_slot_unchecked_when_tensors_undeclared(graph_data):
    graph_data["nodes"][2]["inputs"] = []
    graph_data["edges"][0]["target_slot"] = 5
    build(graph_data)


def test_dangling_parent_rejected(graph_data):
    graph_data["nodes"][1]["parent_id"] = "n-missing"
    assert_rejected(graph_data, "dangling_parent")


def test_parent_cycle_rejected(graph_data):
    root, fc1 = graph_data["nodes"][0], graph_data["nodes"][1]
    root["parent_id"] = fc1["id"]
    assert_rejected(graph_data, "parent_cycle")


def test_self_parent_rejected(graph_data):
    node = graph_data["nodes"][1]
    node["parent_id"] = node["id"]
    assert_rejected(graph_data, "own parent")


def test_complete_with_limitations_rejected(graph_data):
    graph_data["is_complete"] = True
    graph_data["limitations"] = [{"code": "dynamic_control_flow", "message": "branch on input"}]
    assert_rejected(graph_data, "complete_with_limitations")


def test_partial_graph_with_limitations_accepted(graph_data):
    node = graph_data["nodes"][2]
    graph_data["limitations"] = [
        {
            "code": "missing_shape",
            "message": "no shape",
            "target_kind": "node",
            "target_id": node["id"],
        },
        {
            "code": "other",
            "message": "edge note",
            "target_kind": "edge",
            "target_id": graph_data["edges"][0]["id"],
        },
    ]
    assert len(build(graph_data).limitations) == 2


def test_limitation_target_must_exist(graph_data):
    graph_data["limitations"] = [
        {"code": "other", "message": "x", "target_kind": "node", "target_id": "n-missing"}
    ]
    assert_rejected(graph_data, "dangling_limitation")


@pytest.mark.parametrize(
    "limitation",
    [
        {"code": "other", "message": "x", "target_kind": "graph", "target_id": "n-1"},
        {"code": "other", "message": "x", "target_kind": "node"},
        {"code": "not_a_code", "message": "x"},
    ],
)
def test_malformed_limitation_rejected(graph_data, limitation):
    graph_data["limitations"] = [limitation]
    with pytest.raises(ValidationError):
        build(graph_data)


def test_node_requires_provenance(graph_data):
    graph_data["nodes"][1]["provenance"] = []
    assert_rejected(graph_data, "provenance")


def test_edge_requires_provenance(graph_data):
    del graph_data["edges"][0]["provenance"]
    assert_rejected(graph_data, "provenance")


def test_unknown_field_rejected(graph_data):
    graph_data["nodes"][1]["evidence"] = "static"
    assert_rejected(graph_data, "evidence")


def test_unknown_category_rejected_custom_allowed(graph_data):
    graph_data["nodes"][2]["category"] = "Swish"
    assert_rejected(graph_data, "unknown category")
    graph_data["nodes"][2]["category"] = "custom:Swish"
    build(graph_data)
    graph_data["nodes"][2]["category"] = "custom:"
    assert_rejected(graph_data, "unknown category")


@pytest.mark.parametrize("confidence", [-0.1, 1.5])
def test_confidence_bounds(graph_data, confidence):
    graph_data["nodes"][1]["confidence"] = confidence
    with pytest.raises(ValidationError):
        build(graph_data)


def test_attributes_must_be_json(graph_data):
    graph_data["nodes"][2]["attributes"] = {"tensor": object()}
    with pytest.raises(ValidationError):
        build(graph_data)


def test_metadata_must_be_json(graph_data):
    graph_data["metadata"] = {"bad": {1, 2}}
    with pytest.raises(ValidationError):
        build(graph_data)


def test_models_are_immutable(graph_data):
    graph = build(graph_data)
    with pytest.raises(ValidationError):
        graph.is_complete = True  # type: ignore[misc]


def test_multiple_provenance_kinds_on_one_node(graph_data):
    node = graph_data["nodes"][1]
    node["provenance"].append(
        {
            "kind": "static",
            "method": "ast",
            "adapter": "pytorch",
            "adapter_version": "0.0.1",
            "source": {"path": "model/mlp.py", "line_start": 10},
            "captured_at": "2026-12-07T12:00:00Z",
        }
    )
    kinds = {p.kind.value for p in build(graph_data).nodes[1].provenance}
    assert kinds == {"user_defined", "static"}


def test_make_node_helper_ids_are_distinct():
    assert make_node("a", "Linear")["id"] != make_node("b", "Linear")["id"]
