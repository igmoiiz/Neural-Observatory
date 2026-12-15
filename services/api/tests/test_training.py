"""W5: approved training runs with telemetry, using a real fixture training script."""

import importlib.util
import json
import os
import re
import shutil
import sys
from pathlib import Path

import pytest

from event_schema import parse_event
from observatory_api.orm import ExecutionApproval
from observatory_api.runtime.capabilities import Enforcement, probe_capabilities
from observatory_api.runtime.config import ExecutionConfig

BASE = "/api/v1"
ROOT = Path(__file__).resolve().parents[3] / "tests" / "fixtures"
NET = "blocked" if probe_capabilities().network_block == Enforcement.ENFORCED else "unrestricted"
REQUIRED = os.environ.get("NEURAL_OBSERVATORY_REQUIRE_TORCH") == "1"
pytestmark = pytest.mark.skipif(
    not REQUIRED and importlib.util.find_spec("torch") is None,
    reason="install with: uv sync --group torch",
)


@pytest.fixture
def scanned(app, client, project, project_dir) -> dict:
    shutil.copytree(ROOT / "training", project_dir, dirs_exist_ok=True)
    shutil.copytree(ROOT / "pytorch_models", project_dir / "models", dirs_exist_ok=True)
    assert client.post(f"{BASE}/projects/{project['id']}/scan").status_code == 202
    app.state.scan_runner.wait_idle()
    return project


def request(arguments, **training) -> dict:
    return {
        "task": "training_run",
        "interpreter": sys.executable,
        "network": NET,
        "training": {"script_path": "train_tiny.py", "arguments": arguments, **training},
    }


def run(app, client, project, arguments, wait=True, **training) -> dict:
    url = f"{BASE}/projects/{project['id']}/approvals"
    approval = client.post(url, json=request(arguments, **training))
    assert approval.status_code == 201, approval.text
    created = client.post(f"{BASE}/runs", json={"approval_id": approval.json()["id"]}).json()
    assert client.post(f"{BASE}/runs/{created['id']}/start").status_code == 202
    if wait:
        app.state.run_supervisor.wait(created["id"], 120)
    return client.get(f"{BASE}/runs/{created['id']}").json()


def events(client, run_id, kind=None) -> list[dict]:
    params = {"limit": 2000} | ({"type": kind} if kind else {})
    items = client.get(f"{BASE}/runs/{run_id}/events", params=params).json()["items"]
    for item in items:
        parse_event(json.dumps(item))
    return items


def printed_losses(stdout: str) -> dict[int, float]:
    return {int(s): float(v) for s, v in re.findall(r"step (\d+) loss (\S+)", stdout)}


def test_disclosure_says_the_script_runs(client, scanned):
    url = f"{BASE}/projects/{scanned['id']}/approvals/preview"
    disclosure = client.post(url, json=request(["--steps", "3"])).json()
    assert "RUN THE PROJECT'S TRAINING SCRIPT" in disclosure["task_description"]
    assert "train_tiny.py" in disclosure["files_accessed"]
    assert disclosure["config"]["training"]["arguments"] == ["--steps", "3"]
    assert "-1" in disclosure["limits"]["gpu"]
    gpu = client.post(url, json=request([], allow_gpu=True)).json()
    assert "not limited" in gpu["limits"]["gpu"]
    unbounded = client.post(url, json=request([], stop_after_steps=None)).json()
    assert any("No step limit" in w for w in unbounded["warnings"])


@pytest.mark.parametrize(
    ("training", "code"),
    [
        ({"script_path": "models/mlp.py"}, "script_not_discovered"),
        ({"script_path": "../train_tiny.py"}, "script_not_discovered"),
        ({"arguments": ["--steps", "1\n--evil"]}, "validation_error"),
        ({"arguments": ["x"] * 65}, "validation_error"),
        ({"stop_after_steps": 0}, "validation_error"),
    ],
)
def test_bad_training_requests_rejected(client, scanned, training, code):
    body = request([])
    body["training"] |= training
    url = f"{BASE}/projects/{scanned['id']}/approvals/preview"
    assert client.post(url, json=body).json()["error"]["code"] == code


def test_reported_series_equals_what_the_script_printed(app, client, scanned):
    result = run(app, client, scanned, ["--steps", "6", "--sleep", "0.3"], activation_every=2)
    assert result["status"] == "succeeded", result
    steps = [e["payload"] for e in events(client, result["id"], "training.metrics")]
    assert [s["step"] for s in steps] == [1, 2, 3, 4, 5, 6]
    assert not any(s["sampled"] for s in steps)
    printed = printed_losses(result["stdout_tail"])
    assert {s["step"]: s["metrics"]["backward_value"] for s in steps} == printed
    assert all(s["metrics"]["lr"] == 0.01 for s in steps)
    telemetry = result["telemetry"]
    assert telemetry["summary"]["optimizer_steps"] == 6
    assert telemetry["summary"]["stopped_at_limit"] is False
    assert 0 <= telemetry["summary"]["hook_seconds"] < telemetry["summary"]["wall_seconds"]
    assert telemetry["model_modules"] == 5
    activations = events(client, result["id"], "node.activation")
    assert {a["payload"]["module_path"] for a in activations} == {
        "",
        "body",
        "body.0",
        "body.1",
        "head",
    }
    assert all(a["payload"]["summary"]["numel"] > 0 for a in activations)


def test_diverging_run_reports_nan(app, client, scanned):
    result = run(app, client, scanned, ["--steps", "30", "--lr", "1e9", "--sleep", "0.3"])
    assert result["status"] == "succeeded", result
    values = [
        e["payload"]["metrics"]["backward_value"]
        for e in events(client, result["id"], "training.metrics")
    ]
    assert values[-1] == "nan"
    assert isinstance(values[0], float)


