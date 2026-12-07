"""Read-only graph endpoints returning canonical NO-IR."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from observatory_api.deps import get_session
from observatory_api.errors import ApiError, not_found
from observatory_api.graph_store import load_graph
from observatory_api.orm import GraphRecord

router = APIRouter(tags=["graphs"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/graphs/{record_id}")
def get_graph(record_id: str, session: SessionDep) -> JSONResponse:
    record = session.get(GraphRecord, record_id)
    if record is None:
        raise not_found("graph", record_id)
    try:
        graph = load_graph(record)
    except ValidationError as exc:
        raise ApiError(
            500,
            "stored_graph_invalid",
            "stored graph failed NO-IR validation (incompatible version or corruption)",
        ) from exc
    return JSONResponse(graph.model_dump(mode="json"))
