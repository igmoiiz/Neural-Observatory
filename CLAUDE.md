# Neural Observatory — Claude Engineering Instructions

## Required reading

Before any task, read the parts of these documents that apply to it:

- [Architecture.md](Architecture.md) — system design, NO-IR, adapters, API
  and storage.
- [Rules.md](Rules.md) — engineering rules, code quality, and the
  canonical test categories and fixtures (§9).
- [Security.md](Security.md) — threat model, execution approval and
  sandboxing.
- [docs/architecture/adr/](docs/architecture/adr/README.md) — accepted and
  proposed decisions, and open decisions that need owner input.

Each list lives in one document. Change it there, not in a copy.

## Mission

Build Neural Observatory: a local-first platform that connects to AI/ML
repositories, discovers models and pipelines, reconstructs evidence-backed
architectures, and visualizes model structure and observed execution.

Core philosophy: **Reconstruct first, visualize second, explain third.**
Never create a decorative or fabricated graph and present it as the actual
model.

## Product principles

1. Evidence before appearance. Never invent layers, edges, shapes,
   parameters, activations, gradients, metrics or runtime events.
2. Distinguish static findings, structural inspection, graph tracing,
   runtime observations, user-provided facts and AI-generated inferences.
3. NO-IR is the canonical framework-independent representation.
4. Framework-specific logic belongs in adapters, not in the frontend or
   the core schema.
5. Local-first operation is the default. The MVP must not require paid
   APIs.
6. Repository scanning must not execute connected code.
7. Runtime execution requires explicit user approval. Instantiating a
   model for structural inspection or tracing counts as runtime execution.
8. Build small, complete and tested increments.
9. Avoid unnecessary abstractions and infrastructure.
10. Report unsupported and partially captured behavior honestly.

## Technology choices

### Frontend

- Next.js, TypeScript and Tailwind CSS.
- React Flow (`@xyflow/react`) for the initial graph canvas.
- Zustand, TanStack Query, Recharts and Monaco Editor.
- Shared types generated from the Pydantic schemas (ADR 0004).

### Backend

- Python 3.12, FastAPI, Pydantic, SQLAlchemy and Alembic.
- SQLite by default; PostgreSQL supported for shared or hosted
  deployments (ADR 0002).
- WebSockets for live telemetry.

### Analysis

- Python AST and LibCST.
- PyTorch module inspection, FX, `torch.export` and hooks (in the runtime
  agent only).
- ONNX / ONNX IR.
- Hugging Face Transformers.
- NetworkX where graph algorithms are useful.

### Runtime and delivery

- PyTorch Profiler, OpenTelemetry, NVIDIA NVML and psutil.
- Docker / Docker Compose, pytest, Ruff and GitHub Actions.

Do not introduce Kafka, Kubernetes, Redis or distributed microservices
without a demonstrated requirement.

## System boundaries

- **Web application:** UI, graph canvas, inspectors, dashboards and
  source navigation.
- **Backend API:** projects, jobs, graph access, persistence and
  WebSocket coordination.
- **Analysis worker:** safe scanning, static analysis, model discovery and
  normalization. It never executes project code.
- **Runtime agent:** explicitly approved execution in the target
  project's environment (ADR 0005): structural inspection, tracing,
  instrumentation and telemetry.
- **NO-IR package:** shared, versioned graph and event schemas.
- **Framework adapters:** framework-specific detection, inspection,
  tracing and normalization.

A modular monolith is acceptable initially. Logical boundaries matter more
than deploying each component separately.

## NO-IR requirements

NO-IR (Neural Observatory Intermediate Representation) must support:

- Graph identity and schema version.
- Project and model identity.
- Framework and framework version.
- Graph type and hierarchy (`parent_id`, subgraph references).
- Nodes, edges and operations.
- Tensor shapes (including symbolic dimensions) and dtypes.
- Parameters, attributes and source locations.
- Runtime metadata.
- Provenance on every node and edge, as a list of records.
- Uncertainty and capture limitations.
- Deterministic, stable IDs.

See Architecture.md §5 and ADR 0003.

Evidence classifications:

- `static`
- `structural`
- `traced`
- `runtime`
- `inferred`
- `user_defined`

Never label inferred findings as runtime observations. Version the schema
and keep the frontend independent of framework-specific graph objects.

## Adapter contract

Each adapter declares its capabilities and supports:

