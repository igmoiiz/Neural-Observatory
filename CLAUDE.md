# Neural Observatory --- Claude Engineering Instructions

## Mission

Build Neural Observatory: a local-first platform that connects to AI/ML
repositories, discovers models and pipelines, reconstructs
evidence-backed architectures, and visualizes model structure and
observed execution.

Core philosophy: **Reconstruct first, visualize second, explain third.**
Never create a decorative or fabricated graph and present it as the
actual model.

## Product principles

1.  Evidence before appearance. Never invent layers, edges, shapes,
    parameters, activations, gradients, metrics or runtime events.
2.  Distinguish static findings, structural inspection, graph tracing,
    runtime observations, user-provided facts and AI-generated
    inferences.
3.  NO-IR is the canonical framework-independent representation.
4.  Framework-specific logic belongs in adapters, not the frontend or
    core schema.
5.  Local-first operation is the default. The MVP must not require paid
    APIs.
6.  Repository scanning must not execute connected code.
7.  Runtime execution requires explicit user approval.
8.  Build small, complete and tested increments.
9.  Avoid unnecessary abstractions and infrastructure.
10. Report unsupported and partially captured behavior honestly.

## Initial technology choices

### Frontend

-   Next.js, TypeScript, Tailwind CSS.
-   React Flow (`@xyflow/react`) for the initial graph canvas.
-   Zustand, TanStack Query, Recharts and Monaco Editor.

### Backend

-   Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic.
-   PostgreSQL; SQLite may support lightweight single-user deployments.
-   WebSockets for live telemetry.

### Analysis

-   Python AST and LibCST.
-   PyTorch module inspection, FX, `torch.export` and hooks.
-   ONNX / ONNX IR.
-   Hugging Face Transformers.
-   NetworkX where graph algorithms are useful.

### Runtime and delivery

-   PyTorch Profiler, OpenTelemetry, NVIDIA NVML, psutil.
-   Docker / Docker Compose, pytest, Ruff and GitHub Actions.

Do not introduce Kafka, Kubernetes, Redis or distributed microservices
without a demonstrated requirement.

## System boundaries

-   Web application: UI, graph canvas, inspectors, dashboards and source
    navigation.
-   Backend API: projects, jobs, graph access, persistence and WebSocket
    coordination.
-   Analysis worker: safe scanning, static analysis, model discovery,
    graph extraction and normalization.
-   Runtime agent: explicitly approved execution and telemetry in the
    selected environment.
-   NO-IR package: shared versioned graph and event schemas.
-   Framework adapters: framework-specific detection, inspection,
    tracing and normalization.

A modular monolith is acceptable initially. Logical boundaries matter
more than deploying each component separately.

## NO-IR requirements

NO-IR means Neural Observatory Intermediate Representation. It must
support graph identity and schema version, project/model identity,
framework/version, graph type and hierarchy, nodes, edges, operations,
tensor shapes and dtypes, parameters, attributes, source locations,
runtime metadata, provenance, uncertainty and capture limitations.

Evidence classifications: - `static` - `structural` - `traced` -
`runtime` - `inferred` - `user_defined`

Never label inferred findings as runtime observations. Version the
schema and keep the frontend independent of framework-specific graph
objects.

## Adapter contract

Each adapter should declare capabilities and support: - Framework
detection. - Model discovery. - Structural inspection. - Optional graph
tracing. - Optional runtime instrumentation. - NO-IR normalization. -
Capability and limitation reporting.

An adapter may support inspection but not tracing or gradients. Never
imply unsupported capabilities exist.

## Repository workflow

1.  Connect local directory, repository, archive or later an authorized
    private Git repository.
2.  Validate project root and source.
3.  Scan files respecting ignore rules.
4.  Detect languages, frameworks and dependencies.
5.  Discover model classes, configs, entry points, training and
    inference scripts.
6.  Produce a discovery report.
7.  Let the user select a model or pipeline.
8.  Explain runtime requirements and request approval if execution is
    needed.
9.  Inspect or trace using the selected adapter.
10. Normalize to NO-IR.
11. Validate graph and provenance.
12. Render the graph and report partial/unsupported capture.

Never automatically install dependencies, import arbitrary project
modules, execute notebooks, run setup scripts or launch training during
scanning.

## Development workflow for Claude

Before each task: 1. Inspect the current repository and working state.
2. Read relevant documentation and decisions. 3. Identify reusable
components. 4. Define task inputs, outputs and boundaries. 5. Define
acceptance criteria and tests. 6. Implement the smallest complete
increment. 7. Run relevant tests and report actual results. 8. Update
documentation and known limitations.

Do not rewrite working code without a concrete reason. Do not create
fake placeholder behavior. Do not silently change architecture
decisions. Record significant decisions as ADRs with context, options,
decision and consequences.

## Testing

Maintain unit, adapter-contract, golden-graph, integration, runtime,
frontend, end-to-end, security and benchmark tests.

Initial fixtures: - MLP / XOR classifier. - CNN. - Residual network with
skip connections. - Custom transformer. - Small Hugging Face transformer
where practical. - Small MoE model. - RAG pipeline. -
Dynamic-control-flow model demonstrating partial tracing.

Use deterministic, small fixtures. Routine tests must not require paid
services, huge downloads or internet access.

## Priority order

1.  Foundation and technical decisions.
2.  NO-IR schema and validation.
3.  Repository scanner.
4.  PyTorch model discovery.
5.  PyTorch structural inspection and graph extraction.
6.  Architecture graph UI.
7.  Source-code mapping.
8.  Runtime instrumentation and training telemetry.
9.  Transformer explorer.
10. MoE visualization.
11. RAG explorer.
12. Additional framework adapters.
13. Security hardening, packaging and release.

Do not start later phases before the preceding foundation is validated.

## Definition of done

A feature is complete only when implemented, tested, error-handled,
documented, and honest about limitations. At each milestone report files
changed, decisions, test commands/results, known limitations and next
task.

## First assignment: Phase 0 only

Inspect the working directory; propose the monorepo; design Pydantic
NO-IR schemas; define node/edge types and evidence provenance; define
adapter, API and runtime event contracts; propose the database schema;
identify risks and unresolved decisions; and create a dependency-aware
roadmap.

Do not implement the entire application. First produce technical design
and ADRs. Then implement the repository foundation and NO-IR with tests.
Do not begin repository scanning until NO-IR validation tests pass.
