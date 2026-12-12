"""Safe file inventory of a project root (Security.md §4, §7, §14).

The scanner lists files; it never executes, imports or follows symlinks. It
honours ``.gitignore`` files (root and nested), excludes environments, caches
and build outputs by default, refuses sensitive files by name, lists datasets
and checkpoints without reading them, and stops at configurable limits.
"""

import fnmatch
import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath

import pathspec
from pydantic import BaseModel, ConfigDict

from adapter_sdk import FileKind, ProjectFile


@dataclass(frozen=True)
class ScanLimits:
    max_files: int = 50_000
    max_depth: int = 40
    max_read_file_bytes: int = 2 * 1024 * 1024
    read_budget_bytes: int = 256 * 1024 * 1024
    max_gitignore_bytes: int = 256 * 1024


DEFAULT_EXCLUDED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "env",
        "node_modules",
        "__pycache__",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        ".nox",
        ".idea",
        ".vscode",
        "build",
        "dist",
        ".eggs",
        ".ipynb_checkpoints",
        "site-packages",
        ".next",
        ".obsidian",
        "wandb",
        "mlruns",
        ".cache",
    }
)
SENSITIVE_DIRS = frozenset({".ssh", ".aws", ".gnupg", ".azure", ".kube", ".docker", ".env"})
SENSITIVE_FILE_PATTERNS = (
    ".env",
    ".env.*",
    "*.env",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*.kdbx",
    "id_rsa*",
    "id_dsa*",
    "id_ecdsa*",
    "id_ed25519*",
    ".netrc",
    ".pgpass",
    ".npmrc",
    ".pypirc",
    "credentials",
    "credentials.json",
    "secrets.*",
    "*.secret",
    "service-account*.json",
)

LANGUAGES = {
    ".py": "python",
    ".pyi": "python",
    ".ipynb": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".sh": "shell",
    ".ps1": "powershell",
    ".c": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cu": "cuda",
    ".h": "c",
    ".hpp": "cpp",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".jl": "julia",
    ".r": "r",
}
CONFIG_EXT = frozenset({".yaml", ".yml", ".toml", ".json", ".cfg", ".ini"})
DOC_EXT = frozenset({".md", ".rst", ".txt"})
DATA_EXT = frozenset(
    {
        ".csv",
        ".tsv",
        ".parquet",
        ".arrow",
        ".feather",
        ".npy",
        ".npz",
        ".jsonl",
        ".tfrecord",
        ".h5ad",
        ".zarr",
        ".lmdb",
        ".idx",
        ".tar",
        ".zip",
        ".gz",
        ".bz2",
        ".xz",
    }
)
CHECKPOINT_FORMATS = {
    ".pt": ("pytorch", True),
    ".pth": ("pytorch", True),
    ".ckpt": ("checkpoint", True),
    ".bin": ("binary (often PyTorch pickle)", True),
    ".pkl": ("pickle", True),
    ".pickle": ("pickle", True),
    ".joblib": ("joblib", True),
    ".safetensors": ("safetensors", False),
    ".onnx": ("onnx", False),
    ".h5": ("hdf5", False),
    ".keras": ("keras", False),
    ".gguf": ("gguf", False),
    ".tflite": ("tflite", False),
    ".msgpack": ("msgpack", False),
}
TEXT_EXT = frozenset(LANGUAGES) | CONFIG_EXT | DOC_EXT | {".gitignore", ".cfg", ""}


class ExclusionReason(StrEnum):
    DEFAULT_EXCLUDED = "default_excluded"
    GITIGNORED = "gitignored"
    SENSITIVE = "sensitive"
    SYMLINK = "symlink"
    NOT_REGULAR = "not_regular_file"
    TOO_DEEP = "too_deep"
    UNREADABLE = "unreadable"