- Framework detection.
- Model discovery.
- Structural inspection.
- Optional graph tracing.
- Optional runtime instrumentation.
- NO-IR normalization.
- Capability and limitation reporting.

An adapter may support inspection but not tracing or gradients. Never
imply that unsupported capabilities exist.

## Repository workflow

1. Connect a local directory, repository, archive, or later an authorized
   private Git repository.
2. Validate the project root and source.
3. Scan files, respecting ignore rules.
4. Detect languages, frameworks and dependencies.
5. Discover model classes, configs, entry points, and training and
   inference scripts.
6. Produce a discovery report.
7. Let the user select a model or pipeline.
8. Explain the runtime requirements and request approval if execution is
   needed. Structural inspection and tracing always need it.
9. Inspect or trace using the selected adapter, in the runtime agent.
10. Normalize to NO-IR.
11. Validate the graph and its provenance.
12. Render the graph and report partial or unsupported capture.

Never automatically install dependencies, import arbitrary project
modules, execute notebooks, run setup scripts or launch training during
scanning.

## Development workflow for Claude

Before each task:

1. Inspect the current repository and working state.
2. Read the relevant documentation and decisions.
3. Identify reusable components.
4. Define the task's inputs, outputs and boundaries.
5. Define acceptance criteria and tests.
6. Implement the smallest complete increment.
7. Run the relevant tests and report the actual results.
8. Update documentation and known limitations.

Do not rewrite working code without a concrete reason. Do not create fake
placeholder behavior. Do not silently change architecture decisions.
Record significant decisions as ADRs in `docs/architecture/adr/`, using
the format in Rules.md §10.

## Testing

Test categories and golden fixtures are defined in Rules.md §9. Use
deterministic, small fixtures. Routine tests must not require paid
services, huge downloads or internet access.

## Priority order

This is the canonical, dependency-ordered roadmap. Do not start a phase
before the preceding phases are validated.

Dates, sprint tracks and the v1 scope cuts are in
[docs/architecture/delivery-plan.md](docs/architecture/delivery-plan.md)
(ADR 0007). The deadline is v1 by 2027-01-31. Check that plan before starting a
phase, and do not build items it defers until after v1.

1. **Foundation and technical decisions** — repository structure, ADRs,
   and API and event contracts.
2. **NO-IR schema and validation** — Pydantic models, graph validation,
   JSON Schema export.
3. **Repository scanner** — local connector, ignore rules, framework and
   dependency detection.
4. **PyTorch static model discovery** — AST-based discovery of model
   classes, configs and entry points (static evidence only).
5. **Execution approval and isolation baseline** — approval flow,
   separate-process runtime agent, timeouts, cleanup and resource limits
   (ADR 0001). Not a hostile-code sandbox.
6. **PyTorch structural inspection and graph extraction** — module
   traversal, FX, `torch.export`, shapes and graph validation, run through
   the phase-5 path.
7. **Architecture graph UI** — canvas, node types and inspectors.
8. **Source-code mapping** — node-to-source navigation.
9. **Runtime instrumentation and training telemetry** — hooks,
   activations, gradients, metrics and profiling.
10. **Transformer explorer** — Hugging Face, attention, Q/K/V, KV cache
    and generation.
11. **MoE visualization** — router, experts, routing and utilization.
12. **RAG explorer** — pipeline detection and request tracing.
13. **Additional framework adapters** — ONNX, TensorFlow/Keras, JAX/Flax,
    scikit-learn and RAG integrations.
14. **Security hardening, packaging and release** — tested VM or strong
    sandbox isolation, the Security.md §18 checklist, performance,
    packaging and documentation.

## Definition of done

A feature is complete only when it meets Rules.md §13: implemented,
tested, error-handled, documented, and honest about its limitations. At
each milestone, report the files changed, decisions, test commands and
results, known limitations and the next task.

## First assignment: Phase 0 only

1. Inspect the working directory.
2. Propose the monorepo layout.
3. Design the Pydantic NO-IR schemas.
4. Define the node and edge types and evidence provenance.
5. Define the adapter, API and runtime event contracts.
6. Propose the database schema.
7. Identify risks and unresolved decisions.
8. Create a dependency-aware roadmap.

Do not implement the entire application. First produce the technical
design and ADRs. Then implement the repository foundation and NO-IR, with
tests. Do not begin repository scanning until the NO-IR validation tests
pass.
