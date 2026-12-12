"""Source is served only for files the graph's own provenance references."""

import os
from datetime import UTC, datetime

import pytest

from no_ir import EvidenceKind, Provenance, SourceRef
from observatory_api.graph_store import save_graph

BASE = "/api/v1"


@pytest.fixture
def record_id(app, project, project_dir, make_graph) -> str:
    (project_dir / "model.py").write_text("class A:\n    pass\n", encoding="utf-8")
    (project_dir / "other.py").write_text("SECRET = 1\n", encoding="utf-8")
    (project_dir / ".env").write_text("TOKEN=1\n", encoding="utf-8")
    old = datetime(2026, 1, 1, tzinfo=UTC).timestamp()
    os.utime(project_dir / "model.py", (old, old))
    graph = make_graph()

    def static(path: str) -> Provenance:
        return Provenance(
            kind=EvidenceKind.STATIC,
            method="ast",
            adapter="api-tests",
            adapter_version="0.1.0",
            captured_at=datetime(2026, 6, 1, tzinfo=UTC),
            source=SourceRef(path=path, line_start=1),
        )

    node = graph.nodes[0].model_copy(update={"provenance": [static("model.py"), static(".env")]})
    graph = graph.model_copy(update={"nodes": [node, *graph.nodes[1:]]})
    with app.state.sessionmaker() as session:
        return save_graph(session, project["id"], graph).id


def source(client, record_id, path):
    return client.get(f"{BASE}/graphs/{record_id}/source", params={"path": path})


def test_referenced_file_is_served(client, record_id):
    body = source(client, record_id, "model.py").json()
    assert body["text"] == "class A:\n    pass\n"
    assert body["changed_since_capture"] is False


def test_edit_after_capture_is_flagged(client, record_id, project_dir):
    (project_dir / "model.py").write_text("# moved\nclass A:\n    pass\n")
    assert source(client, record_id, "model.py").json()["changed_since_capture"] is True


@pytest.mark.parametrize(
    "path", ["other.py", ".env", "../outside.py", "./model.py", "C:/Windows/win.ini", "/etc/passwd"]
)
def test_anything_else_is_refused(client, record_id, path):
    response = source(client, record_id, path)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "source_not_referenced"


def test_deleted_or_replaced_file_is_missing(client, record_id, project_dir):
    (project_dir / "model.py").unlink()
    assert source(client, record_id, "model.py").json()["error"]["code"] == "source_missing"
    try:
        (project_dir / "model.py").symlink_to(project_dir / "other.py")
    except OSError:
        pytest.skip("symlinks are not permitted here")
    assert source(client, record_id, "model.py").json()["error"]["code"] == "source_missing"


def test_unknown_graph(client):
    assert source(client, "missing", "model.py").json()["error"]["code"] == "graph_not_found"
