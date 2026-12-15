"""Runtime endpoints: capabilities, interpreter discovery, approvals and runs."""

import json
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from observatory_api.deps import get_session
from observatory_api.errors import ApiError, not_found
from observatory_api.graph_store import load_graph
from observatory_api.jobs import latest_report
from observatory_api.orm import (
    ExecutionApproval,
    ExecutionEvent,
    ExecutionRun,
    GraphRecord,
    Project,
)
from observatory_api.runtime.artifacts import AttentionArtifact, load_artifact
from observatory_api.runtime.capabilities import IsolationCapabilities
from observatory_api.runtime.config import (
    ConfigError,
    Disclosure,
    ExecutionRequest,
    build_disclosure,
    resolve_config,
)
from observatory_api.runtime.interpreters import InterpreterCandidate, find_interpreters
from observatory_api.runtime.supervisor import RunError, RunSupervisor, scrubbed_environment
from observatory_api.runtime.telemetry import graph_mismatch

router = APIRouter(tags=["runtime"])
SessionDep = Annotated[Session, Depends(get_session)]


class ApprovalOut(BaseModel):
    id: str
    project_id: str
    config_hash: str
    created_at: datetime
    disclosure: Disclosure


class RunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approval_id: str


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    approval_id: str
    status: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    exit_code: int | None
    stop_reason: str | None
    error_code: str | None
    error_message: str | None
    isolation: dict[str, Any] | None
    stdout_tail: str | None
    stderr_tail: str | None
    graph_record_id: str | None
    task: str
    telemetry: dict[str, Any] | None
    """Training runs: summary, dropped messages and changed files. The model structure is
    left out; see ``GET /runs/{id}/activations`` for how it matches a graph."""
    """Set when an inspection run stored a graph; read it with GET /graphs/{id}."""


class EventsPage(BaseModel):
    items: list[dict[str, Any]]
    next_after: int | None


def _supervisor(request: Request) -> RunSupervisor:
    return request.app.state.run_supervisor


def _capabilities(request: Request) -> IsolationCapabilities:
    return request.app.state.capabilities()


def _project(session: Session, project_id: str) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise not_found("project", project_id)
    return project


def _disclose(request: Request, session: Session, project_id: str, body: ExecutionRequest):
    project = _project(session, project_id)
    try:
        config = resolve_config(
            body,
            project.id,
            project.root_path,
            _capabilities(request),
            latest_report(session, project_id) if body.task != "environment_probe" else None,
        )
    except ConfigError as exc:
        raise ApiError(422, exc.code, str(exc)) from exc
    except OSError as exc:
        raise ApiError(422, "root_missing", "the project root no longer exists") from exc
    with tempfile.TemporaryDirectory() as tmp:
        env_names = sorted(scrubbed_environment(config.interpreter, Path(tmp)))
    return build_disclosure(config, env_names)


def _approval_out(record: ExecutionApproval) -> ApprovalOut:
    return ApprovalOut(
        id=record.id,
        project_id=record.project_id,
        config_hash=record.config_hash,
        created_at=record.created_at,
        disclosure=Disclosure.model_validate_json(record.disclosure),
    )


def _run_out(run: ExecutionRun, task: str) -> RunOut:
    skip = {"isolation", "task", "telemetry"}
    data = {c: getattr(run, c) for c in RunOut.model_fields if c not in skip}
    data["isolation"] = json.loads(run.isolation) if run.isolation else None
    telemetry = json.loads(run.telemetry) if run.telemetry else None
    if telemetry is not None:
        structure = telemetry.pop("model_structure", None)
        telemetry["model_modules"] = len(structure["modules"]) if structure else None
    return RunOut(**data, task=task, telemetry=telemetry)


def _task(session: Session, run: ExecutionRun) -> str:
    approval = session.get(ExecutionApproval, run.approval_id)
    return json.loads(approval.config)["task"] if approval else "unknown"


@router.get("/runtime/capabilities", response_model=IsolationCapabilities)
def capabilities(request: Request) -> IsolationCapabilities:
    return _capabilities(request)


@router.get("/projects/{project_id}/interpreters", response_model=list[InterpreterCandidate])
def interpreters(
    project_id: str, request: Request, session: SessionDep
) -> list[InterpreterCandidate]:
    """Candidate interpreters found from pyvenv.cfg files. Nothing is launched."""
    return find_interpreters(
        _project(session, project_id).root_path, request.app.state.settings.environments_dir
    )


