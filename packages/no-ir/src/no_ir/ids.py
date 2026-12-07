"""Deterministic NO-IR identifiers (ADR 0003).

IDs are derived from stable inputs so re-scanning the same model yields the
same IDs. Collisions inside one graph are a validation error, never a merge.
"""

import hashlib

from no_ir.models import NodeKind

ROOT_PATH = "<root>"
"""Reserved qualified path for a model's root module (whose real path is empty)."""

_SEP = "\x1f"


def _digest(*parts: str) -> str:
    return hashlib.sha256(_SEP.join(parts).encode("utf-8")).hexdigest()[:24]


def node_id(model_id: str, kind: NodeKind, qualified_path: str) -> str:
    """Return a deterministic node ID.

    ``qualified_path`` is the module path (e.g. ``encoder.layers.3.attn``) for
    ``module`` nodes or the traced op name for ``op`` nodes. An empty path is
    the root module and maps to :data:`ROOT_PATH`.
    """
    if not model_id:
        raise ValueError("model_id must be non-empty")
    path = qualified_path or ROOT_PATH
    return "n-" + _digest("node", model_id, NodeKind(kind).value, path)


def edge_id(source: str, source_slot: int | None, target: str, target_slot: int | None) -> str:
    """Return a deterministic edge ID from its endpoints and slots."""
    if not source or not target:
        raise ValueError("source and target must be non-empty")

    def slot(value: int | None) -> str:
        return "-" if value is None else str(value)

    return "e-" + _digest("edge", source, slot(source_slot), target, slot(target_slot))
