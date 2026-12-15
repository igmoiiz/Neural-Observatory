"""W3 flow: scan -> preview -> approve -> run -> stored NO-IR graph, with a real process."""

import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from event_schema import parse_event
from observatory_api.runtime.capabilities import Enforcement, probe_capabilities

BASE = "/api/v1"
MODELS = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "pytorch_models"
BLOCKED = probe_capabilities().network_block == Enforcement.ENFORCED
NET = "blocked" if BLOCKED else "unrestricted"
REQUIRED = os.environ.get("NEURAL_OBSERVATORY_REQUIRE_TORCH") == "1"
needs_torch = pytest.mark.skipif(
    not REQUIRED and importlib.util.find_spec("torch") is None,
    reason="install with: uv sync --group torch",
)

LM = {
    "source_path": "tiny_lm.py",
    "class_name": "TinyLM",
    "arguments": {
        "config": {
            "$construct": {
                "source_path": "tiny_lm.py",
                "class_name": "LMConfig",
                "arguments": {"$config": {"file": "config.yaml", "key": "model"}},
            }
        }
    },
    "inputs": [{"shape": [1, 4], "dtype": "int64"}],
}


@pytest.fixture
def scanned(app, client, project, project_dir) -> dict:
    shutil.copytree(MODELS, project_dir, dirs_exist_ok=True)
    (project_dir / ".env").write_text("SECRET=1")
    assert client.post(f"{BASE}/projects/{project['id']}/scan").status_code == 202
    app.state.scan_runner.wait_idle()
    return project


def body(inspection=None, **extra) -> dict:
    return {
        "task": "structural_inspection",
        "interpreter": sys.executable,
        "network": NET,
        "inspection": inspection or LM,
        **extra,
    }


def preview(client, project, **kwargs):
    return client.post(f"{BASE}/projects/{project['id']}/approvals/preview", json=body(**kwargs))


def run(app, client, project, inspection=None) -> dict:
    approval = client.post(f"{BASE}/projects/{project['id']}/approvals", json=body(inspection))
    assert approval.status_code == 201, approval.text
    created = client.post(f"{BASE}/runs", json={"approval_id": approval.json()["id"]}).json()
    assert client.post(f"{BASE}/runs/{created['id']}/start").status_code == 202
    app.state.run_supervisor.wait(created["id"], 120)
    return client.get(f"{BASE}/runs/{created['id']}").json()


def event_types(client, run_id):
    events = client.get(f"{BASE}/runs/{run_id}/events").json()["items"]
    for event in events:
        parse_event(json.dumps(event))
    return [e["type"] for e in events], events


def test_preview_discloses_code_execution_and_resolved_arguments(client, scanned):
    response = preview(client, scanned)
    assert response.status_code == 200, response.text
    disclosure = response.json()
    assert "IMPORT AND RUN PROJECT CODE" in disclosure["task_description"]
    assert any("executes the project's own code" in w for w in disclosure["warnings"])
    assert "config.yaml (key 'model')" in disclosure["files_accessed"]
    recipe = disclosure["config"]["recipe"]
    construct = recipe["arguments"]["config"]["$construct"]
    assert construct["module"] == "tiny_lm" and construct["arguments"]["d_model"] == 16
    assert recipe["config_sources"][0]["sha256"]
    assert "ignored" not in json.dumps(disclosure)  # only the named key is read into the recipe


def test_approval_must_match_the_preview(client, scanned, project_dir):
    shown = preview(client, scanned).json()["config_hash"]
    url = f"{BASE}/projects/{scanned['id']}/approvals"
    config = project_dir / "config.yaml"
    config.write_text(config.read_text().replace("n_layers: 2", "n_layers: 3"))
    changed = client.post(url, json=body(), params={"expected_hash": shown})
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "approval_changed"
    again = preview(client, scanned).json()["config_hash"]
    assert client.post(url, json=body(), params={"expected_hash": again}).status_code == 201