@router.post("/projects/{project_id}/approvals/preview", response_model=Disclosure)
def preview_approval(
    project_id: str, body: ExecutionRequest, request: Request, session: SessionDep
) -> Disclosure:
    """Show exactly what would run. Creates nothing and runs nothing."""
    return _disclose(request, session, project_id, body)


@router.post("/projects/{project_id}/approvals", status_code=201, response_model=ApprovalOut)
def create_approval(
    project_id: str,
    body: ExecutionRequest,
    request: Request,
    session: SessionDep,
    expected_hash: Annotated[str | None, Query(pattern=r"^[0-9a-f]{64}$")] = None,
) -> ApprovalOut:
    """Record the user's explicit approval of this exact configuration.

    ``expected_hash`` is the ``config_hash`` the user was shown. If a config file,
    the scan or the machine's isolation changed since, nothing is approved.
    """
    disclosure = _disclose(request, session, project_id, body)
    if expected_hash is not None and expected_hash != disclosure.config_hash:
        raise ApiError(
            409, "approval_changed", "what would run has changed since the preview; review it again"
        )
    record = ExecutionApproval(
        project_id=project_id,
        config_hash=disclosure.config_hash,
        config=disclosure.config.model_dump_json(),
        disclosure=disclosure.model_dump_json(),
    )
    session.add(record)
    session.commit()
    return _approval_out(record)


@router.get("/approvals/{approval_id}", response_model=ApprovalOut)
def get_approval(approval_id: str, session: SessionDep) -> ApprovalOut:
    record = session.get(ExecutionApproval, approval_id)
    if record is None:
        raise not_found("approval", approval_id)
    return _approval_out(record)


@router.post("/runs", status_code=201, response_model=RunOut)
def create_run(body: RunCreate, session: SessionDep) -> RunOut:
    approval = session.get(ExecutionApproval, body.approval_id)
    if approval is None:
        raise not_found("approval", body.approval_id)
    run = ExecutionRun(project_id=approval.project_id, approval_id=approval.id, status="created")
    session.add(run)
    session.commit()
    return _run_out(run, _task(session, run))


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: str, session: SessionDep) -> RunOut:
    run = session.get(ExecutionRun, run_id)
    if run is None:
        raise not_found("run", run_id)
    return _run_out(run, _task(session, run))


@router.post("/runs/{run_id}/start", status_code=202, response_model=RunOut)
def start_run(run_id: str, request: Request, session: SessionDep) -> RunOut:
    run = session.get(ExecutionRun, run_id)
    if run is None:
        raise not_found("run", run_id)
    try:
        _supervisor(request).start(session, run)
    except RunError as exc:
        raise ApiError(exc.status, exc.code, exc.message) from exc
    session.refresh(run)
    return _run_out(run, _task(session, run))


@router.post("/runs/{run_id}/stop", status_code=202, response_model=RunOut)
def stop_run(run_id: str, request: Request, session: SessionDep) -> RunOut:
    run = session.get(ExecutionRun, run_id)
    if run is None:
        raise not_found("run", run_id)
    if not _supervisor(request).stop(run_id):
        raise ApiError(409, "run_not_active", f"run is {run.status}")
    return _run_out(run, _task(session, run))


@router.get("/runs/{run_id}/events", response_model=EventsPage)
def run_events(
    run_id: str,
    session: SessionDep,
    after: Annotated[int, Query(ge=-1)] = -1,
    limit: Annotated[int, Query(ge=1, le=2000)] = 100,
    type: Annotated[str | None, Query(max_length=64)] = None,
) -> EventsPage:
    """Events with sequence > ``after`` (replay after reconnect), optionally of one type."""
    if session.get(ExecutionRun, run_id) is None:
        raise not_found("run", run_id)
    query = select(ExecutionEvent).where(
        ExecutionEvent.run_id == run_id, ExecutionEvent.sequence > after
    )
    if type is not None:
        query = query.where(ExecutionEvent.type == type)
    rows = list(session.scalars(query.order_by(ExecutionEvent.sequence).limit(limit + 1)))
    more = len(rows) > limit
    rows = rows[:limit]
    return EventsPage(
        items=[json.loads(r.payload) for r in rows],
        next_after=rows[-1].sequence if more else None,
    )


class ActivationOverlay(BaseModel):
    matches: bool
    reason: str | None
    """Why the run's activations cannot be drawn on this graph."""
    nodes: dict[str, dict[str, Any]]
    """Graph node ID -> latest ``node.activation`` payload for that module."""


