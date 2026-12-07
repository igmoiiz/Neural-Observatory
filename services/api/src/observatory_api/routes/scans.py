"""Scan endpoints: start a static scan and read the discovery report."""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from observatory_api.deps import get_session
from observatory_api.errors import not_found
from observatory_api.jobs import SCAN, ScanRunner, load_report
from observatory_api.orm import AnalysisJob, Project, ScanReportRecord

router = APIRouter(tags=["scans"])
SessionDep = Annotated[Session, Depends(get_session)]


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    kind: str
    status: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_code: str | None
    error_message: str | None


class ScanOut(BaseModel):
    job: JobOut
    report: dict[str, Any] | None
    """The discovery report when the job succeeded; null otherwise."""


def _runner(request: Request) -> ScanRunner:
    return request.app.state.scan_runner


@router.post("/projects/{project_id}/scan", status_code=202, response_model=JobOut)
def start_scan(project_id: str, request: Request, response: Response, session: SessionDep):
    project = session.get(Project, project_id)
    if project is None:
        raise not_found("project", project_id)
    job, created = _runner(request).submit(session, project)
    response.headers["Location"] = f"/api/v1/jobs/{job.id}"
    if not created:
        response.status_code = 200
    return job


@router.get("/projects/{project_id}/scan", response_model=ScanOut)
def latest_scan(project_id: str, session: SessionDep) -> ScanOut:
    if session.get(Project, project_id) is None:
        raise not_found("project", project_id)
    job = session.scalars(
        select(AnalysisJob)
        .where(AnalysisJob.project_id == project_id, AnalysisJob.kind == SCAN)
        .order_by(AnalysisJob.created_at.desc(), AnalysisJob.id.desc())
        .limit(1)
    ).first()
    if job is None:
        raise not_found("scan", project_id)
    record = session.get(ScanReportRecord, job.id)
    report = load_report(record).model_dump(mode="json") if record is not None else None
    return ScanOut(job=JobOut.model_validate(job), report=report)


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, session: SessionDep) -> AnalysisJob:
    job = session.get(AnalysisJob, job_id)
    if job is None:
        raise not_found("job", job_id)
    return job
