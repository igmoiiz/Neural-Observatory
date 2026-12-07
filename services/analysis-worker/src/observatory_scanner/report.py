"""Discovery report: scan + dependencies + framework detection + adapter discoveries."""

from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import AwareDatetime, BaseModel, ConfigDict

from adapter_sdk import (
    AdapterCapabilities,
    Classification,
    DeclaredDependency,
    DetectionEvidence,
    Discovery,
    DiscoveryKind,
    FileKind,
    FrameworkAdapter,
    FrameworkDetection,
    ImportUse,
    ProjectSnapshot,
)
from no_ir import EvidenceKind, Provenance, SourceRef
from observatory_scanner.dependencies import extract_dependencies
from observatory_scanner.python_static import import_census, main_guards
from observatory_scanner.scanner import ExcludedPath, ScanLimits, scan_project

REPORT_SCHEMA_VERSION = "0.1.0"
SCANNER = "observatory-scanner"
SCANNER_VERSION = "0.1.0"

# Frameworks reported from imports/dependencies when no adapter claims them.
KNOWN_FRAMEWORKS: dict[str, tuple[str, ...]] = {
    "pytorch": ("torch",),
    "huggingface": ("transformers",),
    "tensorflow": ("tensorflow", "keras"),
    "jax": ("jax", "flax"),
    "scikit-learn": ("sklearn", "scikit-learn"),
    "onnx": ("onnx", "onnxruntime"),
    "langchain": ("langchain", "langchain-core", "langchain_core"),
    "llamaindex": ("llama_index", "llama-index"),
    "haystack": ("haystack", "haystack-ai"),
}


class ScanSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    file_count: int
    readable_count: int
    total_size: int
    files_by_kind: dict[str, int]
    languages: dict[str, int]
    excluded_count: int
    truncated: bool
    truncation_reasons: list[str]


class DiscoveryReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    report_schema_version: str = REPORT_SCHEMA_VERSION
    scanner: str = SCANNER
    scanner_version: str = SCANNER_VERSION
    root: str
    scanned_at: AwareDatetime
    summary: ScanSummary
    excluded: list[ExcludedPath]
    dependencies: list[DeclaredDependency]
    imports: list[ImportUse]
    frameworks: list[FrameworkDetection]
    adapters: list[AdapterCapabilities]
    discoveries: list[Discovery]
    parse_errors: dict[str, str]
    notes: list[str]
    executed_code: bool = False
    """Always False: scanning never runs project code. Kept explicit for the UI and audits."""


def _generic_discoveries(snapshot: ProjectSnapshot, now: datetime) -> list[Discovery]:
    def prov(source: SourceRef, detail: str) -> list[Provenance]:
        return [
            Provenance(
                kind=EvidenceKind.STATIC,
                method="scanner",
                adapter=SCANNER,
                adapter_version=SCANNER_VERSION,
                source=source,
                captured_at=now,
                detail=detail,
            )
        ]

    out: list[Discovery] = []
    for ref in main_guards(snapshot):
        out.append(
            Discovery(
                kind=DiscoveryKind.ENTRY_POINT,
                name=ref.path.rsplit("/", 1)[-1],
                source=ref,
                classification=Classification.DIRECT,
                provenance=prov(ref, "if __name__ == '__main__' block"),
            )
        )
    for f in snapshot.files.values():
        ref = SourceRef(path=f.path)
        if f.kind is FileKind.CHECKPOINT:
            out.append(
                Discovery(
                    kind=DiscoveryKind.CHECKPOINT,
                    name=f.path.rsplit("/", 1)[-1],
                    source=ref,
                    classification=Classification.DIRECT,
                    provenance=prov(ref, "file extension"),
                    details={"size": f.size, "note": f.note},
                )
            )
        elif (
            f.kind is FileKind.CONFIG
            and f.path.lower().endswith((".yaml", ".yml"))
            and ("config" in f.path.lower())
        ):
            out.append(
                Discovery(
                    kind=DiscoveryKind.CONFIG_FILE,
                    name=f.path.rsplit("/", 1)[-1],
                    source=ref,
                    classification=Classification.HEURISTIC,
                    provenance=prov(ref, "YAML file under a config path"),
                )
            )
    return out


def _generic_frameworks(snapshot: ProjectSnapshot, claimed: set[str]) -> list[FrameworkDetection]:
    out = []
    for framework, names in KNOWN_FRAMEWORKS.items():
        if framework in claimed:
            continue
        evidence = [
            DetectionEvidence(reason=f"declares dependency {d.name}", source=d.source)
            for d in snapshot.dependencies
            if d.name in names
        ]
        evidence += [
            DetectionEvidence(
                reason=f"`import {use.module}` in {use.file_count} file(s)", source=use.first_seen
            )
            for name in names
            if (use := snapshot.imports.get(name)) is not None
        ]
        if evidence:
            out.append(FrameworkDetection(framework=framework, adapter=None, evidence=evidence))
    return out


def analyze_project(
    root: Path,
    adapters: Sequence[FrameworkAdapter],
    limits: ScanLimits | None = None,
    now: datetime | None = None,
) -> DiscoveryReport:
    """Scan ``root`` and run every adapter's static detection and discovery."""
    limits = limits or ScanLimits()
    now = now or datetime.now(UTC)
    scan = scan_project(root, limits)
    snapshot = ProjectSnapshot(Path(scan.root), scan.files, limits.read_budget_bytes)
    dependencies, notes = extract_dependencies(snapshot)
    snapshot.dependencies = dependencies
    snapshot.imports = import_census(snapshot)

    frameworks: list[FrameworkDetection] = []
    discoveries = _generic_discoveries(snapshot, now)
    for adapter in adapters:
        detection = adapter.detect(snapshot)
        if detection is None:
            continue
        frameworks.append(detection)
        discoveries += adapter.discover(snapshot)
    frameworks += _generic_frameworks(snapshot, {f.framework for f in frameworks})
    for fw in frameworks:
        if fw.adapter is None:
            notes.append(f"{fw.framework} detected but no adapter is available; not analyzed")
    if snapshot.remaining_budget <= 0:
        notes.append("read budget exhausted; some files were not analyzed")

    kinds: dict[str, int] = {}
    languages: dict[str, int] = {}
    for f in scan.files:
        kinds[f.kind.value] = kinds.get(f.kind.value, 0) + 1
        if f.language:
            languages[f.language] = languages.get(f.language, 0) + 1
    summary = ScanSummary(
        file_count=len(scan.files),
        readable_count=sum(f.readable for f in scan.files),
        total_size=scan.total_size,
        files_by_kind=dict(sorted(kinds.items())),
        languages=dict(sorted(languages.items())),
        excluded_count=len(scan.excluded),
        truncated=scan.truncated,
        truncation_reasons=scan.truncation_reasons,
    )
    discoveries.sort(key=lambda d: (d.kind.value, d.source.path, d.source.line_start or 0))
    return DiscoveryReport(
        root=scan.root,
        scanned_at=now,
        summary=summary,
        excluded=scan.excluded,
        dependencies=dependencies,
        imports=list(snapshot.imports.values()),
        frameworks=frameworks,
        adapters=[a.capabilities() for a in adapters],
        discoveries=discoveries,
        parse_errors=dict(sorted(snapshot.parse_errors.items())),
        notes=notes,
    )
