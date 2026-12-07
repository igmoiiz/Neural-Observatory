# Neural Observatory --- Engineering Rules

These rules apply to contributors, automated agents and Claude sessions.

## 1. Product rules

1.  Build an engineering tool, not a generic AI chatbot.
2.  The primary workflow is repository connection → analysis →
    reconstruction → visualization.
3.  Architecture correctness is more important than visual polish.
4.  Support is capability-based; never claim universal compatibility
    prematurely.
5.  Local-first behavior is the default.
6.  No paid API or cloud service is mandatory for the MVP.
7.  The product must remain useful when optional LLM services are
    unavailable.

## 2. Truth and evidence rules

1.  Never fabricate layers, edges, parameters, tensor shapes,
    activations, gradients, metrics or execution events.
2.  Every finding identifies provenance: static, structural, traced,
    runtime, inferred or user-defined.
3.  Keep inferred explanations separate from verified graph facts.
4.  Never represent a partial trace as a complete architecture.
5.  Report unsupported operations, dynamic control flow and missing
    source mappings.
6.  A checkpoint does not necessarily contain enough information to
    reconstruct its architecture.
7.  Attention maps are measurements, not complete explanations of model
    reasoning.
8.  Mark unavailable hardware metrics as unavailable.
9.  Preserve framework versions and capture metadata.

## 3. Architecture rules

1.  NO-IR is the canonical cross-framework representation.
2.  All framework adapters normalize into NO-IR.
3.  Frontend code must not depend directly on PyTorch FX, ONNX or
    framework-specific objects.
4.  Keep framework-specific logic inside adapters.
5.  Version all public schemas and event contracts.
6.  Prefer explicit types and validation.
7.  Support custom operations and extensible categories.
8.  Preserve graph hierarchy.
9.  Keep source mappings and evidence references wherever possible.
10. Do not force all architectures into a GPT-shaped or sequential-layer
    abstraction.
11. Do not rely on a single tracing strategy as a universal solution.
12. Preserve partial results and explain capture failures.

## 4. Development workflow

Before implementation: - Inspect existing code. - Read relevant
documentation. - Identify dependencies and reusable components. - Define
behavior and acceptance criteria. - Add or update tests.

During implementation: - Make the smallest complete change. - Avoid
unnecessary abstractions and duplicated logic. - Keep functions and
modules focused. - Use clear names and explicit error handling. - Avoid
hidden global state. - Do not silently swallow exceptions. - Do not add
fake placeholder behavior. - Do not change unrelated files.

After implementation: - Run relevant tests. - Report exact test commands
and outcomes. - Update documentation. - Record known limitations. -
Commit coherent changes.

## 5. Code quality

### Python

-   Python 3.12 baseline unless a dependency requires a documented
    alternative.
-   Type hints for public functions and important internal interfaces.
-   Pydantic for API and schema validation.
-   pytest for tests.
-   Ruff for linting and formatting.
-   Clear exception types and actionable errors.
-   No dynamic imports of untrusted project code during static scanning.

### TypeScript

-   TypeScript strict mode.
-   Reuse shared/generated API types where possible.
-   Keep framework and graph types explicit.
-   Avoid `any` unless justified and isolated.
-   Separate graph rendering from data normalization.
-   Use accessible and keyboard-friendly controls.

### APIs

-   Version endpoints under `/api/v1`.
-   Validate all inputs.
-   Use consistent error structures.
-   Define pagination for collection endpoints.
-   Make long-running jobs observable.
-   Include event IDs and sequence numbers for live streams.
-   Avoid sending raw tensors by default.

## 6. Frontend rules

1.  Use React Flow as the initial graph renderer.
2.  Keep node types modular.
3.  Separate graph data from presentation state.
4.  Support pan, zoom, search, selection and inspection.
5.  Use hierarchical expansion for large graphs.
6.  Do not render every parameter or neuron of a large model at once.
7.  Provide loading, empty, partial and error states.
8.  Show evidence type and capture limitations.
9.  Link nodes to source code when mapping exists.
10. Never animate invented runtime values.
11. Use accessible color, shape and text cues; do not rely on color
    alone.
12. Focus on engineering workflows, not decorative dashboards.

## 7. Runtime and instrumentation rules

1.  Runtime analysis requires explicit approval.
2.  Make instrumentation level configurable.
3.  Capture summaries by default.
4.  Capture raw tensors only on explicit request and with size limits.
5.  Record timestamps, run IDs, event IDs and sequence numbers.
6.  Handle reconnects and duplicate events.
7.  Report instrumentation overhead.
8.  Do not assume GPU availability.
9.  Keep runtime agent dependencies isolated from the web application.
10. Stop and clean up approved execution jobs reliably.

## 8. Performance rules

1.  Benchmark before optimizing.
2.  Avoid loading large checkpoints when metadata or exported graphs are
    sufficient.
3.  Avoid duplicating large graph payloads in memory.
4.  Use lazy expansion and aggregation.
5.  Use sampling for high-volume telemetry when appropriate and disclose
    it.
6.  Do not introduce Redis, Kafka or Kubernetes without demonstrated
    need.
7.  Keep local operation practical on modest hardware.

## 9. Testing rules

Required categories: - Unit tests. - Adapter contract tests. - Golden
graph tests. - Integration tests. - Runtime tests. - Frontend component
tests. - End-to-end tests. - Performance benchmarks. - Security tests.

Initial fixtures: - MLP/XOR. - CNN. - Residual network. - Custom
transformer. - Small Hugging Face model. - MoE. - RAG. -
Dynamic-control-flow model.

Use deterministic small examples. Routine tests must not require paid
services, large downloads or internet access.

Code is not complete merely because it was written. It is complete when
behavior is tested and results are reported.

## 10. Documentation and decisions

Maintain: - `README.md` - `CLAUDE.md` - `Architecture.md` - `Rules.md` -
`Security.md` - `CHANGELOG.md` - API documentation. - Adapter
documentation. - Development instructions. - Architecture Decision
Records.

Significant ADRs must include context, options considered, decision,
consequences and revisit conditions. Do not silently change the stack or
core schema.

## 11. Git and continuity

-   Use small, meaningful commits.
-   Do not commit secrets, datasets or large model weights.
-   Keep `.gitignore` current.
-   Update changelog at meaningful milestones.
-   Record completed work and next tasks.
-   Keep reproducible checkpoints.
-   Never claim a commit or test occurred unless it did.

## 12. Scope control

Initial order: 1. NO-IR. 2. Repository scanner. 3. PyTorch model
discovery. 4. PyTorch structural inspection and tracing. 5. Architecture
UI. 6. Source mapping. 7. Runtime instrumentation. 8. Transformer and
MoE. 9. RAG. 10. Other frameworks. 11. Production hardening.

Defer desktop packaging, hosted collaboration, multi-user
administration, plugin marketplaces and distributed infrastructure until
the local-first core is validated.

## 13. Definition of done

A feature is done only when: - It works as specified. - Its output is
validated. - Relevant tests pass. - Error states are handled. - Security
implications are considered. - Limitations are documented. - User-facing
claims match actual behavior.
