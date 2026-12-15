"""Attention maps written by a generation run: validated, then stored compressed."""

import zlib
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session, sessionmaker

from observatory_api.orm import RunArtifact

MAX_ARTIFACT_BYTES = 128 * 1024 * 1024
Probability = Annotated[float, Field(ge=0.0, le=1.0)] | None
"""``None`` where a row was fully masked (NaN)."""


class AttentionMap(BaseModel):
    model_config = ConfigDict(extra="forbid")
    call: Annotated[int, Field(ge=1)]
    module_path: Annotated[str, Field(max_length=1000)]
    source: Annotated[str, Field(pattern=r"^(softmax|scaled_dot_product_attention)$")]
    heads: Annotated[int, Field(ge=1, le=1024)]
    query_length: Annotated[int, Field(ge=1, le=256)]
    key_length: Annotated[int, Field(ge=1, le=256)]
    probabilities: list[list[list[Probability]]]
    """[head][query][key], batch item 0."""


class AttentionArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    maps: list[AttentionMap]
    skipped_maps: Annotated[int, Field(ge=0)]


def store_artifact(factory: sessionmaker[Session], run_id: str, name: str, path: Path) -> None:
    if path.is_symlink() or not path.is_file():
        return
    if path.stat().st_size > MAX_ARTIFACT_BYTES:
        raise ValueError("artifact too large")
    artifact = AttentionArtifact.model_validate_json(path.read_bytes())
    for m in artifact.maps:
        if len(m.probabilities) != m.heads or any(
            len(rows) != m.query_length or any(len(r) != m.key_length for r in rows)
            for rows in m.probabilities
        ):
            raise ValueError("attention map dimensions do not match its header")
    with factory() as session:
        session.merge(
            RunArtifact(
                run_id=run_id, name=name, payload=zlib.compress(artifact.model_dump_json().encode())
            )
        )
        session.commit()


def load_artifact(session: Session, run_id: str, name: str) -> AttentionArtifact | None:
    record = session.get(RunArtifact, (run_id, name))
    if record is None:
        return None
    return AttentionArtifact.model_validate_json(zlib.decompress(record.payload))
