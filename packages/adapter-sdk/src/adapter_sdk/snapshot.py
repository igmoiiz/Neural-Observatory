"""Read-only, bounded view of a scanned project for adapters.

Adapters never touch the filesystem directly. They read through
:class:`ProjectSnapshot`, which only serves files the scanner inventoried as
readable, re-checks that each resolved path stays inside the root, enforces a
total read budget and never executes or imports anything.
"""

import ast
import warnings
from collections.abc import Iterable
from pathlib import Path

from adapter_sdk.models import DeclaredDependency, FileKind, ImportUse, ProjectFile


class SnapshotReadError(Exception):
    """A file could not be served (not inventoried, unreadable, escaped root, budget)."""


class ProjectSnapshot:
    def __init__(self, root: Path, files: Iterable[ProjectFile], read_budget_bytes: int) -> None:
        self.root = root.resolve(strict=True)
        self.files: dict[str, ProjectFile] = {f.path: f for f in files}
        self._budget = read_budget_bytes
        self._text_cache: dict[str, str] = {}
        self._ast_cache: dict[str, ast.Module | None] = {}
        self.parse_errors: dict[str, str] = {}
        self.dependencies: list[DeclaredDependency] = []
        """Declared dependencies, filled in by the analysis worker before adapters run."""
        self.imports: dict[str, ImportUse] = {}
        """Top-level import census, filled in by the analysis worker before adapters run."""

    @property
    def remaining_budget(self) -> int:
        return self._budget

    def files_of_kind(self, kind: FileKind, language: str | None = None) -> list[ProjectFile]:
        return [
            f
            for f in self.files.values()
            if f.kind is kind and (language is None or f.language == language)
        ]

    def read_text(self, rel_path: str) -> str:
        if rel_path in self._text_cache:
            return self._text_cache[rel_path]
        entry = self.files.get(rel_path)
        if entry is None or not entry.readable:
            raise SnapshotReadError(f"{rel_path!r} is not a readable inventoried file")
        raw = self.root / rel_path
        path = raw.resolve()
        if raw.is_symlink() or not path.is_relative_to(self.root):
            raise SnapshotReadError(f"{rel_path!r} resolves outside the project root")
        if entry.size > self._budget:
            raise SnapshotReadError("project read budget exhausted")
        data = path.read_bytes()
        if len(data) != entry.size:
            raise SnapshotReadError(f"{rel_path!r} changed since it was scanned")
        self._budget -= len(data)
        text = data.decode("utf-8", errors="replace")
        self._text_cache[rel_path] = text
        return text

    def parse_python(self, rel_path: str) -> ast.Module | None:
        """Parse (never execute) a Python file; None on syntax error or read refusal."""
        if rel_path in self._ast_cache:
            return self._ast_cache[rel_path]
        tree: ast.Module | None
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                tree = ast.parse(self.read_text(rel_path), filename=rel_path)
        except (SyntaxError, ValueError, SnapshotReadError, RecursionError) as exc:
            self.parse_errors[rel_path] = f"{type(exc).__name__}: {exc}"
            tree = None
        self._ast_cache[rel_path] = tree
        return tree
