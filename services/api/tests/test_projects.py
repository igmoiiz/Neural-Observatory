from pathlib import Path

import pytest

BASE = "/api/v1"


def assert_error(response, status: int, code: str) -> dict:
    assert response.status_code == status, response.text
    error = response.json()["error"]
    assert error["code"] == code
    assert error["request_id"] == response.headers["x-request-id"]
    return error


def test_create_and_get_project(client, project, project_dir):
    assert project["name"] == "demo"
    assert Path(project["root_path"]) == project_dir.resolve()
    assert project["created_at"].endswith(("Z", "+00:00"))
    fetched = client.get(f"{BASE}/projects/{project['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == project


def test_create_does_not_touch_directory_contents(client, project_dir):
    (project_dir / "setup.py").write_text("raise SystemExit('must never run')")
    response = client.post(f"{BASE}/projects", json={"name": "x", "root_path": str(project_dir)})
    assert response.status_code == 201
    assert sorted(p.name for p in project_dir.iterdir()) == ["setup.py"]


def test_relative_root_rejected(client):
    response = client.post(f"{BASE}/projects", json={"name": "x", "root_path": "relative/dir"})
    assert_error(response, 422, "invalid_root_path")


def test_missing_root_rejected(client, tmp_path):
    missing = tmp_path / "nope"
    response = client.post(f"{BASE}/projects", json={"name": "x", "root_path": str(missing)})
    assert_error(response, 422, "invalid_root_path")


def test_file_root_rejected(client, tmp_path):
    file_path = tmp_path / "f.txt"
    file_path.write_text("x")
    response = client.post(f"{BASE}/projects", json={"name": "x", "root_path": str(file_path)})
    assert_error(response, 422, "invalid_root_path")


def test_duplicate_root_conflicts(client, project, project_dir):
    response = client.post(
        f"{BASE}/projects", json={"name": "again", "root_path": str(project_dir)}
    )
    assert_error(response, 409, "project_exists")


@pytest.mark.parametrize(
    "body",
    [
        {"name": "", "root_path": "/x"},
        {"root_path": "/x"},
        {"name": "a", "root_path": "/x", "z": 1},
    ],
)
def test_invalid_body_uses_error_format_without_echoing_input(client, body):
    error = assert_error(client.post(f"{BASE}/projects", json=body), 422, "validation_error")
    assert all(set(detail) == {"loc", "msg", "type"} for detail in error["details"])


def test_unknown_project_is_404(client):
    assert_error(client.get(f"{BASE}/projects/does-not-exist"), 404, "project_not_found")


def test_unknown_route_is_404_in_error_format(client):
    assert_error(client.get(f"{BASE}/nothing-here"), 404, "not_found")


def test_list_paginates_with_cursor(client, tmp_path):
    ids = []
    for i in range(5):
        d = tmp_path / f"r{i}"
        d.mkdir()
        ids.append(
            client.post(f"{BASE}/projects", json={"name": f"p{i}", "root_path": str(d)}).json()[
                "id"
            ]
        )
    seen, cursor = [], None
    while True:
        params = {"limit": 2} | ({"cursor": cursor} if cursor else {})
        page = client.get(f"{BASE}/projects", params=params).json()
        seen.extend(item["id"] for item in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert sorted(seen) == sorted(ids)
    assert len(seen) == len(set(seen)) == 5


@pytest.mark.parametrize("cursor", ["!!!", "bm90LWpzb24", "WzFd"])
def test_bad_cursor_rejected(client, cursor):
    assert_error(client.get(f"{BASE}/projects", params={"cursor": cursor}), 400, "invalid_cursor")


@pytest.mark.parametrize("limit", [0, 101])
def test_limit_bounds(client, limit):
    assert_error(client.get(f"{BASE}/projects", params={"limit": limit}), 422, "validation_error")


def test_delete_project(client, project):
    assert client.delete(f"{BASE}/projects/{project['id']}").status_code == 204
    assert_error(client.get(f"{BASE}/projects/{project['id']}"), 404, "project_not_found")
    assert_error(client.delete(f"{BASE}/projects/{project['id']}"), 404, "project_not_found")
