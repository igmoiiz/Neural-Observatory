"""Project endpoints. Creating a project only records a validated root path;
it does not read, scan or execute anything in it."""

from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from observatory_api.deps import get_session
from observatory_api.errors import ApiError, not_found
from observatory_api.orm import ExecutionRun, GraphRecord, Project
from observatory_api.pagination import DEFAULT_LIMIT, Cursor, Limit, Page, encode_cursor, paginate
from observatory_api.runtime.supervisor import ACTIVE_RUN_STATES

router = APIRouter(tags=["projects"])
SessionDep = Annotated[Session, Depends(get_session)]


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, Field(min_length=1, max_length=200)]
    root_path: Annotated[str, Field(min_length=1, max_length=4096)]


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    root_path: str
    created_at: datetime


class GraphSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    graph_id: str
    model_id: str
    schema_version: str
    level: str
    is_complete: bool
    node_count: int
    edge_count: int
    created_at: datetime


def _canonical_root(raw: str) -> str:
    path = Path(raw)
    if not path.is_absolute():
        raise ApiError(422, "invalid_root_path", "root_path must be an absolute path")
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ApiError(422, "invalid_root_path", "root_path does not exist") from exc
    if not resolved.is_dir():
        raise ApiError(422, "invalid_root_path", "root_path is not a directory")
    return str(resolved)


def _get_project(session: Session, project_id: str) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise not_found("project", project_id)
    return project


@router.post("/projects", status_code=201, response_model=ProjectOut)
def create_project(body: ProjectCreate, session: SessionDep) -> Project:
    project = Project(name=body.name, root_path=_canonical_root(body.root_path))
    session.add(project)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ApiError(409, "project_exists", "a project with this root_path exists") from exc
    return project


@router.get("/projects", response_model=Page[ProjectOut])
def list_projects(
    session: SessionDep, limit: Limit = DEFAULT_LIMIT, cursor: Cursor = None
) -> Page[ProjectOut]:
    stmt = paginate(select(Project), Project.created_at, Project.id, cursor, limit)
    rows = list(session.scalars(stmt))
    more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = encode_cursor(rows[-1].created_at, rows[-1].id) if more else None
    return Page[ProjectOut](
        items=[ProjectOut.model_validate(r) for r in rows], next_cursor=next_cursor
    )


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, session: SessionDep) -> Project:
    return _get_project(session, project_id)


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: str, session: SessionDep) -> Response:
    project = _get_project(session, project_id)
    active = session.scalars(
        select(ExecutionRun.id).where(
            ExecutionRun.project_id == project_id, ExecutionRun.status.in_(ACTIVE_RUN_STATES)
        )
    ).first()
    if active is not None:
        raise ApiError(409, "run_active", "stop the project's active run before deleting it")
    session.delete(project)
    session.commit()
    return Response(status_code=204)


@router.get("/projects/{project_id}/graphs", response_model=Page[GraphSummary])
def list_project_graphs(
    project_id: str, session: SessionDep, limit: Limit = DEFAULT_LIMIT, cursor: Cursor = None
) -> Page[GraphSummary]:
    _get_project(session, project_id)
    stmt = select(GraphRecord).where(GraphRecord.project_id == project_id)
    stmt = paginate(stmt, GraphRecord.created_at, GraphRecord.id, cursor, limit)
    rows = list(session.scalars(stmt))
    more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = encode_cursor(rows[-1].created_at, rows[-1].id) if more else None
    return Page[GraphSummary](
        items=[GraphSummary.model_validate(r) for r in rows], next_cursor=next_cursor
    )
