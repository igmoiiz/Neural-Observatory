"""W2 runtime approval, isolation and supervision tests.

Every isolation claim in IsolationCapabilities is checked against real process
behaviour on the machine running the tests (Windows locally, Linux in CI).
"""

import hashlib
import json
import os
import socket
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from event_schema import parse_event
from observatory_api.orm import ExecutionApproval, ExecutionRun
from observatory_api.runtime.capabilities import Enforcement, probe_capabilities
from observatory_api.runtime.config import ExecutionConfig, NetworkPolicy, Task

BASE = "/api/v1"
CAPS = probe_capabilities()
NET = "blocked" if CAPS.network_block == Enforcement.ENFORCED else "unrestricted"


def pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        from observatory_api.runtime.win_job import pid_alive as alive

        return alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:  # reaped zombie check
        with open(f"/proc/{pid}/stat") as fh:
            return fh.read().split()[2] != "Z"
    except OSError:
        return True


def wait_dead(pid: int, seconds: float = 10.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if not pid_alive(pid):
            return True
        time.sleep(0.1)
    return False


def script(project_dir: Path, name: str, body: str) -> Path:
    path = project_dir / name
    path.write_text(textwrap.dedent(body), encoding="utf-8")
    return path


def approve_command(app, project: dict, argv: list[str], **overrides) -> str:
    """Insert an approval for a server-side test command (bypasses the task enum on purpose)."""
    config = ExecutionConfig(
        project_id=project["id"],
        project_root=project["root_path"],
        task=Task.ENVIRONMENT_PROBE,
        interpreter=sys.executable,
        working_dir=project["root_path"],
        command=argv,
        timeout_seconds=overrides.get("timeout_seconds", 30),
        memory_mb=overrides.get("memory_mb", 1024),
        max_processes=overrides.get("max_processes", 16),
        network=NetworkPolicy(overrides.get("network", NET)),
        isolation=CAPS,
    )
    with app.state.sessionmaker() as session:
        record = ExecutionApproval(
            project_id=project["id"],
            config_hash=config.config_hash(),
            config=config.model_dump_json(),
            disclosure="{}",
        )
        session.add(record)
        session.commit()
        return record.id


def run_to_end(app, client, approval_id: str, wait: bool = True) -> dict:
    run = client.post(f"{BASE}/runs", json={"approval_id": approval_id}).json()
    started = client.post(f"{BASE}/runs/{run['id']}/start")
    assert started.status_code == 202, started.text
    if wait:
        app.state.run_supervisor.wait(run["id"], 60)
    return client.get(f"{BASE}/runs/{run['id']}").json()


def py(path: Path, *args: str) -> list[str]:
    return [sys.executable, "-I", str(path), *args]


# ------------------------------------------------------------ approval flow


def probe_request(interpreter: str = sys.executable, network: str = NET) -> dict:
    return {"task": "environment_probe", "interpreter": interpreter, "network": network}


def test_capabilities_endpoint(client):
    body = client.get(f"{BASE}/runtime/capabilities").json()
    assert body == CAPS.model_dump(mode="json")
    assert "trusted code only" in body["summary"].lower()


def test_preview_discloses_everything_and_creates_nothing(app, client, project):
    response = client.post(
        f"{BASE}/projects/{project['id']}/approvals/preview", json=probe_request()
    )
    assert response.status_code == 200, response.text
    d = response.json()
    assert d["config"]["command"][0] == sys.executable
    assert "-I" in d["config"]["command"]
    assert d["config_hash"] and d["task_description"] and d["telemetry_collected"]
    assert set(d["limits"]) == {"timeout", "memory", "processes", "gpu"}
    assert "PATH" in d["environment_variables"]
    assert any("trusted code only" in w.lower() for w in d["warnings"])
    with app.state.sessionmaker() as session:
        assert session.query(ExecutionApproval).count() == 0


def test_network_block_cannot_be_requested_where_unenforceable(client, project):
    response = client.post(
        f"{BASE}/projects/{project['id']}/approvals/preview",
        json=probe_request(network="blocked"),
    )
    if CAPS.network_block == Enforcement.ENFORCED:
        assert response.status_code == 200
    else:
        assert response.json()["error"]["code"] == "network_block_unavailable"


@pytest.mark.parametrize(
    ("patch", "code"),
    [
        ({"interpreter": "python"}, "invalid_interpreter"),
        ({"interpreter": "C:/definitely/missing/python.exe"}, "invalid_interpreter"),
        ({"working_dir": "../outside"}, "validation_error"),
        ({"working_dir": "missing-dir"}, "invalid_working_dir"),
        ({"task": "run_anything"}, "validation_error"),
        ({"command": ["rm", "-rf", "/"]}, "validation_error"),
        ({"max_processes": 1}, "validation_error"),
    ],
)
def test_invalid_requests_rejected(client, project, patch, code):
    body = probe_request() | patch
    response = client.post(f"{BASE}/projects/{project['id']}/approvals/preview", json=body)
    assert response.json()["error"]["code"] == code


def test_environment_probe_end_to_end(app, client, project):
    approval = client.post(f"{BASE}/projects/{project['id']}/approvals", json=probe_request())
    assert approval.status_code == 201, approval.text
    run = run_to_end(app, client, approval.json()["id"])
    assert run["status"] == "succeeded", run
    assert run["exit_code"] == 0 and run["stop_reason"] == "completed"
    assert run["isolation"] == CAPS.model_dump(mode="json")
    events = client.get(f"{BASE}/runs/{run['id']}/events").json()["items"]
    assert [e["type"] for e in events] == ["run.started", "run.stopped"]
    assert [e["sequence"] for e in events] == [0, 1]
    for e in events:
        parse_event(json.dumps(e))
    env = events[0]["payload"]["environment"]
    assert env["python_version"] == ".".join(map(str, sys.version_info[:3]))
    assert events[0]["payload"]["approval_id"] == approval.json()["id"]
    replay = client.get(f"{BASE}/runs/{run['id']}/events", params={"after": 0}).json()
    assert [e["sequence"] for e in replay["items"]] == [1]


def test_hash_of_approvals_without_a_recipe_is_unchanged(app, project):
    """Approvals stored before recipes existed have no such key and must still verify."""
    approval_id = approve_command(app, project, [sys.executable, "-c", "pass"])
    with app.state.sessionmaker() as session:
        record = session.get(ExecutionApproval, approval_id)
        old = json.loads(record.config)
        del old["recipe"], old["training"], old["generation"]
        assert ExecutionConfig.model_validate(old).config_hash() == record.config_hash
        canonical = json.dumps(old, sort_keys=True, separators=(",", ":"))
        assert hashlib.sha256(canonical.encode()).hexdigest() == record.config_hash


def test_tampered_approval_refused(app, client, project):
    approval_id = client.post(
        f"{BASE}/projects/{project['id']}/approvals", json=probe_request()
    ).json()["id"]
    with app.state.sessionmaker() as session:
        record = session.get(ExecutionApproval, approval_id)
        config = json.loads(record.config)
        config["command"] = [sys.executable, "-c", "print('swapped')"]
        record.config = json.dumps(config)
        session.commit()
    run = client.post(f"{BASE}/runs", json={"approval_id": approval_id}).json()
    response = client.post(f"{BASE}/runs/{run['id']}/start")
    assert response.json()["error"]["code"] == "approval_tampered"


def test_weaker_isolation_than_approved_refused(app, client, project):
    approval_id = client.post(
        f"{BASE}/projects/{project['id']}/approvals", json=probe_request()
    ).json()["id"]
    weaker = CAPS.model_copy(update={"kill_process_tree": Enforcement.NOT_ENFORCED})
    app.state.run_supervisor._capabilities = lambda: weaker
    run = client.post(f"{BASE}/runs", json={"approval_id": approval_id}).json()
    response = client.post(f"{BASE}/runs/{run['id']}/start")
    assert response.json()["error"]["code"] == "isolation_weaker_than_approved"


# ------------------------------------------------------------ supervision

SPAWNER = """
    import subprocess, sys, time
    child = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(120)"])
    open(sys.argv[1], "w").write(str(child.pid))
    time.sleep(120)
"""


def test_timeout_kills_whole_process_tree(app, client, project, project_dir, tmp_path):
    pid_file = tmp_path / "child.pid"
    path = script(project_dir, "spawner.py", SPAWNER)
    approval = approve_command(app, project, py(path, str(pid_file)), timeout_seconds=3)
    run = run_to_end(app, client, approval)
    assert run["status"] == "timeout" and run["stop_reason"] == "timeout"
    assert wait_dead(int(pid_file.read_text()))


def test_stop_kills_whole_process_tree(app, client, project, project_dir, tmp_path):
    pid_file = tmp_path / "child.pid"
    path = script(project_dir, "spawner.py", SPAWNER)
    approval = approve_command(app, project, py(path, str(pid_file)), timeout_seconds=120)
    run = run_to_end(app, client, approval, wait=False)
    deadline = time.monotonic() + 20
    while not pid_file.exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    assert client.post(f"{BASE}/runs/{run['id']}/stop").status_code == 202
    app.state.run_supervisor.wait(run["id"], 30)
    final = client.get(f"{BASE}/runs/{run['id']}").json()
    assert final["status"] == "cancelled"
    assert wait_dead(int(pid_file.read_text()))
    events = client.get(f"{BASE}/runs/{run['id']}/events").json()["items"]
    assert events[-1]["payload"]["reason"] == "cancelled"


def test_only_one_active_run_and_no_delete_while_active(
    app, client, project, project_dir, tmp_path
):
    path = script(project_dir, "spawner.py", SPAWNER)
    approval = approve_command(app, project, py(path, str(tmp_path / "p")), timeout_seconds=60)
    first = run_to_end(app, client, approval, wait=False)
    second = client.post(f"{BASE}/runs", json={"approval_id": approval}).json()
    assert (
        client.post(f"{BASE}/runs/{second['id']}/start").json()["error"]["code"]
        == "run_already_active"
    )
    assert client.delete(f"{BASE}/projects/{project['id']}").json()["error"]["code"] == "run_active"
    client.post(f"{BASE}/runs/{first['id']}/stop")
    app.state.run_supervisor.wait(first["id"], 30)
    assert client.post(f"{BASE}/runs/{first['id']}/start").json()["error"]["code"] == (
        "run_not_startable"
    )


def test_parent_secrets_never_reach_the_child(app, client, project, project_dir, monkeypatch):
    monkeypatch.setenv("NO_TEST_SECRET_TOKEN", "s3cr3t-value")
    monkeypatch.setenv("PYTHONPATH", "/should/not/leak")
    path = script(
        project_dir,
        "dump_env.py",
        """
        import json, os
        print(json.dumps(dict(os.environ)))
    """,
    )
    run = run_to_end(app, client, approve_command(app, project, py(path)))
    assert run["status"] == "succeeded", run
    env = json.loads(run["stdout_tail"])
    assert "s3cr3t-value" not in run["stdout_tail"]
    assert "PYTHONPATH" not in env
    assert "no-run-" in env["HOME"] and env["PYTHONNOUSERSITE"] == "1"


def test_memory_limit_claim_matches_behaviour(app, client, project, project_dir):
    path = script(
        project_dir,
        "hog.py",
        """
        blocks = []
        for _ in range(64):
            blocks.append(bytearray(32 * 1024 * 1024))
        print("allocated", len(blocks) * 32, "MiB")
    """,
    )
    run = run_to_end(app, client, approve_command(app, project, py(path), memory_mb=256))
    if CAPS.memory_limit == Enforcement.ENFORCED:
        assert run["status"] == "failed", run
        assert "allocated 2048" not in (run["stdout_tail"] or "")
    else:
        assert run["status"] == "succeeded"


def test_process_count_claim_matches_behaviour(app, client, project, project_dir):
    path = script(
        project_dir,
        "fork_many.py",
        """
        import subprocess, sys
        started = 0
        procs = []
        for _ in range(8):
            try:
                cmd = [sys.executable, "-I", "-c", "import time; time.sleep(5)"]
                procs.append(subprocess.Popen(cmd))
                started += 1
            except OSError:
                break
        print("started", started)
        for p in procs:
            p.kill()
    """,
    )
    run = run_to_end(app, client, approve_command(app, project, py(path), max_processes=4))
    started = int(run["stdout_tail"].split()[-1]) if run["stdout_tail"] else 0
    if CAPS.process_count_limit == Enforcement.ENFORCED:
        assert started < 8
    else:
        assert started == 8


def test_network_claim_matches_behaviour(app, client, project, project_dir):
    server = socket.create_server(("127.0.0.1", 0))
    port = server.getsockname()[1]
    path = script(
        project_dir,
        "net.py",
        f"""
        import socket
        try:
            socket.create_connection(("127.0.0.1", {port}), timeout=3).close()
            print("connected")
        except OSError as exc:
            print("blocked", type(exc).__name__)
    """,
    )
    try:
        run = run_to_end(app, client, approve_command(app, project, py(path)))
    finally:
        server.close()
    if CAPS.network_block == Enforcement.ENFORCED:
        assert run["stdout_tail"].startswith("blocked"), run
    else:
        assert run["stdout_tail"].startswith("connected"), run


def test_agent_protocol_violations_fail_the_run(app, client, project, project_dir):
    path = script(
        project_dir,
        "bad_agent.py",
        """
        import sys
        with open(sys.argv[1], "w") as fh:
            for i in range(30):
                fh.write('{"type": "shell", "payload": {}}\\n')
            fh.write("not json\\n")
        import time; time.sleep(10)
    """,
    )
    run = run_to_end(app, client, approve_command(app, project, py(path, "{events_file}")))
    assert run["status"] == "failed" and run["error_code"] == "protocol_violation"
    events = client.get(f"{BASE}/runs/{run['id']}/events").json()["items"]
    assert [e["type"] for e in events] == ["run.stopped"]


def test_nonzero_exit_is_failure(app, client, project, project_dir):
    path = script(project_dir, "boom.py", "raise SystemExit(3)\n")
    run = run_to_end(app, client, approve_command(app, project, py(path)))
    assert run["status"] == "failed" and run["exit_code"] == 3
    assert run["error_code"] == "nonzero_exit"


def test_interrupted_runs_recovered(app, project):
    approval = approve_command(app, project, [sys.executable, "-c", "pass"])
    with app.state.sessionmaker() as session:
        session.add(ExecutionRun(project_id=project["id"], approval_id=approval, status="running"))
        session.commit()
    assert app.state.run_supervisor.recover_interrupted() == 1


def test_probe_through_real_venv_launcher(app, client, project, project_dir):
    """A real stdlib venv: on Windows its python.exe launches the base interpreter as a child."""
    venv = project_dir / ".venv"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True)
    found = client.get(f"{BASE}/projects/{project['id']}/interpreters").json()
    assert [c["venv_dir"] for c in found] == [".venv"]
    assert found[0]["version"]
    approval = client.post(
        f"{BASE}/projects/{project['id']}/approvals", json=probe_request(found[0]["path"])
    )
    run = run_to_end(app, client, approval.json()["id"])
    assert run["status"] == "succeeded", run
    events = client.get(f"{BASE}/runs/{run['id']}/events").json()["items"]
    assert events[0]["payload"]["environment"]["python_version"].startswith("3.")


def test_shared_environments_are_offered_without_launching(client, project, tmp_path):
    venv = tmp_path / "envs" / "shared"
    exe = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    exe.parent.mkdir(parents=True)
    exe.write_text("not an executable: launching it would fail")
    (venv / "pyvenv.cfg").write_text("version_info = 3.14.3\n")
    (tmp_path / "envs" / "not-a-venv").mkdir()
    found = client.get(f"{BASE}/projects/{project['id']}/interpreters").json()
    assert [(c["venv_dir"], c["version"]) for c in found] == [(str(venv), "3.14.3")]


# ------------------------------------------------------------ cross-site guard


def test_cross_origin_state_change_refused(client, project):
    url = f"{BASE}/projects/{project['id']}/scan"
    evil = client.post(url, headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    assert evil.json()["error"]["code"] == "origin_not_allowed"
    assert client.post(url, headers={"Origin": "http://localhost:3000"}).status_code == 202
    assert client.post(url).status_code in (200, 202)


def test_text_plain_json_body_refused(client, project_dir):
    body = json.dumps({"name": "x", "root_path": str(project_dir)})
    response = client.post(f"{BASE}/projects", content=body, headers={"Content-Type": "text/plain"})
    assert response.status_code == 415
