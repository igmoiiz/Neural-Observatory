"""Persist and load NO-IR graphs as validated, compressed JSON (Architecture.md §14).

Graphs reach storage only from adapters through this module; the public API is
read-only for graphs, so clients cannot inject unverified graph data.
"""

import zlib

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from no_ir import ArchitectureGraph
from observatory_api.errors import ApiError, not_found
from observatory_api.orm import GraphRecord, Project

MAX_GRAPH_JSON_BYTES = 64 * 1024 * 1024


def save_graph(session: Session, project_id: str, graph: ArchitectureGraph) -> GraphRecord:
    if session.get(Project, project_id) is None:
        raise not_found("project", project_id)
    raw = graph.model_dump_json().encode("utf-8")
    if len(raw) > MAX_GRAPH_JSON_BYTES:
        raise ApiError(413, "graph_too_large", f"graph JSON exceeds {MAX_GRAPH_JSON_BYTES} bytes")
    record = GraphRecord(
        project_id=project_id,
        graph_id=graph.id,
        model_id=graph.model_id,
        schema_version=graph.schema_version,
        level=graph.level.value,
        is_complete=graph.is_complete,
        node_count=len(graph.nodes),
        edge_count=len(graph.edges),
        payload=zlib.compress(raw),
    )
    session.add(record)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ApiError(
            409, "graph_exists", f"graph {graph.id!r} already stored for this project"
        ) from exc
    return record


def load_graph(record: GraphRecord) -> ArchitectureGraph:
    """Decompress and re-validate (also enforces schema-version compatibility)."""
    raw = zlib.decompress(record.payload, bufsize=1 << 20)
    return ArchitectureGraph.model_validate_json(raw)
