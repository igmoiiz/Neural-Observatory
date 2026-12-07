import shutil

from observatory_api.jobs import SCAN, JobStatus
from observatory_api.orm import AnalysisJob

BASE = "/api/v1"
MODEL = (
    "import torch\n\n"
    "class Tiny(torch.nn.Module):\n"
    "    def __init__(self):\n"
    "        super().__init__()\n"
    "        self.fc = torch.nn.Linear(2, 1)\n"
)


def start_and_wait(app, client, project_id):
    response = client.post(f"{BASE}/projects/{project_id}/scan")
    app.state.scan_runner.wait_idle()
    return response


def test_scan_flow_produces_discovery_report(app, client, project, project_dir):
    (project_dir / "model.py").write_text(MODEL)
    (project_dir / ".env").write_text("SECRET=hunter2")
    response = start_and_wait(app, client, project["id"])
    assert response.status_code == 202
    job = response.json()
    assert response.headers["location"] == f"/api/v1/jobs/{job['id']}"

    done = client.get(f"{BASE}/jobs/{job['id']}").json()
    assert done["status"] == "succeeded" and done["finished_at"]

    scan = client.get(f"{BASE}/projects/{project['id']}/scan").json()
    assert scan["job"]["id"] == job["id"]
    report = scan["report"]
    assert report["executed_code"] is False
    assert [d["name"] for d in report["discoveries"] if d["kind"] == "model_class"] == ["Tiny"]
    assert "hunter2" not in str(report)


def test_active_scan_is_reused_not_duplicated(app, client, project):
    with app.state.sessionmaker() as session:
        queued = AnalysisJob(project_id=project["id"], kind=SCAN, status=JobStatus.QUEUED.value)
        session.add(queued)
        session.commit()
        queued_id = queued.id
    response = client.post(f"{BASE}/projects/{project['id']}/scan")
    assert response.status_code == 200
    assert response.json()["id"] == queued_id


def test_scan_unknown_project(client):
    assert client.post(f"{BASE}/projects/missing/scan").status_code == 404
    assert client.get(f"{BASE}/projects/missing/scan").status_code == 404
    assert client.get(f"{BASE}/jobs/missing").json()["error"]["code"] == "job_not_found"


def test_no_scan_yet_is_404(client, project):
    response = client.get(f"{BASE}/projects/{project['id']}/scan")
    assert response.json()["error"]["code"] == "scan_not_found"


def test_missing_root_fails_job_cleanly(app, client, project, project_dir):
    shutil.rmtree(project_dir)
    job = start_and_wait(app, client, project["id"]).json()
    done = client.get(f"{BASE}/jobs/{job['id']}").json()
    assert done["status"] == "failed" and done["error_code"] == "root_missing"
    assert client.get(f"{BASE}/projects/{project['id']}/scan").json()["report"] is None


def test_interrupted_jobs_recovered_on_startup(app, project):
    with app.state.sessionmaker() as session:
        session.add(AnalysisJob(project_id=project["id"], kind=SCAN, status="running"))
        session.commit()
    assert app.state.scan_runner.recover_interrupted() == 1
    with app.state.sessionmaker() as session:
        job = session.query(AnalysisJob).one()
        assert job.status == "failed" and job.error_code == "interrupted"


def test_deleting_project_removes_jobs_and_reports(app, client, project, project_dir):
    (project_dir / "model.py").write_text(MODEL)
    job = start_and_wait(app, client, project["id"]).json()
    assert client.delete(f"{BASE}/projects/{project['id']}").status_code == 204
    assert client.get(f"{BASE}/jobs/{job['id']}").status_code == 404