class ExcludedPath(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    path: str
    is_dir: bool
    reason: ExclusionReason


class ScanResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    root: str
    files: list[ProjectFile]
    excluded: list[ExcludedPath]
    truncated: bool
    truncation_reasons: list[str]
    total_size: int


def _sensitive(name: str) -> bool:
    lowered = name.lower()
    return any(fnmatch.fnmatchcase(lowered, pattern) for pattern in SENSITIVE_FILE_PATTERNS)


def is_sensitive_path(rel_path: str) -> bool:
    """True if the scanner would refuse this relative path as a secret."""
    *dirs, name = rel_path.split("/")
    return _sensitive(name) or any(d.lower() in SENSITIVE_DIRS for d in dirs)


def _classify(
    name: str, size: int, limits: ScanLimits
) -> tuple[FileKind, str | None, bool, str | None]:
    suffix = PurePosixPath(name).suffix.lower()
    language = LANGUAGES.get(suffix)
    if suffix in CHECKPOINT_FORMATS:
        fmt, pickled = CHECKPOINT_FORMATS[suffix]
        note = f"{fmt} artifact; never loaded during scanning"
        if pickled:
            note += " (pickle-based: may execute code if loaded)"
        return FileKind.CHECKPOINT, None, False, note
    if suffix in DATA_EXT:
        return FileKind.DATA, None, False, "dataset or archive; not read by default"
    if suffix == ".ipynb":
        kind = FileKind.NOTEBOOK
    elif language is not None:
        kind = FileKind.SOURCE
    elif suffix in CONFIG_EXT:
        kind = FileKind.CONFIG
    elif suffix in DOC_EXT:
        kind = FileKind.DOCUMENTATION
    else:
        kind = FileKind.OTHER
    text_like = suffix in TEXT_EXT or kind is not FileKind.OTHER
    if not text_like:
        return kind, language, False, "unrecognized type; not read"
    if size > limits.max_read_file_bytes:
        return kind, language, False, f"larger than {limits.max_read_file_bytes} bytes; not read"
    return kind, language, True, None


@dataclass
class _Frame:
    path: Path
    rel: PurePosixPath
    depth: int
    ignores: tuple[tuple[PurePosixPath, pathspec.PathSpec], ...]


def _ignored(rel: PurePosixPath, is_dir: bool, frame: _Frame) -> bool:
    result = False
    for base, spec in frame.ignores:
        sub = rel.relative_to(base).as_posix() if base.parts else rel.as_posix()
        if is_dir:
            sub += "/"
        match = spec.check_file(sub)
        if match.include is not None:
            result = match.include
    return result


def _load_gitignore(directory: Path, limits: ScanLimits) -> pathspec.PathSpec | None:
    candidate = directory / ".gitignore"
    try:
        if candidate.is_symlink() or not candidate.is_file():
            return None
        if candidate.stat().st_size > limits.max_gitignore_bytes:
            return None
        lines = candidate.read_text("utf-8", errors="replace").splitlines()
    except OSError:
        return None
    return pathspec.GitIgnoreSpec.from_lines(lines)


def scan_project(root: Path, limits: ScanLimits | None = None) -> ScanResult:
    """Inventory ``root`` without executing anything. ``root`` must be a directory."""
    limits = limits or ScanLimits()
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(str(root))

    files: list[ProjectFile] = []
    excluded: list[ExcludedPath] = []
    reasons: list[str] = []
    total_size = 0
    stack = [_Frame(root, PurePosixPath(), 0, ())]

    while stack:
        frame = stack.pop()
        spec = _load_gitignore(frame.path, limits)
        ignores = frame.ignores + (((frame.rel, spec),) if spec is not None else ())
        frame = _Frame(frame.path, frame.rel, frame.depth, ignores)
        try:
            entries = sorted(os.scandir(frame.path), key=lambda e: e.name)
        except OSError:
            excluded.append(
                ExcludedPath(
                    path=frame.rel.as_posix() or ".", is_dir=True, reason=ExclusionReason.UNREADABLE
                )
            )
            continue
        subdirs: list[_Frame] = []
        for entry in entries:
            rel = frame.rel / entry.name
            rel_text = rel.as_posix()
            if entry.is_symlink() or entry.is_junction():
                excluded.append(
                    ExcludedPath(path=rel_text, is_dir=False, reason=ExclusionReason.SYMLINK)
                )
                continue
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
                is_file = entry.is_file(follow_symlinks=False)
            except OSError:
                is_dir = is_file = False
            if is_dir:
                lowered = entry.name.lower()
                reason: ExclusionReason | None = None
                if lowered in SENSITIVE_DIRS:
                    reason = ExclusionReason.SENSITIVE
                elif entry.name in DEFAULT_EXCLUDED_DIRS or lowered.endswith(".egg-info"):
                    reason = ExclusionReason.DEFAULT_EXCLUDED
                elif _ignored(rel, True, frame):
                    reason = ExclusionReason.GITIGNORED
                elif frame.depth + 1 > limits.max_depth:
                    reason = ExclusionReason.TOO_DEEP
                if reason is not None:
                    excluded.append(ExcludedPath(path=rel_text, is_dir=True, reason=reason))
                    if reason is ExclusionReason.TOO_DEEP and "max_depth" not in reasons:
                        reasons.append("max_depth")
                    continue
                subdirs.append(_Frame(Path(entry.path), rel, frame.depth + 1, ignores))
                continue
            if not is_file:
                excluded.append(
                    ExcludedPath(path=rel_text, is_dir=False, reason=ExclusionReason.NOT_REGULAR)
                )
                continue
            if _sensitive(entry.name):
                excluded.append(
                    ExcludedPath(path=rel_text, is_dir=False, reason=ExclusionReason.SENSITIVE)
                )
                continue
            if _ignored(rel, False, frame):
                excluded.append(
                    ExcludedPath(path=rel_text, is_dir=False, reason=ExclusionReason.GITIGNORED)
                )
                continue
            if len(files) >= limits.max_files:
                if "max_files" not in reasons:
                    reasons.append("max_files")
                stack.clear()
                subdirs.clear()
                break
            try:
                size = entry.stat(follow_symlinks=False).st_size
            except OSError:
                excluded.append(
                    ExcludedPath(path=rel_text, is_dir=False, reason=ExclusionReason.UNREADABLE)
                )
                continue
            kind, language, readable, note = _classify(entry.name, size, limits)
            files.append(
                ProjectFile(
                    path=rel_text,
                    size=size,
                    kind=kind,
                    language=language,
                    readable=readable,
                    note=note,
                )
            )
            total_size += size
        stack.extend(reversed(subdirs))

    files.sort(key=lambda f: f.path)
    excluded.sort(key=lambda e: e.path)
    return ScanResult(
        root=str(root),
        files=files,
        excluded=excluded,
        truncated=bool(reasons),
        truncation_reasons=reasons,
        total_size=total_size,
    )
