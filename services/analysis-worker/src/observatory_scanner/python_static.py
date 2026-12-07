"""Framework-neutral static facts from Python sources: import census and entry points."""

import ast

from adapter_sdk import FileKind, ImportUse, ProjectSnapshot
from no_ir import SourceRef


def import_census(snapshot: ProjectSnapshot) -> dict[str, ImportUse]:
    counts: dict[str, int] = {}
    first_seen: dict[str, SourceRef] = {}
    for f in snapshot.files_of_kind(FileKind.SOURCE, "python"):
        if not f.readable:
            continue
        tree = snapshot.parse_python(f.path)
        if tree is None:
            continue
        seen: set[str] = set()
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            for name in names:
                top = name.split(".", 1)[0]
                if top not in seen:
                    seen.add(top)
                    counts[top] = counts.get(top, 0) + 1
                    first_seen.setdefault(top, SourceRef(path=f.path, line_start=node.lineno))
    return {
        name: ImportUse(module=name, file_count=count, first_seen=first_seen[name])
        for name, count in sorted(counts.items())
    }


def _is_main_guard(test: ast.expr) -> bool:
    if not isinstance(test, ast.Compare) or len(test.comparators) != 1:
        return False
    sides = [test.left, test.comparators[0]]
    has_name = any(isinstance(s, ast.Name) and s.id == "__name__" for s in sides)
    has_main = any(isinstance(s, ast.Constant) and s.value == "__main__" for s in sides)
    return has_name and has_main and isinstance(test.ops[0], ast.Eq)


def main_guards(snapshot: ProjectSnapshot) -> list[SourceRef]:
    """Files with a top-level ``if __name__ == "__main__":`` block."""
    found = []
    for f in snapshot.files_of_kind(FileKind.SOURCE, "python"):
        tree = snapshot.parse_python(f.path) if f.readable else None
        if tree is None:
            continue
        for node in tree.body:
            if isinstance(node, ast.If) and _is_main_guard(node.test):
                found.append(SourceRef(path=f.path, line_start=node.lineno))
                break
    return found
