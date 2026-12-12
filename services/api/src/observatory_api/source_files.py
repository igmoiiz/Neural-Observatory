"""Serve project source for a stored graph, and nothing else (Security.md §7).

A file is readable only if the graph's own provenance points at it, so the
endpoint cannot be used to browse the project or the disk.
"""

from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from no_ir import ArchitectureGraph
from observatory_api.errors import ApiError
from observatory_scanner.scanner import is_sensitive_path

MAX_SOURCE_BYTES = 1024 * 1024


class SourceFile(BaseModel):
    path: str
    text: str
    modified_at: datetime
    changed_since_capture: bool
    """The file was modified after the graph was captured, so line numbers may be off."""


def read_graph_source(graph: ArchitectureGraph, project_root: str, path: str) -> SourceFile:
    captured = [
        p.captured_at
        for element in (*graph.nodes, *graph.edges)
        for p in element.provenance
        if p.source is not None and p.source.path == path
    ]
    if not captured or is_sensitive_path(path):
        raise ApiError(404, "source_not_referenced", "this graph does not reference that file")
    missing = ApiError(404, "source_missing", "the file is no longer a regular project file")
    try:
        root = Path(project_root).resolve(strict=True)
        # SourceRef guarantees a relative path without '..'; resolve() also rules out
        # symlinks that were put in place after the capture.
        target = root / path
        if target.resolve(strict=True) != target or not target.is_file():
            raise missing
        stat = target.stat()
        if stat.st_size > MAX_SOURCE_BYTES:
            raise ApiError(413, "source_too_large", f"source exceeds {MAX_SOURCE_BYTES} bytes")
        raw = target.read_bytes().decode("utf-8", errors="replace")
        text = raw.replace("\r\n", "\n").replace("\r", "\n")
    except OSError as exc:
        raise missing from exc
    modified = datetime.fromtimestamp(stat.st_mtime, UTC)
    return SourceFile(
        path=path,
        text=text,
        modified_at=modified,
        changed_since_capture=modified > min(captured),
    )
