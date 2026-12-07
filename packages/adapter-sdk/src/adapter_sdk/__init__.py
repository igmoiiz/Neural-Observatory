"""Framework adapter contract: capabilities, snapshot access and discovery models."""

from typing import Protocol

from adapter_sdk.models import (
    AdapterCapabilities,
    Classification,
    DeclaredDependency,
    DetectionEvidence,
    Discovery,
    DiscoveryKind,
    FileKind,
    FrameworkDetection,
    ImportUse,
    ProjectFile,
)
from adapter_sdk.snapshot import ProjectSnapshot, SnapshotReadError


class FrameworkAdapter(Protocol):
    """Static part of the adapter contract. Must not import or execute project code.

    ``inspect``/``trace`` arrive with the runtime agent (ADR 0001) and are not
    part of this protocol yet.
    """

    def capabilities(self) -> AdapterCapabilities: ...

    def detect(self, snapshot: ProjectSnapshot) -> FrameworkDetection | None: ...

    def discover(self, snapshot: ProjectSnapshot) -> list[Discovery]: ...


__all__ = [
    "AdapterCapabilities",
    "Classification",
    "DeclaredDependency",
    "DetectionEvidence",
    "Discovery",
    "DiscoveryKind",
    "FileKind",
    "FrameworkAdapter",
    "FrameworkDetection",
    "ImportUse",
    "ProjectFile",
    "ProjectSnapshot",
    "SnapshotReadError",
]
