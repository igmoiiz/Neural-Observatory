import json
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from event_schema import (
    EVENT_ADAPTER,
    EVENT_SCHEMA_VERSION,
    EventTooLargeError,
    NodeActivation,
    TraceCompleted,
    TrainingMetrics,
    parse_event,
)
from event_schema.schema_export import build_json_schema, schema_path

RUN = str(uuid4())


def envelope(event_type: str, payload: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    data = {
        "event_id": str(uuid4()),
        "run_id": RUN,
        "project_id": "p-1",
        "sequence": 0,
        "timestamp": "2026-12-07T12:00:00Z",
        "type": event_type,
        "payload": payload,
    }
    data.update(overrides)
    return data


METRICS = {"step": 10, "epoch": 1, "metrics": {"train/loss": 2.31, "lr": 3e-4}}
ACTIVATION = {
    "graph_id": "g-1",
    "node_id": "n-1",
    "summary": {"shape": ["batch", 16], "dtype": "float32", "numel": 64, "mean": 0.1},
}

VALID = [
    (
        "run.started",
        {
            "approval_id": "a-1",
            "command": ["python", "train.py"],
            "working_dir": "/work",
            "environment": {
                "interpreter": "/venv/bin/python",
                "python_version": "3.12.14",
                "frameworks": {"torch": "2.5.1"},
            },
        },
    ),
    ("run.stopped", {"reason": "cancelled", "exit_code": -15}),
    ("training.metrics", METRICS),
    ("node.activation", ACTIVATION),
    ("trace.completed", {"graph_id": "g-1", "is_complete": False, "limitation_count": 2}),
    ("trace.failed", {"error_code": "fx_unsupported", "message": "dynamic control flow"}),
    (
        "generation.step",
        {
            "call": 2,
            "input_shape": [1, 1],
            "last_input_ids": [14],
            "cache_tensors": [
                {"path": "output[1][0][0]", "shape": [1, 2, 4, 8], "dtype": "float32", "bytes": 256}
            ],
            "top": [{"token_id": 14, "probability": 0.19}],
        },
    ),
]


@pytest.mark.parametrize(("event_type", "payload"), VALID)
def test_valid_events_round_trip(event_type, payload):
    event = EVENT_ADAPTER.validate_python(envelope(event_type, payload))
    assert event.type == event_type
    assert event.schema_version == EVENT_SCHEMA_VERSION
    again = EVENT_ADAPTER.validate_json(EVENT_ADAPTER.dump_json(event))
    assert again == event


def test_discriminator_selects_payload_model():
    event = EVENT_ADAPTER.validate_python(envelope("training.metrics", METRICS))
    assert isinstance(event, TrainingMetrics)


def test_evidence_matches_event_kind():
    act = EVENT_ADAPTER.validate_python(envelope("node.activation", ACTIVATION))
    done = EVENT_ADAPTER.validate_python(
        envelope("trace.completed", {"graph_id": "g", "is_complete": True, "limitation_count": 0})
    )
    assert isinstance(act, NodeActivation) and act.evidence == "runtime"
    assert isinstance(done, TraceCompleted) and done.evidence == "traced"


def test_evidence_cannot_be_overridden():
    with pytest.raises(ValidationError):
        EVENT_ADAPTER.validate_python(envelope("training.metrics", METRICS, evidence="inferred"))


def test_payload_must_match_type():
    with pytest.raises(ValidationError):
        EVENT_ADAPTER.validate_python(envelope("training.metrics", ACTIVATION))


@pytest.mark.parametrize(
    "overrides",
    [
        {"type": "run.paused"},
        {"sequence": -1},
        {"sequence": True},
        {"timestamp": "2026-12-07T12:00:00"},
        {"run_id": "not-a-uuid"},
        {"project_id": ""},
        {"schema_version": "0.4.0"},
        {"schema_version": "1.0.0"},
        {"extra_field": 1},
    ],
)
def test_malformed_envelopes_rejected(overrides):
    with pytest.raises(ValidationError):
        EVENT_ADAPTER.validate_python(envelope("training.metrics", METRICS, **overrides))


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
def test_non_finite_metrics_are_reported_as_strings(value):
    payload = {"step": 1, "metrics": {"loss": value, "lr": 0.1}}
    event = EVENT_ADAPTER.validate_python(envelope("training.metrics", payload))
    assert event.payload.metrics == {"loss": value, "lr": 0.1}
    assert EVENT_ADAPTER.validate_json(EVENT_ADAPTER.dump_json(event)) == event


def test_activation_by_module_path():
    payload = {"module_path": "blocks.0.attn", "step": 3, "summary": ACTIVATION["summary"]}
    event = EVENT_ADAPTER.validate_python(envelope("node.activation", payload))
    assert event.payload.module_path == "blocks.0.attn" and event.payload.node_id is None
    with pytest.raises(ValidationError):
        EVENT_ADAPTER.validate_python(
            envelope("node.activation", {"step": 3, "summary": ACTIVATION["summary"]})
        )


def test_older_events_are_still_readable():
    old = envelope("training.metrics", METRICS, schema_version="0.1.0")
    assert EVENT_ADAPTER.validate_python(old).schema_version == "0.1.0"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "NaN", "infinity"])
def test_metrics_must_be_finite(bad):
    payload = {"step": 1, "metrics": {"loss": bad}}
    with pytest.raises(ValidationError):
        EVENT_ADAPTER.validate_python(envelope("training.metrics", payload))


def test_metrics_need_at_least_one_value():
    with pytest.raises(ValidationError):
        EVENT_ADAPTER.validate_python(envelope("training.metrics", {"step": 1, "metrics": {}}))


def test_tensor_summary_rejects_non_finite_stats_and_raw_values():
    bad_stat = {**ACTIVATION, "summary": {**ACTIVATION["summary"], "mean": float("nan")}}
    with pytest.raises(ValidationError):
        EVENT_ADAPTER.validate_python(envelope("node.activation", bad_stat))
    raw = {**ACTIVATION, "summary": {**ACTIVATION["summary"], "values": [0.1, 0.2]}}
    with pytest.raises(ValidationError):
        EVENT_ADAPTER.validate_python(envelope("node.activation", raw))


def test_parse_event_rejects_oversized_before_parsing():
    raw = json.dumps(envelope("training.metrics", METRICS))
    assert parse_event(raw).type == "training.metrics"
    with pytest.raises(EventTooLargeError):
        parse_event(raw, max_bytes=len(raw) - 1)
    with pytest.raises(EventTooLargeError):
        parse_event(b"x" * 100, max_bytes=10)


def test_parse_event_rejects_malformed_json():
    with pytest.raises(ValidationError):
        parse_event("{not json")


def test_committed_json_schema_matches_models():
    """Drift check (ADR 0004). Regenerate: uv run python -m event_schema.schema_export"""
    committed = json.loads(schema_path().read_text("utf-8"))
    assert committed == build_json_schema()
