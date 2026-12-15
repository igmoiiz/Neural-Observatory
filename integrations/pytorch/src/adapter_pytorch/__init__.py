"""PyTorch framework adapter: static discovery, plus inspection in the runtime agent."""

from datetime import UTC, datetime
from pathlib import Path

from adapter_pytorch.static import ADAPTER, ADAPTER_VERSION, StaticDiscoverer
from adapter_sdk import (
    AdapterCapabilities,
    DetectionEvidence,
    Discovery,
    FrameworkDetection,
    ProjectSnapshot,
)

CAPTURE_SCRIPT = Path(__file__).with_name("capture_script.py")
TELEMETRY_SCRIPT = Path(__file__).with_name("telemetry_script.py")
GENERATION_SCRIPT = Path(__file__).with_name("generation_script.py")
"""Runs in the target interpreter by file path. Importing this package never imports torch."""

TORCH_DISTRIBUTIONS = frozenset({"torch", "pytorch-lightning", "lightning", "torchvision"})


class PyTorchAdapter:
    def __init__(self, now: datetime | None = None) -> None:
        self._now = now

    def capabilities(self) -> AdapterCapabilities:
        return AdapterCapabilities(
            framework="pytorch",
            adapter=ADAPTER,
            adapter_version=ADAPTER_VERSION,
            detect=True,
            discover=True,
            inspect=True,
            trace=True,
            runtime_instrumentation=True,
            gradients=False,
            known_limitations=[
                "Shapes, parameter counts and data flow need an approved inspection run; a scan"
                " alone reports static findings only.",
                "Inspection captures one path in eval mode for one set of example input shapes."
                " Value-dependent control flow cannot be traced; the module tree is kept.",
                "Model classes are found by base-class resolution; dynamically created classes"
                " and bases imported from unresolvable third-party packages are missed.",
                "Training/inference script classification is heuristic.",
            ],
        )

    def detect(self, snapshot: ProjectSnapshot) -> FrameworkDetection | None:
        evidence: list[DetectionEvidence] = []
        version = None
        for dep in snapshot.dependencies:
            if dep.name in TORCH_DISTRIBUTIONS:
                evidence.append(
                    DetectionEvidence(
                        reason=f"declares dependency {dep.name}{dep.specifier or ''}",
                        source=dep.source,
                    )
                )
                if dep.name == "torch" and version is None:
                    version = dep.specifier
        use = snapshot.imports.get("torch")
        if use is not None:
            evidence.append(
                DetectionEvidence(
                    reason=f"`import torch` in {use.file_count} file(s)", source=use.first_seen
                )
            )
        if not evidence:
            return None
        return FrameworkDetection(
            framework="pytorch", adapter=ADAPTER, declared_version=version, evidence=evidence
        )

    def discover(self, snapshot: ProjectSnapshot) -> list[Discovery]:
        return StaticDiscoverer(snapshot, self._now or datetime.now(UTC)).discover()


__all__ = ["CAPTURE_SCRIPT", "GENERATION_SCRIPT", "TELEMETRY_SCRIPT", "PyTorchAdapter"]
