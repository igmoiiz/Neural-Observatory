import zlib

import pytest

from observatory_api.errors import ApiError
from observatory_api.graph_store import save_graph
from observatory_api.orm import GraphRecord

BASE = "/api/v1"


def store(app, project_id, graph):
    with app.state.sessionmaker() as session:
        return save_graph(session, project_id, graph).id


def test_stored_graph_round_trips_as_no_ir(app, client, project, make_graph):
    graph = make_graph()
    record_id = store(app, project["id"], graph)
    response = client.get(f"{BASE}/graphs/{record_id}")
    assert response.status_code == 200
    assert response.json() == graph.model_dump(mode="json")
    assert response.json()["is_complete"] is False


def test_project_graph_listing(app, client, project, make_graph):
    store(app, project["id"], make_graph("g-1"))
    store(app, project["id"], make_graph("g-2"))
    page = client.get(f"{BASE}/projects/{project['id']}/graphs").json()
    assert sorted(item["graph_id"] for item in page["items"]) == ["g-1", "g-2"]
    assert all(item["node_count"] == 2 and item["edge_count"] == 1 for item in page["items"])


def test_duplicate_graph_id_conflicts(app, project, make_graph):
    store(app, project["id"], make_graph())
    with pytest.raises(ApiError) as excinfo:
        store(app, project["id"], make_graph())
    assert excinfo.value.code == "graph_exists"


def test_saving_to_unknown_project_fails(app, make_graph):
    with pytest.raises(ApiError) as excinfo:
        store(app, "missing", make_graph())
    assert excinfo.value.code == "project_not_found"


def test_unknown_graph_is_404(client):
    response = client.get(f"{BASE}/graphs/missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "graph_not_found"


def test_corrupted_stored_graph_is_reported_not_served(app, client, project, make_graph):
    record_id = store(app, project["id"], make_graph())
    with app.state.sessionmaker() as session:
        record = session.get(GraphRecord, record_id)
        record.payload = zlib.compress(b'{"schema_version": "9.0.0"}')
        session.commit()
    response = client.get(f"{BASE}/graphs/{record_id}")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "stored_graph_invalid"


def test_deleting_project_cascades_to_graphs(app, client, project, make_graph):
    record_id = store(app, project["id"], make_graph())
    assert client.delete(f"{BASE}/projects/{project['id']}").status_code == 204
    assert client.get(f"{BASE}/graphs/{record_id}").status_code == 404


def test_graphs_have_no_public_write_endpoint(client):
    assert client.post(f"{BASE}/graphs/x", json={}).status_code == 405
