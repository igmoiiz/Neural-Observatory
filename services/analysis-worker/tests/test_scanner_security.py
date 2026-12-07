"""Scanner safety tests (Security.md §4, §7, §14, §17)."""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from adapter_pytorch import PyTorchAdapter
from adapter_sdk import FileKind, ProjectSnapshot, SnapshotReadError
from observatory_scanner import ExclusionReason, ScanLimits, analyze_project, scan_project

NOW = datetime(2026, 12, 7, tzinfo=UTC)


def write(root: Path, rel: str, text: str = "x") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def paths(result) -> set[str]:
    return {f.path for f in result.files}


def reasons(result) -> dict[str, ExclusionReason]:
    return {e.path: e.reason for e in result.excluded}


def test_gitignore_root_nested_and_negation(tmp_path):
    write(tmp_path, ".gitignore", "*.log\nlogs/\n!keep.log\n")
    write(tmp_path, "a.log")
    write(tmp_path, "keep.log")
    write(tmp_path, "logs/x.txt")
    write(tmp_path, "pkg/.gitignore", "generated.py\n")
    write(tmp_path, "pkg/generated.py")
    write(tmp_path, "pkg/real.py")
    write(tmp_path, "other/generated.py")
    result = scan_project(tmp_path)
    assert {"keep.log", "pkg/real.py", "other/generated.py"} <= paths(result)
    r = reasons(result)
    assert r["a.log"] is ExclusionReason.GITIGNORED
    assert r["logs"] is ExclusionReason.GITIGNORED
    assert r["pkg/generated.py"] is ExclusionReason.GITIGNORED


@pytest.mark.parametrize(
    "rel",
    [
        ".venv/lib/x.py",
        "node_modules/a/b.js",
        "__pycache__/m.pyc",
        "build/out.py",
        "dist/pkg.py",
        ".git/config",
        "pkg.egg-info/PKG-INFO",
    ],
)
def test_default_excluded_directories(tmp_path, rel):
    write(tmp_path, rel)
    write(tmp_path, "main.py")
    result = scan_project(tmp_path)
    assert paths(result) == {"main.py"}
    assert reasons(result)[rel.split("/")[0]] is ExclusionReason.DEFAULT_EXCLUDED


@pytest.mark.parametrize(
    "rel",
    [
        ".env",
        ".env.local",
        "prod.env",
        "server.pem",
        "tls.key",
        "id_rsa",
        "id_ed25519.pub",
        ".netrc",
        "credentials.json",
        "secrets.yaml",
        ".ssh/config",
        ".aws/credentials",
    ],
)
def test_sensitive_files_are_never_listed_or_read(tmp_path, rel):
    write(tmp_path, rel, "SECRET=hunter2")
    result = scan_project(tmp_path)
    assert not any("hunter2" in f.path for f in result.files)
    assert paths(result) == set()
    assert reasons(result)[rel.split("/")[0]] is ExclusionReason.SENSITIVE
    report = analyze_project(tmp_path, [PyTorchAdapter(NOW)], now=NOW)
    assert "hunter2" not in report.model_dump_json()


def test_symlinks_are_never_followed(tmp_path):
    outside = tmp_path / "outside"
    write(outside, "secret.py", "TOKEN = 'leak'")
    root = tmp_path / "repo"
    write(root, "main.py")
    try:
        os.symlink(outside, root / "linkdir", target_is_directory=True)
        os.symlink(outside / "secret.py", root / "link.py")
    except OSError:
        pytest.skip("symlink creation not permitted on this system")
    result = scan_project(root)
    assert paths(result) == {"main.py"}
    assert reasons(result) == {
        "link.py": ExclusionReason.SYMLINK,
        "linkdir": ExclusionReason.SYMLINK,
    }


def test_checkpoints_and_data_are_listed_but_not_readable(tmp_path):
    write(tmp_path, "ckpt/model.pt", "pickle-bytes")
    write(tmp_path, "weights.safetensors", "bytes")
    write(tmp_path, "data/train.csv", "a,b")
    result = scan_project(tmp_path)
    by_path = {f.path: f for f in result.files}
    assert by_path["ckpt/model.pt"].kind is FileKind.CHECKPOINT
    assert not by_path["ckpt/model.pt"].readable
    assert "pickle" in by_path["ckpt/model.pt"].note
    assert "pickle" not in by_path["weights.safetensors"].note
    assert by_path["data/train.csv"].kind is FileKind.DATA
    assert not by_path["data/train.csv"].readable


