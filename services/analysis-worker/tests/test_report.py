from datetime import UTC, datetime
from pathlib import Path

from adapter_pytorch import PyTorchAdapter
from adapter_sdk import DiscoveryKind
from observatory_scanner import DiscoveryReport, analyze_project

NOW = datetime(2026, 12, 7, tzinfo=UTC)


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_dependency_manifests(tmp_path):
    write(
        tmp_path,
        "pyproject.toml",
        """
[project]
dependencies = ["torch>=2.1", "numpy"]
[project.optional-dependencies]
viz = ["matplotlib>=3.7"]
[tool.poetry.dependencies]
python = "^3.12"
Transformers = {version = "^4.40"}
""",
    )
    write(
        tmp_path,
        "requirements-dev.txt",
        "# comment\npytest==8.0  # pinned\n-r base.txt\ngit+https://x/y\n"
        "scikit_learn>=1.4 ; python_version>'3.8'\n",
    )
    write(tmp_path, "setup.cfg", "[options]\ninstall_requires =\n    pyyaml>=6\n")
    write(tmp_path, "Pipfile", '[packages]\nrequests = "*"\n')
    write(tmp_path, "environment.yml", "dependencies: [python]\n")
    report = analyze_project(tmp_path, [], now=NOW)
    got = {(d.name, d.specifier, d.group) for d in report.dependencies}
    assert {
        ("torch", ">=2.1", None),
        ("numpy", None, None),
        ("matplotlib", ">=3.7", "viz"),
        ("transformers", "^4.40", "poetry"),
        ("pytest", "==8.0", None),
        ("scikit-learn", ">=1.4", None),
        ("pyyaml", ">=6", None),
        ("requests", "*", None),
    } <= got
    assert not any(d.name == "python" for d in report.dependencies)
    req = next(d for d in report.dependencies if d.name == "pytest")
    assert req.source.path == "requirements-dev.txt" and req.source.line_start == 2
    assert any("environment.yml" in n for n in report.notes)


def test_malformed_manifest_is_noted_not_fatal(tmp_path):
    write(tmp_path, "pyproject.toml", "[project\nbroken")
    report = analyze_project(tmp_path, [], now=NOW)
    assert any("pyproject.toml" in n for n in report.notes)


def test_frameworks_without_adapter_are_reported_honestly(tmp_path):
    write(tmp_path, "tf_model.py", "import tensorflow as tf\n")
    write(tmp_path, "pt_model.py", "import torch\n")
    report = analyze_project(tmp_path, [PyTorchAdapter(NOW)], now=NOW)
    by_name = {f.framework: f for f in report.frameworks}
    assert by_name["pytorch"].adapter == "pytorch-static"
    assert by_name["tensorflow"].adapter is None
    assert any("tensorflow detected but no adapter" in n for n in report.notes)


def test_generic_discoveries(tmp_path):
    write(tmp_path, "train.py", "def main():\n    pass\n\nif __name__ == '__main__':\n    main()\n")
    write(tmp_path, "configs/small.yaml", "d_model: 64\n")
    (tmp_path / "ckpt.pth").write_bytes(b"\x80\x04")
    report = analyze_project(tmp_path, [], now=NOW)
    kinds = {(d.kind, d.name) for d in report.discoveries}
    assert (DiscoveryKind.ENTRY_POINT, "train.py") in kinds
    assert (DiscoveryKind.CONFIG_FILE, "small.yaml") in kinds
    assert (DiscoveryKind.CHECKPOINT, "ckpt.pth") in kinds
    entry = next(d for d in report.discoveries if d.kind is DiscoveryKind.ENTRY_POINT)
    assert entry.source.line_start == 4


def test_report_round_trips_and_is_deterministic(tmp_path):
    write(tmp_path, "m.py", "import torch\nclass A(torch.nn.Module):\n    pass\n")
    first = analyze_project(tmp_path, [PyTorchAdapter(NOW)], now=NOW)
    second = analyze_project(tmp_path, [PyTorchAdapter(NOW)], now=NOW)
    assert first == second
    assert DiscoveryReport.model_validate_json(first.model_dump_json()) == first
    assert first.adapters[0].inspect is False
