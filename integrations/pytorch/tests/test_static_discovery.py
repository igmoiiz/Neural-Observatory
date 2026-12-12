"""PyTorch static discovery on small deterministic source fixtures (never executed)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from adapter_pytorch import PyTorchAdapter
from adapter_sdk import Classification, Discovery, DiscoveryKind
from no_ir import EvidenceKind
from observatory_scanner import analyze_project

NOW = datetime(2026, 12, 7, tzinfo=UTC)

FILES = {
    "pkg/__init__.py": "from .blocks import ResidualBlock\n",
    "pkg/base.py": "from torch import nn\n\nclass Base(nn.Module):\n    pass\n",
    "pkg/blocks.py": (
        "import torch.nn as tnn\n"
        "from .base import Base\n\n"
        "class ResidualBlock(Base):\n"
        "    def __init__(self, dim: int):\n"
        "        super().__init__()\n"
        "        self.fc = tnn.Linear(dim, dim, bias=False)\n"
        "        self.act = tnn.ReLU()\n"
        "        self.scale = tnn.Parameter(torch.ones(dim))\n"
        "    def forward(self, x):\n"
        "        return x + self.act(self.fc(x))\n"
    ),
    "pkg/net.py": (
        "import torch\n"
        "from torch.nn import Module, ModuleList, Conv2d\n"
        "from pkg import ResidualBlock\n"
        "from pkg.config import NetConfig\n\n"
        "class Net(Module):\n"
        "    def __init__(self, cfg: NetConfig):\n"
        "        super().__init__()\n"
        "        self.conv = Conv2d(3, 8, kernel_size=3)\n"
        "        self.blocks = ModuleList([ResidualBlock(cfg.dim) for _ in range(cfg.depth)])\n"
        "    def forward(self, x):\n"
        "        return x\n"
    ),
    "pkg/config.py": (
        "from dataclasses import dataclass\n\n"
        "@dataclass(frozen=True)\n"
        "class NetConfig:\n"
        "    dim: int = 64\n"
        "    depth: int = 2\n"
    ),
    "pkg/hf.py": (
        "from transformers import PreTrainedModel, PretrainedConfig\n\n"
        "class TinyConfig(PretrainedConfig):\n"
        "    model_type = 'tiny'\n\n"
        "class TinyModel(PreTrainedModel):\n"
        "    config_class = TinyConfig\n"
    ),
    "pkg/not_a_model.py": (
        "from somewhere import Thing\n\n"
        "class Lookalike(Thing):\n"
        "    def forward(self, x):\n"
        "        return x\n\n"
        "class Plain:\n"
        "    pass\n"
    ),
    "train.py": (
        "import torch\n"
        "def run(model, opt, batch):\n"
        "    opt.zero_grad()\n"
        "    loss = model(batch).sum()\n"
        "    loss.backward()\n"
        "    opt.step()\n"
    ),
    "infer.py": (
        "import torch\n"
        "def run(model, x):\n"
        "    with torch.no_grad():\n"
        "        return model.generate(x)\n"
    ),
    "tests/test_net.py": ("import torch\n\nclass Dummy(torch.nn.Module):\n    pass\n"),
    "pyproject.toml": '[project]\ndependencies = ["torch>=2.2"]\n',
}


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    root: Path = tmp_path_factory.mktemp("proj")
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return analyze_project(root, [PyTorchAdapter(NOW)], now=NOW)


def models(report) -> dict[str, Discovery]:
    return {d.qualified_name: d for d in report.discoveries if d.kind is DiscoveryKind.MODEL_CLASS}


def test_detection_uses_dependency_and_imports(report):
    (fw,) = [f for f in report.frameworks if f.framework == "pytorch"]
    assert fw.declared_version == ">=2.2"
    reasons = " ".join(e.reason for e in fw.evidence)
    assert "declares dependency torch" in reasons and "import torch" in reasons


def test_model_classes_resolved_through_aliases_and_inheritance(report):
    found = models(report)
    assert set(found) == {
        "pkg.base.Base",
        "pkg.blocks.ResidualBlock",
        "pkg.net.Net",
        "pkg.hf.TinyModel",
        "tests.test_net.Dummy",
    }
    block = found["pkg.blocks.ResidualBlock"]
    assert block.details["inheritance_chain"] == ["pkg.base.Base", "torch.nn.Module"]
    assert block.classification is Classification.DIRECT


def test_non_modules_are_not_reported(report):
    names = {d.name for d in report.discoveries}
    assert "Lookalike" not in names and "Plain" not in names


def test_init_attribute_calls_and_module_kind(report):
    block = models(report)["pkg.blocks.ResidualBlock"]
    calls = {c["attribute"]: c for c in block.details["init_attribute_calls"]}
    assert calls["fc"]["call"] == "torch.nn.Linear"
    assert calls["fc"]["args"] == [{"expr": "dim"}, {"expr": "dim"}]
    assert calls["fc"]["kwargs"] == {"bias": False}
    assert calls["fc"]["constructs_module"] is True
    assert calls["scale"]["constructs_module"] is False
    net = models(report)["pkg.net.Net"]
    net_calls = {c["attribute"]: c for c in net.details["init_attribute_calls"]}
    assert net_calls["conv"]["kwargs"] == {"kernel_size": 3}
    assert net_calls["blocks"]["call"] == "torch.nn.ModuleList"


def test_root_and_submodule_roles(report):
    found = models(report)
    assert found["pkg.net.Net"].details["used_as_submodule"] is False
    # Used only inside a ModuleList comprehension: still recognised as a submodule.
    assert found["pkg.blocks.ResidualBlock"].details["used_as_submodule"] is True
    assert found["tests.test_net.Dummy"].details["in_tests"] is True
    assert found["pkg.net.Net"].details["in_tests"] is False


def test_init_signature(report):
    net = models(report)["pkg.net.Net"]
    assert net.details["init_parameters"] == [{"name": "cfg", "annotation": "NetConfig"}]


def test_config_classes(report):
    configs = {d.name: d for d in report.discoveries if d.kind is DiscoveryKind.CONFIG_CLASS}
    assert configs["NetConfig"].classification is Classification.HEURISTIC
    assert configs["NetConfig"].details["fields"] == [
        {"name": "dim", "annotation": "int", "default": 64},
        {"name": "depth", "annotation": "int", "default": 2},
    ]
    assert configs["TinyConfig"].classification is Classification.DIRECT


def test_training_and_inference_scripts_are_heuristic(report):
    scripts = {
        (d.kind, d.source.path): d
        for d in report.discoveries
        if d.kind in (DiscoveryKind.TRAINING_SCRIPT, DiscoveryKind.INFERENCE_SCRIPT)
    }
    assert set(scripts) == {
        (DiscoveryKind.TRAINING_SCRIPT, "train.py"),
        (DiscoveryKind.INFERENCE_SCRIPT, "infer.py"),
    }
    assert all(d.classification is Classification.HEURISTIC for d in scripts.values())


def test_every_discovery_has_static_provenance_with_source(report):
    for d in report.discoveries:
        assert d.provenance and all(p.kind is EvidenceKind.STATIC for p in d.provenance)
        assert all(p.source is not None for p in d.provenance)
    net = models(report)["pkg.net.Net"]
    assert net.source.path == "pkg/net.py" and net.source.line_start == 6


def test_capabilities_are_honest():
    caps = PyTorchAdapter(NOW).capabilities()
    assert caps.detect and caps.discover and caps.inspect and caps.trace
    assert not (caps.runtime_instrumentation or caps.gradients)
    assert caps.known_limitations