def test_scan_is_required_first(client, project):
    assert preview(client, project).json()["error"]["code"] == "scan_required"


def patched(**changes) -> dict:
    return {**LM, **changes}


@pytest.mark.parametrize(
    ("inspection", "code"),
    [
        (patched(class_name="Missing"), "target_not_discovered"),
        (patched(class_name="LMConfig"), "target_not_discovered"),
        (patched(source_path="../x.py"), "target_not_discovered"),
        (
            patched(
                arguments={"a": {"$construct": {"source_path": "os.py", "class_name": "system"}}}
            ),
            "target_not_discovered",
        ),
        (patched(arguments={"a": {"$eval": "1"}}), "invalid_arguments"),
        (patched(arguments={"a": {"$config": {"file": "../x.yaml"}}}), "invalid_config_file"),
        (patched(arguments={"a": {"$config": {"file": ".env"}}}), "invalid_config_file"),
        (patched(arguments={"a": {"$config": {"file": "mlp.py"}}}), "invalid_config_file"),
        (
            patched(arguments={"a": {"$config": {"file": "config.yaml", "key": "nope"}}}),
            "invalid_config_file",
        ),
        (patched(arguments={"a": "x" * 20_000}), "recipe_too_large"),
        (patched(inputs=[{"shape": [0], "dtype": "int64"}]), "validation_error"),
        (patched(inputs=[{"shape": [1], "dtype": "object"}]), "validation_error"),
        (patched(module="os"), "validation_error"),
    ],
)
def test_unsafe_or_unknown_targets_rejected(client, scanned, inspection, code):
    assert preview(client, scanned, inspection=inspection).json()["error"]["code"] == code


def test_task_and_inspection_must_match(client, scanned):
    url = f"{BASE}/projects/{scanned['id']}/approvals/preview"
    for request in (body() | {"task": "environment_probe"}, body() | {"inspection": None}):
        assert client.post(url, json=request).json()["error"]["code"] == "validation_error"


@needs_torch
def test_inspection_run_stores_a_graph(app, client, scanned):
    result = run(app, client, scanned)
    assert result["status"] == "succeeded", result
    types, events = event_types(client, result["id"])
    assert types == ["run.started", "trace.completed", "run.stopped"]
    graph = client.get(f"{BASE}/graphs/{result['graph_record_id']}").json()
    assert events[1]["payload"]["graph_id"] == graph["id"]
    assert graph["project_id"] == scanned["id"]
    assert graph["metadata"]["total_parameters"] == 7072
    assert graph["metadata"]["config_sources"][0]["file"] == "config.yaml"
    assert graph["is_complete"] is False
    listed = client.get(f"{BASE}/projects/{scanned['id']}/graphs").json()["items"]
    assert [g["id"] for g in listed] == [result["graph_record_id"]]


@needs_torch
def test_failed_construction_reports_trace_failed(app, client, scanned):
    target = {"source_path": "dynamic.py", "class_name": "BrokenInit"}
    result = run(app, client, scanned, target)
    assert result["status"] == "failed" and result["error_code"] == "construction_failed"
    assert "cannot build this model" in result["error_message"]
    assert result["graph_record_id"] is None
    types, _ = event_types(client, result["id"])
    assert types == ["run.started", "trace.failed", "run.stopped"]


@needs_torch
def test_gpu_is_hidden_from_the_run(app, client, scanned, project_dir):
    (project_dir / "gpu.py").write_text(
        "import torch\n\n\nclass Gpu(torch.nn.Module):\n"
        "    def __init__(self):\n        super().__init__()\n"
        "        raise RuntimeError(f'cuda={torch.cuda.is_available()}')\n"
    )
    client.post(f"{BASE}/projects/{scanned['id']}/scan")
    app.state.scan_runner.wait_idle()
    result = run(app, client, scanned, {"source_path": "gpu.py", "class_name": "Gpu"})
    assert "cuda=False" in result["error_message"]
