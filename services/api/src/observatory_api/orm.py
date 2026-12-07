"""ORM tables. Only what the current phase uses; see phase-0-design.md §8 for the full plan."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import Boolean, ForeignKey, Integer, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from observatory_api.db import Base, UTCDateTime


def _uuid() -> str:
    return str(uuid4())


def _now() -> datetime:
    return datetime.now(UTC)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200))
    root_path: Mapped[str] = mapped_column(String(4096), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, index=True)

    graphs: Mapped[list["GraphRecord"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )


class GraphRecord(Base):
    """A stored NO-IR graph. The validated graph is kept as compressed JSON."""

    __tablename__ = "architecture_graphs"
    __table_args__ = (UniqueConstraint("project_id", "graph_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    graph_id: Mapped[str] = mapped_column(String(256))
    model_id: Mapped[str] = mapped_column(String(256))
    schema_version: Mapped[str] = mapped_column(String(32))
    level: Mapped[str] = mapped_column(String(32))
    is_complete: Mapped[bool] = mapped_column(Boolean)
    node_count: Mapped[int] = mapped_column(Integer)
    edge_count: Mapped[int] = mapped_column(Integer)
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, index=True)

    project: Mapped[Project] = relationship(back_populates="graphs")
