from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from no_ir import (
    ArchitectureEdge,
    ArchitectureGraph,
    ArchitectureNode,
    EvidenceKind,
    GraphLevel,
    NodeKind,
    Provenance,
    edge_id,
    node_id,
)
from observatory_api.app import create_app
from observatory_api.db import upgrade_database
from observatory_api.settings import Settings

TEST_HOSTS = ("testserver", "127.0.0.1", "localhost")


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    url = f"sqlite:///{(tmp_path / 'db' / 'test.db').as_posix()}"
    upgrade_database(url)
    return url


@pytest.fixture
def app(database_url: str, tmp_path: Path) -> Iterator[FastAPI]:
    application = create_app(
        Settings(
            database_url=database_url,
            allowed_hosts=TEST_HOSTS,
            environments_dir=str(tmp_path / "envs"),
        )
    )
    yield application
    application.state.engine.dispose()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def project_dir(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    return path


@pytest.fixture
def project(client: TestClient, project_dir: Path) -> dict:
    response = client.post("/api/v1/projects", json={"name": "demo", "root_path": str(project_dir)})
    assert response.status_code == 201, response.text
    return response.json()


def make_graph(graph_id: str = "g-1") -> ArchitectureGraph:
    """Schema test data (user_defined provenance), not a golden graph."""
    prov = Provenance(
        kind=EvidenceKind.USER_DEFINED,
        method="api_test",
        adapter="api-tests",
        adapter_version="0.1.0",
        captured_at=datetime(2026, 12, 7, tzinfo=UTC),
    )
    a = node_id("m", NodeKind.MODULE, "fc1")
    b = node_id("m", NodeKind.MODULE, "fc2")
    return ArchitectureGraph(
        id=graph_id,
        project_id="p",
        model_id="m",
        framework="pytorch",
        level=GraphLevel.MODEL,
        nodes=[
            ArchitectureNode(
                id=a,
                id_stable=True,
                kind=NodeKind.MODULE,
                name="fc1",
                operation="linear",
                category="Linear",
                provenance=[prov],
            ),
            ArchitectureNode(
                id=b,
                id_stable=True,
                kind=NodeKind.MODULE,
                name="fc2",
                operation="linear",
                category="Linear",
                provenance=[prov],
            ),
        ],
        edges=[
            ArchitectureEdge(id=edge_id(a, None, b, None), source=a, target=b, provenance=[prov])
        ],
    )


@pytest.fixture(name="make_graph")
def make_graph_fixture():
    return make_graph
