# Neural Observatory — Engineering Rules

These rules apply to contributors, automated agents and Claude sessions.

## 1. Product rules

1. Build an engineering tool, not a generic AI chatbot.
2. The primary workflow is repository connection → analysis →
   reconstruction → visualization.
3. Architecture correctness matters more than visual polish.
4. Support is capability-based; never claim universal compatibility
   prematurely.
5. Local-first behavior is the default.
6. No paid API or cloud service is mandatory for the MVP.
7. The product must remain useful when optional LLM services are
   unavailable.

## 2. Truth and evidence rules

1. Never fabricate layers, edges, parameters, tensor shapes, activations,
   gradients, metrics or execution events.
2. Every finding identifies its provenance: static, structural, traced,
   runtime, inferred or user-defined.
3. Keep inferred explanations separate from verified graph facts.
4. Never represent a partial trace as a complete architecture.
5. Report unsupported operations, dynamic control flow and missing source
   mappings.
6. A checkpoint does not necessarily contain enough information to
   reconstruct its architecture.
7. Attention maps are measurements, not complete explanations of model
   reasoning.
8. Mark unavailable hardware metrics as unavailable.
9. Preserve framework versions and capture metadata.

## 3. Architecture rules

1. NO-IR is the canonical cross-framework representation.
2. All framework adapters normalize into NO-IR.
3. Frontend code must not depend directly on PyTorch FX, ONNX or other
   framework-specific objects.
4. Keep framework-specific logic inside adapters.
5. Version all public schemas and event contracts.
6. Prefer explicit types and validation.
7. Support custom operations and extensible categories.
8. Preserve graph hierarchy.
9. Keep source mappings and evidence references wherever possible.
10. Do not force all architectures into a GPT-shaped or sequential-layer
    abstraction.
11. Do not rely on a single tracing strategy as a universal solution.
12. Preserve partial results and explain capture failures.
13. Anything that imports or instantiates project code is runtime
    execution and goes through the approved runtime path (Security.md §5).

## 4. Development workflow

The step-by-step task workflow is in [CLAUDE.md](CLAUDE.md) ("Development
workflow"). In addition, during implementation:

- Make the smallest complete change.
- Avoid unnecessary abstractions and duplicated logic.
- Keep functions and modules focused.
- Use clear names and explicit error handling.
- Avoid hidden global state.
- Do not silently swallow exceptions.
- Do not add fake placeholder behavior.
- Do not change unrelated files.

After implementation:

- Run the relevant tests.
- Report the exact test commands and outcomes.
- Update documentation.
- Record known limitations.
- Commit coherent changes.

## 5. Code quality

### Python

- Python 3.12 baseline, unless a dependency requires a documented
  alternative.
- Type hints for public functions and important internal interfaces.
- Pydantic for API and schema validation.
- pytest for tests.
- Ruff for linting and formatting.
- Clear exception types and actionable errors.
- No dynamic imports of untrusted project code during static scanning.

### TypeScript

- TypeScript strict mode.
- Use the generated shared types from `packages/frontend-types`
  ([ADR 0004](docs/architecture/adr/0004-shared-types-from-pydantic.md));
  do not hand-write copies of schema types.
- Keep framework and graph types explicit.
- Avoid `any` unless it is justified and isolated.
- Separate graph rendering from data normalization.
- Use accessible, keyboard-friendly controls.

### APIs

- Version endpoints under `/api/v1`.
- Validate all inputs.
- Use consistent error structures.
- Define pagination for collection endpoints.
- Make long-running jobs observable.
- Include event IDs and sequence numbers for live streams.
- Avoid sending raw tensors by default.

## 6. Frontend rules

1. Use React Flow as the initial graph renderer.
2. Keep node types modular.
3. Separate graph data from presentation state.
4. Support pan, zoom, search, selection and inspection.
5. Use hierarchical expansion for large graphs.
6. Do not render every parameter or neuron of a large model at once.
7. Provide loading, empty, partial and error states.
8. Show the evidence type and capture limitations.
9. Link nodes to source code when a mapping exists.
10. Never animate invented runtime values.
11. Use accessible color, shape and text cues; do not rely on color alone.
12. Focus on engineering workflows, not decorative dashboards.

## 7. Runtime and instrumentation rules

1. Runtime analysis requires explicit approval.
2. Make the instrumentation level configurable.
3. Capture summaries by default.
4. Capture raw tensors only on explicit request and with size limits.
5. Record timestamps, run IDs, event IDs and sequence numbers.
6. Handle reconnects and duplicate events.
7. Report instrumentation overhead.
8. Do not assume a GPU is available.
9. Keep runtime agent dependencies isolated from the web application.
   The agent runs in the target project's environment
   ([ADR 0005](docs/architecture/adr/0005-runtime-agent-in-target-environment.md)).
10. Stop and clean up approved execution jobs reliably.

## 8. Performance rules

1. Benchmark before optimizing.
2. Avoid loading large checkpoints when metadata or exported graphs are
   enough.
3. Avoid duplicating large graph payloads in memory.
4. Use lazy expansion and aggregation.
5. Use sampling for high-volume telemetry when appropriate, and disclose
   it.
6. Do not introduce Redis, Kafka or Kubernetes without a demonstrated
   need.
7. Keep local operation practical on modest hardware.

## 9. Testing rules

This section is the canonical list of test categories and fixtures.

Required test categories:

- Unit tests.
- Adapter contract tests.
- Golden-graph tests.
- Integration tests.
- Runtime tests.
- Frontend component tests.
- End-to-end tests.
- Performance benchmarks.
- Security tests (the required cases are listed in Security.md §17).

Golden model sources live in `tests/fixtures/`. Initial golden fixtures:

- MLP / XOR classifier.
- CNN.
- Residual network with skip connections.
- Custom transformer.
- Small Hugging Face transformer, where practical.
- Small MoE model.
- RAG pipeline.
- Dynamic-control-flow model demonstrating partial tracing.

Use deterministic, small examples. Routine tests must not require paid
services, large downloads or internet access.

Code is not complete merely because it was written. It is complete when
its behavior is tested and the results are reported.

## 10. Documentation and decisions

Maintain:

- `README.md`
- `CLAUDE.md`
- `Architecture.md`
- `Rules.md`
- `Security.md`
- `CHANGELOG.md`
- API documentation.
- Adapter documentation.
- Development instructions.
- Architecture Decision Records, in `docs/architecture/adr/`.

Each list or workflow lives in one document; the others link to it.

Significant ADRs must include context, the options considered, the
decision, its consequences and the conditions for revisiting it. Do not
silently change the stack or the core schema.

## 11. Git and continuity

- Use small, meaningful commits.
- Do not commit secrets, datasets or large model weights.
- Keep `.gitignore` current.
- Update the changelog at meaningful milestones.
- Record completed work and next tasks.
- Keep reproducible checkpoints.
- Never claim a commit or test happened unless it did.

## 12. Scope control

Follow the **Priority order** in [CLAUDE.md](CLAUDE.md).

Defer desktop packaging, hosted collaboration, multi-user administration,
plugin marketplaces and distributed infrastructure until the local-first
core is validated.

## 13. Definition of done

A feature is done only when:

- It works as specified.
- Its output is validated.
- The relevant tests pass.
- Error states are handled.
- Security implications are considered.
- Limitations are documented.
- User-facing claims match actual behavior.