def test_fast_run_is_sampled_but_ends_with_its_last_step(app, client, scanned):
    result = run(app, client, scanned, ["--steps", "400"], stop_after_steps=None)
    assert result["status"] == "succeeded", result
    steps = [e["payload"] for e in events(client, result["id"], "training.metrics")]
    assert steps[-1]["step"] == 400 and steps[-1]["sampled"] is True
    assert len(steps) < 400
    assert result["telemetry"]["summary"]["optimizer_steps"] == 400


def test_step_limit_stops_cleanly(app, client, scanned, project_dir):
    result = run(
        app,
        client,
        scanned,
        ["--steps", "50", "--save", "done.txt", "--workers", "2"],
        stop_after_steps=5,
    )
    assert result["status"] == "succeeded", result
    assert result["telemetry"]["summary"] == result["telemetry"]["summary"] | {
        "optimizer_steps": 5,
        "stopped_at_limit": True,
    }
    assert not (project_dir / "done.txt").exists()
    assert max(printed_losses(result["stdout_tail"])) == 4  # step 5 stopped before printing


def test_files_the_script_writes_are_listed(app, client, scanned, project_dir):
    result = run(app, client, scanned, ["--steps", "2", "--save", "out/done.txt"])
    assert result["status"] == "succeeded", result
    changed = result["telemetry"]["files_changed"]
    assert changed["created"] == ["out/done.txt"]
    assert changed["modified"] == [] and changed["deleted"] == []
    assert (project_dir / "out" / "done.txt").read_text() == "done\n"


def test_stop_mid_run(app, client, scanned):
    result = run(
        app,
        client,
        scanned,
        ["--steps", "1000", "--sleep", "0.2"],
        wait=False,
        stop_after_steps=None,
    )
    for _ in range(200):
        if events(client, result["id"], "training.metrics"):
            break
        app.state.run_supervisor.wait(result["id"], 0.1)
    assert client.post(f"{BASE}/runs/{result['id']}/stop").status_code == 202
    app.state.run_supervisor.wait(result["id"], 60)
    final = client.get(f"{BASE}/runs/{result['id']}").json()
    assert final["status"] == "cancelled"
    assert events(client, result["id"])[-1]["type"] == "run.stopped"


def test_telemetry_flood_is_dropped_not_fatal(app, client, scanned, project_dir):
    """A process writing far more telemetry than allowed is rate-limited, not failed."""
    flood = project_dir / "flood.py"
    flood.write_text(
        "import json, sys\n"
        "with open(sys.argv[1], 'a') as fh:\n"
        "    for i in range(3000):\n"
        "        payload = {'step': i, 'metrics': {'x': 1.0}}\n"
        "        message = {'type': 'training_step', 'payload': payload}\n"
        "        fh.write(json.dumps(message) + '\\n')\n"
    )
    body = request(["--steps", "1"])
    disclosure = client.post(f"{BASE}/projects/{scanned['id']}/approvals/preview", json=body).json()
    config = ExecutionConfig.model_validate(disclosure["config"]).model_copy(
        update={"command": [sys.executable, "-I", str(flood), "{events_file}"]}
    )
    with app.state.sessionmaker() as session:
        record = ExecutionApproval(
            project_id=scanned["id"],
            config_hash=config.config_hash(),
            config=config.model_dump_json(),
            disclosure="{}",
        )
        session.add(record)
        session.commit()
        approval_id = record.id
    created = client.post(f"{BASE}/runs", json={"approval_id": approval_id}).json()
    client.post(f"{BASE}/runs/{created['id']}/start")
    app.state.run_supervisor.wait(created["id"], 60)
    result = client.get(f"{BASE}/runs/{created['id']}").json()
    assert result["status"] == "succeeded", result
    kept = len(events(client, created["id"], "training.metrics"))
    assert kept + result["telemetry"]["dropped_messages"] == 3000
    assert 0 < kept < 3000


def test_activations_are_placed_only_on_a_matching_graph(app, client, scanned):
    def inspect(source_path: str, class_name: str) -> str:
        body = {
            "task": "structural_inspection",
            "interpreter": sys.executable,
            "network": NET,
            "inspection": {"source_path": source_path, "class_name": class_name, "inputs": []},
        }
        approval = client.post(f"{BASE}/projects/{scanned['id']}/approvals", json=body).json()
        created = client.post(f"{BASE}/runs", json={"approval_id": approval["id"]}).json()
        client.post(f"{BASE}/runs/{created['id']}/start")
        app.state.run_supervisor.wait(created["id"], 120)
        return client.get(f"{BASE}/runs/{created['id']}").json()["graph_record_id"]

    same = inspect("train_tiny.py", "Net")
    other = inspect("models/mlp.py", "MLP")  # not the model train_tiny.py trains
    result = run(app, client, scanned, ["--steps", "2"])
    url = f"{BASE}/runs/{result['id']}/activations"
    overlay = client.get(url, params={"graph": other}).json()
    assert overlay["matches"] is False and overlay["nodes"] == {}
    assert "differ" in overlay["reason"]
    matching = client.get(url, params={"graph": same}).json()
    assert matching["matches"] is True, matching["reason"]
    graph = client.get(f"{BASE}/graphs/{same}").json()
    paths = {n["id"]: n["qualified_path"] for n in graph["nodes"]}
    assert {paths[node] for node in matching["nodes"]} == {"", "body", "body.0", "body.1", "head"}
    runs = client.get(f"{BASE}/projects/{scanned['id']}/runs").json()
    assert [r["task"] for r in runs[:2]] == ["training_run", "structural_inspection"]
