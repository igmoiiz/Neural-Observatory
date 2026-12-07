"""Declared-dependency extraction from manifests. Parses text only; never runs setup.py."""

import ast
import configparser
import re
import tomllib
from typing import Any

from adapter_sdk import DeclaredDependency, ProjectSnapshot, SnapshotReadError
from no_ir import SourceRef

_REQ = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(.*?)\s*(?:;.*)?$")


Dependency = DeclaredDependency


def normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _parse_requirement(text: str) -> tuple[str, str | None] | None:
    text = text.split("#", 1)[0].strip()
    if not text or text.startswith(("-", "git+", "http:", "https:", "file:", ".")):
        return None
    match = _REQ.match(text)
    if match is None:
        return None
    spec = match.group(3).strip() or None
    return normalize_name(match.group(1)), spec


def _from_list(items: Any, path: str, group: str | None) -> list[Dependency]:
    out = []
    if isinstance(items, list):
        for item in items:
            if isinstance(item, str) and (parsed := _parse_requirement(item)):
                out.append(
                    Dependency(
                        name=parsed[0],
                        specifier=parsed[1],
                        source=SourceRef(path=path),
                        group=group,
                    )
                )
    return out


def _pyproject(text: str, path: str) -> list[Dependency]:
    data = tomllib.loads(text)
    project = data.get("project", {})
    deps = _from_list(project.get("dependencies"), path, None)
    for group, items in (project.get("optional-dependencies") or {}).items():
        deps += _from_list(items, path, str(group))
    poetry = data.get("tool", {}).get("poetry", {}).get("dependencies", {})
    for name, spec in poetry.items() if isinstance(poetry, dict) else ():
        if normalize_name(name) == "python":
            continue
        version = spec if isinstance(spec, str) else (spec or {}).get("version")
        deps.append(
            Dependency(
                name=normalize_name(name),
                specifier=version,
                source=SourceRef(path=path),
                group="poetry",
            )
        )
    return deps


def _requirements(text: str, path: str) -> list[Dependency]:
    out = []
    for number, line in enumerate(text.splitlines(), start=1):
        if parsed := _parse_requirement(line):
            out.append(
                Dependency(
                    name=parsed[0],
                    specifier=parsed[1],
                    source=SourceRef(path=path, line_start=number),
                )
            )
    return out


def _setup_cfg(text: str, path: str) -> list[Dependency]:
    parser = configparser.ConfigParser()
    parser.read_string(text)
    raw = parser.get("options", "install_requires", fallback="")
    return _from_list([line for line in raw.splitlines() if line.strip()], path, None)


def _setup_py(snapshot: ProjectSnapshot, path: str) -> list[Dependency]:
    """Read literal ``install_requires=[...]`` from the AST; the file is never executed."""
    tree = snapshot.parse_python(path)
    if tree is None:
        return []
    out: list[Dependency] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for kw in node.keywords:
                if kw.arg == "install_requires":
                    try:
                        value = ast.literal_eval(kw.value)
                    except ValueError:
                        continue
                    out += _from_list(
                        list(value) if isinstance(value, (list, tuple)) else None, path, None
                    )
    return out


def extract_dependencies(snapshot: ProjectSnapshot) -> tuple[list[Dependency], list[str]]:
    """Return declared dependencies and human-readable notes about unparsed manifests."""
    deps: list[Dependency] = []
    notes: list[str] = []
    for path in sorted(snapshot.files):
        name = path.rsplit("/", 1)[-1].lower()
        if not snapshot.files[path].readable:
            continue
        try:
            if name == "pyproject.toml":
                deps += _pyproject(snapshot.read_text(path), path)
            elif name == "pipfile":
                packages = tomllib.loads(snapshot.read_text(path)).get("packages", {})
                for dep, spec in packages.items():
                    deps.append(
                        Dependency(
                            name=normalize_name(dep),
                            specifier=spec if isinstance(spec, str) else None,
                            source=SourceRef(path=path),
                        )
                    )
            elif re.fullmatch(r"requirements[\w.-]*\.(txt|in)", name):
                deps += _requirements(snapshot.read_text(path), path)
            elif name == "setup.cfg":
                deps += _setup_cfg(snapshot.read_text(path), path)
            elif name == "setup.py":
                deps += _setup_py(snapshot, path)
            elif name in ("environment.yml", "environment.yaml"):
                notes.append(f"{path}: conda environment files are not parsed yet")
        except (tomllib.TOMLDecodeError, configparser.Error, SnapshotReadError) as exc:
            notes.append(f"{path}: could not parse ({type(exc).__name__})")
    return deps, notes
