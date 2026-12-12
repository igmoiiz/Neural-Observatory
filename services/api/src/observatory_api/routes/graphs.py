"""Read-only graph endpoints returning canonical NO-IR."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from no_ir import ArchitectureGraph
from observatory_api.deps import get_session
from observatory_api.errors import ApiError, not_found
from observatory_api.graph_store import load_graph
from observatory_api.orm import GraphRecord
from observatory_api.source_files import SourceFile, read_graph_source

router = APIRouter(tags=["graphs"])
SessionDep = Annotated[Session, Depends(get_session)]


def _load(session: Session, record_id: str) -> tuple[GraphRecord, ArchitectureGraph]:
    record = session.get(GraphRecord, record_id)
    if record is None:
        raise not_found("graph", record_id)
    try:
        return record, load_graph(record)
    except ValidationError as exc:
        raise ApiError(
            500,
            "stored_graph_invalid",
            "stored graph failed NO-IR validation (incompatible version or corruption)",
        ) from exc


@router.get("/graphs/{record_id}")
def get_graph(record_id: str, session: SessionDep) -> JSONResponse:
    _, graph = _load(session, record_id)
    return JSONResponse(graph.model_dump(mode="json"))


@router.get("/graphs/{record_id}/source", response_model=SourceFile)
def get_graph_source(
    record_id: str, path: Annotated[str, Query(min_length=1, max_length=4096)], session: SessionDep
) -> SourceFile:
    """A source file this graph's provenance points at. Any other path is refused."""
    record, graph = _load(session, record_id)
    return read_graph_source(graph, record.project.root_path, path)
