"""PyTorch framework adapter (static detection and discovery only)."""

from datetime import UTC, datetime

from adapter_pytorch.static import ADAPTER, ADAPTER_VERSION, StaticDiscoverer
from adapter_sdk import (
    AdapterCapabilities,
    DetectionEvidence,
    Discovery,
    FrameworkDetection,
    ProjectSnapshot,
)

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
            inspect=False,
            trace=False,
            runtime_instrumentation=False,
            gradients=False,
            known_limitations=[
                "Static only: no shapes, parameter counts or traced edges until structural"
                " inspection (phase 6) runs in the approved runtime agent.",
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


__all__ = ["PyTorchAdapter"]
