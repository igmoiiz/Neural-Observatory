# Phase 0 — Technical Design

- **Status:** Phase 0 deliverable (CLAUDE.md, "First assignment")
- **Date:** 2026-12-07
- **Scope:** this document covers design only. The NO-IR package is the
  only code implemented in Phase 0. The adapter, API, event and database
  contracts below are designs and have no code yet.

## 1. Working-directory inspection

At the start of Phase 0 the repository contained only the four
specification documents, plus ADRs 0001–0005, a proprietary license and a
README (merged in PR #1). There is no application code, no toolchain
configuration and no CI.

Local tooling observed:

- Python 3.12.14, 3.11.9 and 3.14.3 are installed.
- `uv` 0.12.6 is installed.

The project baseline is Python 3.12, pinned in `.python-version` and run
through `uv` ([ADR 0006](adr/0006-uv-workspace.md)).

AtlasLLM (`D:\WorkSpace\LLMs\AtlasLLM`) was inspected read-only, by
listing files and reading a few source headers. Nothing was imported or
executed. AtlasMoE has no source yet. See Architecture.md §19.

## 2. Monorepo layout

This follows Architecture.md §16. A directory is created only when the
phase that needs it starts.

| Path | Phase | Contents |
|---|---|---|
| `pyproject.toml` | 0 | uv workspace root, Ruff and pytest configuration |
| `packages/no-ir/` | 0 | NO-IR Pydantic models, validation, ID helpers, JSON Schema export |
| `packages/no-ir/schema/` | 0 | committed JSON Schema for each schema version |
| `packages/no-ir/tests/` | 0 | unit tests for the package |
| `packages/event-schema/` | 1 (done) | runtime/WebSocket event envelopes, sequencing, bounded parsing |
| `services/api/` | 1 (skeleton done) | FastAPI app, persistence; jobs come with the scanner |
| `services/analysis-worker/` | 3 | scanner and static discovery |
| `services/runtime-agent/` | 5 | approved execution, inspection and tracing |
| `integrations/pytorch/` | 4–6 | PyTorch adapter |
| `apps/web/` | 7 | Next.js UI |
| `tests/` | 3+ | cross-package integration, e2e, fixtures and benchmarks |

Unit tests live next to their package (`packages/*/tests`). Root `tests/`
is for cross-package tests (ADR 0006).

## 3. NO-IR schema (implemented, version 0.1.0)

The source of truth is `packages/no-ir/src/no_ir/`. The summary:

| Model | Purpose | Key fields |
|---|---|---|
| `ArchitectureGraph` | A graph at one hierarchy level for one model | `schema_version`, `id`, `project_id`, `model_id`, `framework`, `framework_version`, `level`, `nodes`, `edges`, `limitations`, `is_complete` (default `False`), `metadata` |
| `ArchitectureNode` | One operation, module or block | `id`, `id_stable`, `kind`, `name`, `qualified_path`, `parent_id`, `subgraph_ref`, `operation`, `category`, `inputs`, `outputs`, `parameters`, `attributes`, `provenance` (at least 1), `confidence` |
| `ArchitectureEdge` | A data, residual, control or parameter flow | `id`, `source`, `target`, `source_slot`, `target_slot`, `tensor`, `edge_type`, `attributes`, `provenance` (at least 1) |
| `TensorSpec` | A tensor's shape and type | `name`, `shape` (`None` = unknown rank), `dtype` |
| `Dim` | One dimension | a strict non-negative `int`, a symbol such as `batch`, or `None` (unknown) |
| `ParameterSpec` | A learnable or buffered tensor | `name`, `shape`, `dtype`, `count`, `trainable` |
| `Provenance` | One piece of evidence | `kind`, `method`, `adapter`, `adapter_version`, `source`, `captured_at` (timezone-aware), `detail` |
| `SourceRef` | A location in project source | a relative POSIX `path`, `line_start`, `line_end`, `column` |
| `Limitation` | A known capture gap | `code`, `message`, `target_kind`, `target_id` |

Rules enforced by validation:

- Node IDs are unique, and edge IDs are unique.
- Every edge endpoint, `parent_id` and limitation `target_id` resolves.
- There are no parent cycles.
- An edge slot is within range when the endpoint declares its tensors.
- `is_complete` must be `False` when any limitation exists.
- `static` provenance must carry a `SourceRef`.
- `SourceRef.path` rejects absolute paths, drive letters, UNC paths,
  backslashes and `..`.
- `attributes` and `metadata` accept only JSON values.

**Compatibility rule.** `schema_version` is semantic.

- A reader accepts any graph with the same major version and a minor
  version no greater than its own. A patch bump never changes the shape.
- Changes within a major version are additive and optional only.
- A major bump requires a migration function from the previous major
  version before readers drop support.
- Each published version's JSON Schema is committed under
  `packages/no-ir/schema/`.

**Deterministic IDs.**

- `node_id(model_id, kind, path)` hashes the model ID, the node kind
  (`module`, `op` or `synthetic`) and the qualified path. The root module
  uses the reserved path `<root>`.
- `edge_id(source, source_slot, target, target_slot)` hashes the edge's
  endpoints and slots.
- An ID collision inside one graph is a validation error. Nodes are never
  silently merged.

## 4. Node and edge types and provenance

- **Node kinds:** `module` (from the module hierarchy), `op` (from a
  traced or exported graph), `synthetic` (Input/Output or grouping nodes
  created by normalization), and `component` (pipeline-level, for example
  a RAG retriever).
- **Known node categories:** Input, Output, Linear, Convolution,
  Activation, Normalization, Attention, Embedding, Pooling, Dropout,
  Residual, FeedForward, Router, Expert, Loss, Optimizer, TransformerBlock,
  Container and CustomOperation. Custom categories are allowed and must
  start with `custom:`.
- **Edge types:** `data`, `residual`, `control` and `parameter`.
  Hierarchy is expressed with `parent_id`, not with edges.
- **Graph levels:** `application`, `pipeline`, `model`, `block`,
  `operation` and `tensor`.
- **Evidence kinds:** `static`, `structural`, `traced`, `runtime`,
  `inferred` and `user_defined`. A fact backed by several kinds keeps one
  record per kind.

## 5. Adapter contract (design)

```python
class AdapterCapabilities(BaseModel):
    framework: str
    adapter_version: str
    detect: bool
    discover: bool
    inspect: bool  # structural; runs in runtime agent
    trace: bool  # runs in runtime agent
    runtime_instrumentation: bool
    gradients: bool
    known_limitations: list[str]


class FrameworkAdapter(Protocol):
    def capabilities(self) -> AdapterCapabilities: ...
    # analysis worker: must not import or execute project code
    def detect(self, project: ProjectSnapshot) -> DetectionResult: ...
    def discover_models(self, project: ProjectSnapshot) -> list[DiscoveredModel]: ...
    # runtime agent only, after approval (ADR 0001)
    def inspect(self, target: ApprovedTarget) -> CaptureResult: ...
    def trace(self, target: ApprovedTarget, example_inputs: InputSpec) -> CaptureResult: ...
    def normalize(self, result: CaptureResult) -> ArchitectureGraph: ...
```

`CaptureResult` always carries its limitations. A partial capture
normalizes to a graph with `is_complete=False`.

## 6. API contract

**Implemented in Phase 1:** error format, request IDs, cursor pagination, `GET /health`,
the projects endpoints, `GET /projects/{id}/graphs`, `GET /graphs/{id}`, Host-header
allowlist, loopback-only binding, SQLite plus Alembic migration `0001`. Not yet implemented:
jobs, idempotency keys, approvals, models, runs and WebSockets.

These are the endpoints listed in Architecture.md §13, plus the following
contract decisions:

- **Errors:** `{"error": {"code": str, "message": str, "details": object | null, "request_id": str}}`.
- **Pagination:** cursor-based. Requests take `?limit=&cursor=`, and
  responses include `next_cursor`.
- **Jobs:** `POST .../scan`, `.../inspect` and `.../trace` return
  `202 {job_id}`. Clients poll `GET /jobs/{id}` or subscribe to events.
- **Idempotency:** `POST` endpoints that create jobs accept an
  `Idempotency-Key` header.
- **Approval:** `POST /approvals` records an approved execution
  configuration. `inspect` and `trace` require an `approval_id` that
  matches the configuration exactly.
- **Authorization:** single local user for the MVP. The API binds to
  `127.0.0.1` only, and every resource is still scoped by `project_id`.

## 7. Runtime event contract

**Implemented in Phase 1** as `packages/event-schema` 0.1.0: typed payloads per
event type, evidence fixed per type (`runtime` or `traced`), finite-only metrics,
tensor summaries only (no raw values), a 64 KiB parse limit, and a consumer-side
`SequenceTracker`. Server-side replay arrives with the WebSocket transport (phase 9).

Event envelope:

```json
{
  "schema_version": "0.1.0",
  "event_id": "uuid",
  "run_id": "uuid",
  "project_id": "uuid",
  "sequence": 0,
  "timestamp": "RFC 3339, UTC",
  "type": "run.started | run.stopped | training.metrics | node.activation | trace.completed | trace.failed",
  "evidence": "runtime",
  "payload": {}
}
```

- `sequence` increases monotonically per run. Consumers drop duplicates by
  `(run_id, sequence)` and detect gaps.
- On reconnect, the client sends the last sequence it saw, and the server
  replays the events after it.
- Payloads carry tensor summaries, never raw tensors by default.

## 8. Database schema (design; SQLite default, ADR 0002)

| Table | Key columns |
|---|---|
| `projects` | `id`, `name`, `root_path`, `created_at` |
| `analysis_jobs` | `id`, `project_id`, `kind`, `status`, `started_at`, `finished_at`, `error` |
| `project_files` | `id`, `project_id`, `rel_path`, `size`, `sha256`, `language`, `excluded_reason` |
| `detected_models` | `id`, `project_id`, `name`, `source_file`, `source_line`, `framework`, `provenance` (JSON) |
| `execution_approvals` | `id`, `project_id`, `config_hash`, `config` (JSON), `approved_at` |
| `architecture_graphs` | `id`, `project_id`, `model_id`, `schema_version`, `level`, `is_complete`, `payload` (compressed NO-IR JSON), `created_at` |
| `execution_runs` | `id`, `project_id`, `approval_id`, `status`, `env` (JSON), `started_at`, `stopped_at` |
| `execution_events` | `run_id`, `sequence`, `event_id`, `type`, `timestamp`, `payload` (JSON); primary key `(run_id, sequence)` |
| `metric_series` | `id`, `run_id`, `name`, `step`, `value`, `timestamp` |
| `artifacts` | `id`, `project_id`, `kind`, `storage_path`, `size`, `sha256` |

- Graph nodes and edges are stored inside the versioned `payload` rather
  than as separate rows. Node-level tables can be added later if querying
  needs them.
- High-volume events can spill to files.

## 9. Risks

| Risk | Mitigation |
|---|---|
| Structural inspection needs code execution | ADR 0001 baseline, with honest UI labelling |
| FX or `torch.export` fail on dynamic models | Keep partial graphs, record limitations, use the dynamic-control-flow fixture |
| Hierarchical paths are unstable across refactors | `id_stable` flag; revisit ADR 0003 |
| Large graphs overwhelm React Flow | Lazy subgraphs and aggregation; benchmark targets in Architecture.md §18 |
| Windows-first development vs Linux sandboxing | Isolation limits differ by OS; report the actual isolation level |
| Schema drift between Python and TypeScript | Committed JSON Schema plus a CI drift check (ADR 0004) |

## 10. Open decisions

- The TypeScript generator tool (ADR 0004; due when `apps/web` starts).
- Whether to build the desktop app, and with what technology.

## 11. Roadmap

See **Priority order** in [CLAUDE.md](../../CLAUDE.md). Phases 0–2 and the
Phase 1 contracts (event schema and API skeleton) are done. The next task
is the repository scanner (phase 3).

### Duration estimate (made 2026-12-07)

These figures assume one developer working with Claude at about 20–25
focused hours a week. They are estimates, not commitments. Revise them
after each phase.

| Phase | Estimate |
|---|---|
| 3. Repository scanner | 1–2 weeks |
| 4. PyTorch static discovery | 1–2 weeks |
| 5. Execution approval and isolation baseline | 2–3 weeks |
| 6. Structural inspection and extraction (AtlasLLM golden graph) | 3–4 weeks |
| 7. Architecture graph UI | 3–5 weeks |
| 8. Source-code mapping | 1–2 weeks |
| **MVP (scan → inspect → view graph with source)** | **~11–18 weeks** |
| 9. Runtime instrumentation and telemetry | 3–4 weeks |
| 10. Transformer explorer | 3–4 weeks |
| 11. MoE visualization | 1–2 weeks (needs AtlasMoE source or a fixture) |
| 12. RAG explorer | 3–4 weeks |
| 13. Additional framework adapters | 4–6 weeks |
| 14. Hardening, packaging and release | 3–5 weeks |
| **Full v1** | **~28–43 weeks** |

Biggest schedule risks:

- Isolation on Windows, where the resource and network limits differ from
  Linux.
- FX and `torch.export` failing on real models.
- React Flow performance on large graphs.