def test_oversized_and_unknown_binary_files_not_readable(tmp_path):
    write(tmp_path, "big.py", "x" * 2048)
    (tmp_path / "blob.weird").write_bytes(b"\x00\x01")
    result = scan_project(tmp_path, ScanLimits(max_read_file_bytes=1024))
    by_path = {f.path: f for f in result.files}
    assert not by_path["big.py"].readable
    assert not by_path["blob.weird"].readable


def test_max_files_truncates_and_reports(tmp_path):
    for i in range(10):
        write(tmp_path, f"f{i}.py")
    result = scan_project(tmp_path, ScanLimits(max_files=3))
    assert len(result.files) == 3
    assert result.truncated and result.truncation_reasons == ["max_files"]


def test_max_depth_reports(tmp_path):
    write(tmp_path, "a/b/c/d/deep.py")
    result = scan_project(tmp_path, ScanLimits(max_depth=2))
    assert "a/b/c/d/deep.py" not in paths(result)
    assert result.truncated and "max_depth" in result.truncation_reasons


def test_scanning_never_executes_project_code(tmp_path):
    sentinel = tmp_path / "EXECUTED"
    payload = f"open({str(sentinel)!r}, 'w').write('ran')\n"
    repo = tmp_path / "repo"
    write(
        repo,
        "setup.py",
        payload + "from setuptools import setup\nsetup(install_requires=['torch'])\n",
    )
    write(repo, "pkg/__init__.py", payload)
    write(repo, "pkg/model.py", payload + "import torch\nclass M(torch.nn.Module):\n    pass\n")
    write(repo, "conftest.py", payload)
    write(
        repo,
        "nb.ipynb",
        '{"cells": [{"cell_type": "code", "source": ["'
        + payload.strip().replace('"', '\\"')
        + '"]}]}',
    )
    report = analyze_project(repo, [PyTorchAdapter(NOW)], now=NOW)
    assert not sentinel.exists()
    assert report.executed_code is False
    assert any(d.name == "M" for d in report.discoveries)
    assert any(d.name == "torch" for d in report.dependencies)


def test_root_must_exist_and_be_directory(tmp_path):
    with pytest.raises(FileNotFoundError):
        scan_project(tmp_path / "missing")
    write(tmp_path, "f.txt")
    with pytest.raises(NotADirectoryError):
        scan_project(tmp_path / "f.txt")


# ------------------------------------------------------------------ snapshot


def snapshot_for(root: Path, budget: int = 10_000) -> ProjectSnapshot:
    result = scan_project(root)
    return ProjectSnapshot(Path(result.root), result.files, budget)


def test_snapshot_refuses_uninventoried_and_unreadable(tmp_path):
    write(tmp_path, ".env", "SECRET=1")
    write(tmp_path, "m.pt", "x")
    write(tmp_path, "ok.py", "x = 1")
    snap = snapshot_for(tmp_path)
    assert snap.read_text("ok.py") == "x = 1"
    for rel in (".env", "m.pt", "../outside.py", "missing.py"):
        with pytest.raises(SnapshotReadError):
            snap.read_text(rel)


def test_snapshot_budget_enforced(tmp_path):
    write(tmp_path, "a.py", "a" * 60)
    write(tmp_path, "b.py", "b" * 60)
    snap = snapshot_for(tmp_path, budget=100)
    snap.read_text("a.py")
    with pytest.raises(SnapshotReadError, match="budget"):
        snap.read_text("b.py")


def test_snapshot_detects_file_changed_after_scan(tmp_path):
    path = write(tmp_path, "a.py", "short")
    snap = snapshot_for(tmp_path)
    path.write_text("much longer content now")
    with pytest.raises(SnapshotReadError, match="changed"):
        snap.read_text("a.py")


def test_syntax_errors_are_recorded_not_raised(tmp_path):
    write(tmp_path, "broken.py", "def (:\n")
    report = analyze_project(tmp_path, [PyTorchAdapter(NOW)], now=NOW)
    assert "broken.py" in report.parse_errors
