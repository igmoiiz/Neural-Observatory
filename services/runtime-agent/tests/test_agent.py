import ast
import json
import subprocess
import sys

from observatory_agent import AGENT_SCRIPT


def test_environment_probe_writes_one_message(tmp_path):
    events = tmp_path / "events.jsonl"
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            str(AGENT_SCRIPT),
            "--task",
            "environment_probe",
            "--events-file",
            str(events),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    (line,) = events.read_text().splitlines()
    message = json.loads(line)
    assert message["type"] == "environment"
    payload = message["payload"]
    assert payload["interpreter"] and payload["python_version"].startswith("3.")
    assert isinstance(payload["frameworks"], dict)
    assert result.stdout == ""


def test_unknown_task_rejected(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            str(AGENT_SCRIPT),
            "--task",
            "shell",
            "--events-file",
            str(tmp_path / "e"),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode != 0


def test_agent_is_stdlib_only():
    tree = ast.parse(AGENT_SCRIPT.read_text())
    imported = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        node.module.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }
    assert imported <= set(sys.stdlib_module_names) | {"__future__"}
