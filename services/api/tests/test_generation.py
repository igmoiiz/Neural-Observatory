"""W6: observing a project's own generation loop (KV cache, sampling, attention)."""

import importlib.util
import json
import os
import re
import shutil
import sys
from pathlib import Path

import pytest

from event_schema import parse_event
from observatory_api.runtime.capabilities import Enforcement, probe_capabilities

BASE = "/api/v1"
ROOT = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "generation"
NET = "blocked" if probe_capabilities().network_block == Enforcement.ENFORCED else "unrestricted"
REQUIRED = os.environ.get("NEURAL_OBSERVATORY_REQUIRE_TORCH") == "1"
pytestmark = pytest.mark.skipif(
    not REQUIRED and importlib.util.find_spec("torch") is None,
    reason="install with: uv sync --group torch",
)


@pytest.fixture
def scanned(app, client, project, project_dir) -> dict:
    shutil.copytree(ROOT, project_dir, dirs_exist_ok=True)
    vocab = {f"tok{i}": i for i in range(20)}
    (project_dir / "vocab.json").write_text(json.dumps(vocab))
    assert client.post(f"{BASE}/projects/{project['id']}/scan").status_code == 202
    app.state.scan_runner.wait_idle()
    return project


def request(arguments, **generation) -> dict:
    return {
        "task": "generation_trace",
        "interpreter": sys.executable,
        "network": NET,
        "generation": {"script_path": "generate_tiny.py", "arguments": arguments, **generation},
    }


def run(app, client, project, arguments, **generation) -> dict:
    approval = client.post(
        f"{BASE}/projects/{project['id']}/approvals", json=request(arguments, **generation)
    )
    assert approval.status_code == 201, approval.text
    created = client.post(f"{BASE}/runs", json={"approval_id": approval.json()["id"]}).json()
    assert client.post(f"{BASE}/runs/{created['id']}/start").status_code == 202
    app.state.run_supervisor.wait(created["id"], 120)
    return client.get(f"{BASE}/runs/{created['id']}").json()


def steps(client, run_id) -> list[dict]:
    params = {"type": "generation.step", "limit": 2000}
    items = client.get(f"{BASE}/runs/{run_id}/events", params=params).json()["items"]
    for item in items:
        parse_event(json.dumps(item))
    return [i["payload"] for i in items]


def generated(stdout: str) -> list[int]:
    return [int(t) for t in re.search(r"generated (\S+)", stdout).group(1).split(",")]


def test_disclosure(client, scanned):
    url = f"{BASE}/projects/{scanned['id']}/approvals/preview"
    d = client.post(url, json=request(["--tokens", "3"], vocab_file="vocab.json")).json()
    assert "RUN THE PROJECT'S GENERATION SCRIPT" in d["task_description"]
    assert "Token labels are read from vocab.json" in d["files_accessed"]
    assert "first 4 calls" in d["telemetry_collected"]
    bad = client.post(url, json=request([], vocab_file="../vocab.json")).json()
    assert bad["error"]["code"] == "invalid_vocab_file"


def test_kv_cache_run(app, client, scanned):
    result = run(app, client, scanned, ["--tokens", "4"], vocab_file="vocab.json")
    assert result["status"] == "succeeded", result
    observed = steps(client, result["id"])
    tokens = generated(result["stdout_tail"])
    assert [s["call"] for s in observed] == [1, 2, 3, 4]
    # Prefill sees the prompt; every later call sees only the token chosen last.
    assert observed[0]["last_input_ids"] == tokens[:3]
    assert [s["last_input_ids"] for s in observed[1:]] == [[t] for t in tokens[3:6]]
    # Two layers x (K, V), growing by one position per call.
    for i, s in enumerate(observed):
        assert len(s["cache_tensors"]) == 4
        assert {tuple(c["shape"]) for c in s["cache_tensors"]} == {(1, 2, 3 + i, 8)}
        assert sum(c["bytes"] for c in s["cache_tensors"]) == 4 * 2 * (3 + i) * 8 * 4
    # The project's sampler picked the argmax, so the top token is what it chose.
    assert [s["top"][0]["token_id"] for s in observed] == tokens[3:]

    attention = client.get(f"{BASE}/runs/{result['id']}/attention").json()
    calls = {(m["call"], m["module_path"]): m for m in attention["maps"]}
    assert set(calls) == {(c, f"layers.{layer}") for c in (1, 2, 3, 4) for layer in (0, 1)}
    prefill = calls[(1, "layers.0")]
    assert (prefill["heads"], prefill["query_length"], prefill["key_length"]) == (2, 3, 3)
    for head in prefill["probabilities"]:
        assert head[0][1:] == [0.0, 0.0]  # causal: the first token sees only itself
        assert all(abs(sum(row) - 1) < 1e-3 for row in head)
    assert calls[(2, "layers.0")]["query_length"] == 1
    assert calls[(2, "layers.0")]["key_length"] == 4

    labels = client.get(f"{BASE}/runs/{result['id']}/tokens").json()
    assert labels["labels"][str(tokens[3])] == f"tok{tokens[3]}"
    assert result["telemetry"]["summary"]["model_calls"] == 4


def test_without_cache_same_tokens_and_probabilities(app, client, scanned):
    cached = run(app, client, scanned, ["--tokens", "4"])
    full = run(app, client, scanned, ["--tokens", "4", "--no-cache"])
    assert generated(cached["stdout_tail"]) == generated(full["stdout_tail"])
    a, b = steps(client, cached["id"]), steps(client, full["id"])
    assert [s["input_shape"] for s in b] == [[1, 3], [1, 4], [1, 5], [1, 6]]
    for x, y in zip(a, b, strict=True):
        assert x["top"][0]["token_id"] == y["top"][0]["token_id"]
        assert abs(x["top"][0]["probability"] - y["top"][0]["probability"]) < 1e-5


def test_sdpa_attention_is_recomputed_once(app, client, scanned):
    result = run(app, client, scanned, ["--tokens", "2", "--sdpa"], attention_calls=1)
    maps = client.get(f"{BASE}/runs/{result['id']}/attention").json()["maps"]
    assert {(m["module_path"], m["source"]) for m in maps} == {
        ("layers.0", "scaled_dot_product_attention"),
        ("layers.1", "scaled_dot_product_attention"),
    }
    for head in maps[0]["probabilities"]:
        assert head[0][1:] == [0.0, 0.0]


def test_call_limit_stops_cleanly(app, client, scanned):
    result = run(app, client, scanned, ["--tokens", "50"], max_model_calls=3, attention_calls=0)
    assert result["status"] == "succeeded", result
    assert [s["call"] for s in steps(client, result["id"])] == [1, 2, 3]
    assert result["telemetry"]["summary"]["stopped_at_limit"] is True
    assert "generated" not in (result["stdout_tail"] or "")
    assert client.get(f"{BASE}/runs/{result['id']}/attention").json()["maps"] == []


def test_no_vocab_means_no_labels(app, client, scanned):
    result = run(app, client, scanned, ["--tokens", "1"], attention_calls=0)
    assert client.get(f"{BASE}/runs/{result['id']}/tokens").json() == {"labels": {}, "source": None}