@router.get("/projects/{project_id}/runs", response_model=list[RunOut])
def project_runs(
    project_id: str, session: SessionDep, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> list[RunOut]:
    """Most recent runs first."""
    _project(session, project_id)
    runs = session.scalars(
        select(ExecutionRun)
        .where(ExecutionRun.project_id == project_id)
        .order_by(ExecutionRun.created_at.desc(), ExecutionRun.id.desc())
        .limit(limit)
    )
    return [_run_out(run, _task(session, run)) for run in runs]


@router.get("/runs/{run_id}/activations", response_model=ActivationOverlay)
def run_activations(
    run_id: str, graph: Annotated[str, Query(min_length=1)], session: SessionDep
) -> ActivationOverlay:
    """Latest activation summaries of a training run, placed on a stored graph only if the
    running model has exactly the graph's modules, types and parameter shapes."""
    run = session.get(ExecutionRun, run_id)
    if run is None:
        raise not_found("run", run_id)
    record = session.get(GraphRecord, graph)
    if record is None:
        raise not_found("graph", graph)
    if record.project_id != run.project_id:
        return ActivationOverlay(
            matches=False, reason="the graph belongs to another project", nodes={}
        )
    telemetry = json.loads(run.telemetry) if run.telemetry else None
    if telemetry is None:
        reason = "the run has not finished" if run.finished_at is None else "not a training run"
        return ActivationOverlay(matches=False, reason=reason, nodes={})
    stored = load_graph(record)
    approval = session.get(ExecutionApproval, run.approval_id)
    training = json.loads(approval.config).get("training") if approval else None
    reason = graph_mismatch(telemetry, stored, training["script_path"] if training else None)
    if reason is not None:
        return ActivationOverlay(matches=False, reason=reason, nodes={})
    by_path = {n.qualified_path: n.id for n in stored.nodes if n.kind.value == "module"}
    latest: dict[str, dict[str, Any]] = {}
    events = session.scalars(
        select(ExecutionEvent)
        .where(ExecutionEvent.run_id == run_id, ExecutionEvent.type == "node.activation")
        .order_by(ExecutionEvent.sequence)
    )
    for event in events:
        payload = json.loads(event.payload)["payload"]
        node = by_path.get(payload.get("module_path"))
        if node is not None:
            latest[node] = payload
    return ActivationOverlay(matches=True, reason=None, nodes=latest)


class VocabLabels(BaseModel):
    labels: dict[str, str]
    """Token id -> token text, for the ids this run observed."""
    source: str | None


MAX_VOCAB_BYTES = 32 * 1024 * 1024


@router.get("/runs/{run_id}/attention", response_model=AttentionArtifact)
def run_attention(run_id: str, session: SessionDep) -> AttentionArtifact:
    if session.get(ExecutionRun, run_id) is None:
        raise not_found("run", run_id)
    artifact = load_artifact(session, run_id, "attention")
    if artifact is None:
        raise ApiError(404, "attention_not_found", "this run recorded no attention maps")
    return artifact


@router.get("/runs/{run_id}/tokens", response_model=VocabLabels)
def run_token_labels(run_id: str, session: SessionDep) -> VocabLabels:
    """Labels for observed token ids from the approved vocab file, or none."""
    run = session.get(ExecutionRun, run_id)
    if run is None:
        raise not_found("run", run_id)
    approval = session.get(ExecutionApproval, run.approval_id)
    generation = json.loads(approval.config).get("generation") if approval else None
    vocab_file = generation.get("vocab_file") if generation else None
    if not vocab_file:
        return VocabLabels(labels={}, source=None)
    ids: set[int] = set()
    for event in session.scalars(
        select(ExecutionEvent).where(
            ExecutionEvent.run_id == run_id, ExecutionEvent.type == "generation.step"
        )
    ):
        payload = json.loads(event.payload)["payload"]
        ids.update(payload.get("last_input_ids", []))
        ids.update(t["token_id"] for t in payload.get("top", []))
    path = Path(generation["project_root"]) / vocab_file
    if path.resolve() != path or not path.is_file() or path.stat().st_size > MAX_VOCAB_BYTES:
        raise ApiError(404, "vocab_missing", "the vocabulary file is no longer readable")
    data = json.loads(path.read_text("utf-8"))
    vocab = data.get("model", {}).get("vocab", data) if isinstance(data, dict) else {}
    if not isinstance(vocab, dict):
        raise ApiError(422, "vocab_unsupported", "expected a JSON object of token -> id")
    labels = {str(i): str(token) for token, i in vocab.items() if isinstance(i, int) and i in ids}
    return VocabLabels(labels=labels, source=vocab_file)
