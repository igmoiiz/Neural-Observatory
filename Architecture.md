# Neural Observatory — Architecture Specification

## 1. Product definition

Neural Observatory is a local-first platform for reconstructing,
inspecting, visualizing and profiling AI/ML systems. A developer connects
a repository, model artifact or pipeline. The platform discovers the
relevant components, builds an evidence-backed representation, and
presents interactive architecture and execution views.

It should answer:

- What the project contains.
- Which frameworks it uses.
- Where models are defined.
- How layers connect.
- What tensors flow through operations.
- What executes during training and inference.
- How transformer attention, KV cache and token generation work.
- How RAG requests move through retrieval and generation.
- Where performance bottlenecks occur.

Static source analysis, instantiated-model inspection and runtime tracing
are different forms of evidence and must never be conflated.

## 2. Users and product subsystems

Target users: ML engineers, researchers, LLM engineers, RAG developers,
students, AI teams and open-source maintainers.

Subsystems:

1. **Repository Intelligence** — scans files, dependencies, entry points,
   models and pipeline components.
2. **Architecture Engine** — reconstructs model structures and
   computational graphs.
3. **Neural Network Visualizer** — layers, neurons, connections, weights,
   activations and gradients.
4. **Transformer/LLM Explorer** — embeddings, attention, Q/K/V,
   transformer blocks, KV cache and generation.
5. **RAG Explorer** — ingestion, chunking, embedding, retrieval,
   reranking, context and generation.
6. **Execution Observatory** — training and inference events.
7. **Performance Observatory** — timing, throughput, memory and hardware
   telemetry.

## 3. Framework scope

Initial priority: PyTorch, custom MLP/CNN, custom transformers, Hugging
Face, MoE and RAG.

Planned adapters: ONNX, TensorFlow/Keras, JAX/Flax, scikit-learn,
LangChain, LlamaIndex, Haystack and custom pipelines.

Support is capability-based. An adapter may provide static discovery and
structural inspection without runtime tracing or gradient capture.

## 4. System architecture

Logical components:

- **Web frontend:** Next.js UI, graph canvas, inspectors, dashboards and
  source navigation.
- **Backend API:** FastAPI; projects, job orchestration, graph access and
  persistence.
- **Analysis worker:** scanner, static analyzer, model discovery, adapters
  and graph normalization. It never executes project code.
- **Runtime agent:** explicitly approved execution and instrumentation.
  It runs inside the target project's environment
  ([ADR 0005](docs/architecture/adr/0005-runtime-agent-in-target-environment.md)).
  Structural inspection and tracing go through this agent, because they
  instantiate project code
  ([ADR 0001](docs/architecture/adr/0001-isolated-execution-before-structural-inspection.md)).
- **NO-IR package:** shared, versioned graph and event schemas.
- **Storage:** relational metadata, plus filesystem or object storage for
  large artifacts.

A modular monolith is acceptable for the MVP. Preserve the boundaries
without premature microservices.

```text
Local Project / Git Repository / Model Artifact
                    |
             Project Connector
                    |
             Repository Scanner
                    |
       Language / Framework / Dependency Detection
                    |
       Static Analysis and Model Discovery
                    |
              Discovery Report
                    |
               User Selection
                    |
          Execution Approval (if needed)
                    |
        +-----------+-----------+
        |                       |
 Structural Inspection     Runtime Instrumentation
 / Tracing (runtime agent) (runtime agent)
        |                       |
        +-----------+-----------+
                    |
             NO-IR Normalization
                    |
              Graph Validation
                    |
       Persistence / Event Transport
                    |
       Interactive Visualization UI
```

## 5. NO-IR: Neural Observatory Intermediate Representation

NO-IR is the central cross-framework contract. The frontend must not
consume framework-specific graph objects.

The implemented schema (version 0.1.0) lives in
[`packages/no-ir`](packages/no-ir/src/no_ir/models.py), with its JSON Schema
committed under `packages/no-ir/schema/`. Design rationale is in
[ADR 0003](docs/architecture/adr/0003-no-ir-provenance-hierarchy-shapes-ids.md)
and [phase-0-design.md §3](docs/architecture/phase-0-design.md). Summary:

```python
Dim = int | str | None  # strict int >= 0, symbol ("batch"), or unknown
Shape = list[Dim]


class SourceRef:  # relative POSIX path inside the project root
    path: str
    line_start: int | None
    line_end: int | None
    column: int | None


class Provenance:
    kind: EvidenceKind  # static | structural | traced | runtime | inferred | user_defined
    method: str  # e.g. "ast", "module_traversal", "fx", "torch.export", "hook"
    adapter: str
    adapter_version: str
    source: SourceRef | None  # required when kind == static
    captured_at: datetime  # timezone-aware
    detail: str | None


class Limitation:
    code: LimitationCode  # dynamic_control_flow | unsupported_operation | ...
    message: str
    target_kind: str  # graph | node | edge
    target_id: str | None


class TensorSpec:
    name: str | None
    shape: Shape | None  # None = unknown rank
    dtype: str | None


class ArchitectureGraph:
    schema_version: str  # semver; see compatibility rule
    id: str
    project_id: str
    model_id: str
    framework: str
    framework_version: str | None
    level: GraphLevel  # application | pipeline | model | block | operation | tensor
    nodes: list[ArchitectureNode]
    edges: list[ArchitectureEdge]
    limitations: list[Limitation]
    is_complete: bool = False  # never assumed; False if any limitation exists
    metadata: dict[str, JsonValue]


class ArchitectureNode:
    id: str  # deterministic; see ADR 0003
    id_stable: bool
    kind: NodeKind  # module | op | synthetic | component
    name: str
    qualified_path: str | None  # e.g. "encoder.layers.3.attn"
    parent_id: str | None  # hierarchy
    subgraph_ref: str | None  # lazily loaded child graph
    operation: str
    category: str  # known category or "custom:<name>"
    inputs: list[TensorSpec]
    outputs: list[TensorSpec]
    parameters: list[ParameterSpec]  # name, shape, dtype, count, trainable
    attributes: dict[str, JsonValue]
    provenance: list[Provenance]  # at least one
    confidence: float | None  # 0..1; never a substitute for provenance


class ArchitectureEdge:
    id: str  # derived from endpoints and slots
    source: str
    target: str
    source_slot: int | None
    target_slot: int | None
    tensor: TensorSpec | None
    edge_type: EdgeType  # data | residual | control | parameter
    attributes: dict[str, JsonValue]
    provenance: list[Provenance]  # at least one
```

Initial node categories: Input, Output, Linear, Convolution, Activation,
Normalization, Attention, Embedding, Pooling, Dropout, Residual,
FeedForward, Router, Expert, Loss, Optimizer, TransformerBlock, Container
and CustomOperation. Custom categories are allowed with a `custom:` prefix.

Evidence provenance kinds:

- `static` — found in source.
- `structural` — inspected from an instantiated model.
- `traced` — extracted by a graph tracing or export process.
- `runtime` — observed during execution.
- `inferred` — heuristic or AI-derived.
- `user_defined` — supplied by the user.

Preserve source references, capture method and limitations. Do not use a
confidence score as a substitute for provenance.

Support nested graphs: application, pipeline, model, block, operation and
selected neuron or tensor detail.

Graph validation must check, at minimum:

- Unique IDs.
- Every edge endpoint resolves.
- Every `parent_id` resolves, and the parent links contain no cycles.
- Every node and edge has at least one provenance record.
- `is_complete` is false whenever any limitation is recorded.

Shared frontend types are generated from these Pydantic models
([ADR 0004](docs/architecture/adr/0004-shared-types-from-pydantic.md)).

## 6. Framework adapters

Adapters isolate framework-specific logic. Conceptual interface:

```python
class FrameworkAdapter:
    def detect(self, project): ...
    def discover_models(self, project): ...
    def inspect(self, model): ...
    def trace(self, model, example_inputs): ...
    def normalize(self, result): ...
    def capabilities(self): ...
```

The final interface uses typed inputs and outputs and explicit capability
and limitation reports. `detect` and `discover_models` run in the analysis
worker and must not execute code. `inspect` and `trace` run in the runtime
agent after approval.

### PyTorch

Use complementary approaches:

- Python static analysis for discovery.
- `nn.Module` traversal for the instantiated hierarchy.
- PyTorch FX for supported symbolic graph tracing.
- `torch.export` for supported exported graphs.
- Hooks for selected activations and gradients.
- PyTorch Profiler for operator and performance traces.

Dynamic control flow, custom operators and data-dependent behavior may
prevent complete capture. Preserve partial results and report limitations.

### Other adapters

- **Hugging Face:** config, module hierarchy, outputs and supported hooks.
- **ONNX:** imported graph and tensor metadata.
- **TensorFlow/Keras:** layer inspection and supported graph tracing.
- **JAX/Flax:** adapter-specific tracing and graph capture.
- **scikit-learn:** estimator and pipeline structure.
- **RAG:** framework instrumentation plus source analysis and explicit
  integrations.

## 7. Repository analysis workflow

The canonical workflow steps are in [CLAUDE.md](CLAUDE.md) ("Repository
workflow").

Scanner requirements:

- Respect `.gitignore`.
- Exclude virtual environments, `node_modules`, build outputs and caches
  by default.
- Detect notebooks without executing them.
- Detect common checkpoint formats.
- Identify config, training and inference files.
- Handle monorepos and nested packages.
- Support multiple models per project.
- Avoid secrets and large datasets by default.

Never execute project code or install dependencies during scanning.

## 8. Visualization design

Main workspace:

- **Left:** project, file and model explorer.
- **Center:** interactive architecture canvas.
- **Right:** node and edge inspector.
- **Bottom:** logs, metrics, execution events and diagnostics.

Navigation: Overview, Architecture, Neural Network, Transformer, RAG
Pipeline, Training, Inference, Profiling, Source Explorer and Settings.
Hide views that do not apply to the project's system type.

Initial node components: InputNode, OutputNode, LinearNode, ConvNode,
AttentionNode, TransformerBlockNode, NormalizationNode, EmbeddingNode,
ActivationNode, ResidualNode, MoENode, ExpertNode, RAGNode and
CustomOperationNode.

Interactions: pan/zoom, selection, multi-selection, expand/collapse,
search, filtering, minimap, auto-layout, grouping, highlighting, source
navigation and SVG/PNG export.

Large-graph strategy:

- Hierarchical graphs with lazy expansion.
- Layer aggregation and neuron drill-down.
- Connection filtering and weight thresholds.
- Virtualized inspectors.
- Level-of-detail rendering.
- Canvas or WebGL for dense views.
- Sampling where appropriate.

Do not render every neuron or parameter of a large model at once.

## 9. Neural network explorer

Provide architecture-level and neuron-level modes. Architecture mode shows
operations and meaningful blocks. Neuron mode expands manageable layers
into individual neurons and weighted connections.

Allow positive/negative weight encoding, magnitude-based thickness and
opacity, threshold filtering and value inspection. When real execution
data exists, show activations and gradients. Never animate invented
values.

## 10. Transformer and LLM explorer

A GPT-style decoder may contain:

- Token embeddings.
- Positional mechanisms or RoPE.
- Transformer blocks with normalization, self-attention and Q/K/V
  projections.
- Attention scores and masks, softmax and output projection.
- Residual connections and feed-forward layers.
- Final normalization, LM head and logits.

This is not a hardcoded template. Derive the actual components from the
model config, module structure and implementation.

Support MHA, MQA, GQA, differing normalization placements, positional
methods, MLP variants, shared embeddings and sparse routing where they are
implemented.

**Attention inspector:** layer and head selection, token selection,
heatmaps, Q/K/V inspection, score matrices, softmax, head outputs, and
cross-attention where applicable. Label attention values as measurements,
not complete explanations of reasoning.

**KV cache inspector:** key/value tensors, per-layer cache structure,
sequence length, shapes, dtype, memory, and growth during generation,
where supported.

**Token generation:** prompt, tokenizer, token IDs, embeddings,
transformer execution, logits, decoding/sampling and next-token iteration.
Expose temperature, top-k and top-p only when the actual implementation
supports them.

**MoE inspector:** router logits and probabilities, top-k selection,
selected experts, execution, output combination, utilization and load
balancing. Distinguish configured experts from those activated for a
specific input.

## 11. RAG explorer

Represent the actual stages when present:

```text
Document Sources -> Loader -> Text Extraction -> Chunking
 -> Embedding Model -> Vector Database

User Query -> Query Embedding -> Retriever -> Reranker
 -> Context Construction -> LLM -> Response
```

Do not assume all stages exist or that LangChain is used.

For individual requests, show the query, retrieved document IDs and
chunks, similarity and reranking scores, final context, prompt
construction, model invocation and output, subject to privacy controls.

Start with framework-neutral tracing, then add LangChain, LlamaIndex,
Haystack, custom FastAPI and direct vector-database integrations.

## 12. Execution and profiling

**Training metrics:** epoch, batch, training and validation loss, accuracy
or task metrics, learning rate, gradient norm, weight norm, throughput and
duration.

**Tensor inspection:** inputs, outputs, selected activations, selected
gradients, parameters and attention matrices. Capture summaries by
default. Raw tensor capture is explicit and bounded.

Use PyTorch Profiler where appropriate for operator timing, shapes,
CPU/CUDA activity, memory and traces. Detailed profiling can add overhead
and must disclose it.

**Hardware telemetry**, where available: CPU, RAM, GPU utilization and
memory, temperature and power, disk and throughput. Label the source and
sampling interval.

## 13. API architecture

Base path: `/api/v1`.

Projects:

- `POST /projects`
- `GET /projects`
- `GET /projects/{id}`
- `DELETE /projects/{id}`
- `POST /projects/{id}/scan`: 202 and a job; an active scan is reused
- `GET /projects/{id}/scan`: the latest job and its discovery report
- `GET /jobs/{id}`

Models:

- `GET /projects/{id}/models`
- `GET /models/{id}`
- `POST /models/{id}/inspect`
- `POST /models/{id}/trace`
- `GET /models/{id}/architecture`

Runtime (W2, implemented):

- `GET /runtime/capabilities`: the isolation this machine actually enforces
- `GET /projects/{id}/interpreters`: venv interpreters found from `pyvenv.cfg`, never launched
- `POST /projects/{id}/approvals/preview`: full disclosure; creates nothing
- `POST /projects/{id}/approvals`: immutable approval of one exact configuration
- `GET /approvals/{id}`

Runs:

- `POST /runs`
- `GET /runs/{id}`: includes `graph_record_id` after a successful inspection run
- `POST /runs/{id}/start`
- `POST /runs/{id}/stop`
- `GET /runs/{id}/events?after=&type=`: replay and live polling (ADR 0009)
- `GET /runs/{id}/activations?graph=`: activation summaries placed on a graph only if the run trained exactly that model
- `GET /projects/{id}/runs`
- `GET /runs/{id}/attention`: attention maps of a generation run (ADR 0010)
- `GET /runs/{id}/tokens`: labels for observed token ids, from the approved vocabulary file
- `GET /runs/{id}/metrics`

Graphs:

- `GET /graphs/{id}`
- `GET /graphs/{id}/source?path=`: a source file the graph's provenance references; any other path is refused
- `GET /graphs/{id}/nodes/{node_id}`
- `GET /graphs/{id}/edges/{edge_id}`
- `GET /graphs/{id}/layers`

`inspect` and `trace` create jobs that require an approved execution
configuration (Security.md §5).

Define exact schemas, pagination, authorization, error format and
idempotency before implementation.

WebSocket events may include `run.started`, `run.stopped`,
`training.metrics`, `node.activation`, `trace.completed` and
`trace.failed`. Every event needs a schema version, event ID, run ID,
timestamp and sequence number. Support reconnects and duplicate handling.
Do not stream raw tensors by default.

## 14. Database and storage

Core entities: User, Project, ProjectFile metadata, AnalysisJob,
DetectedModel, ArchitectureGraph, ArchitectureNode, ArchitectureEdge,
ExecutionRun, ExecutionApproval, ExecutionEvent, MetricSeries, Artifact
and Adapter metadata.

SQLite is the default store, and PostgreSQL is supported for shared or
hosted deployments
([ADR 0002](docs/architecture/adr/0002-sqlite-default-storage.md)). Use
SQLAlchemy's portable JSON type for flexible metadata. PostgreSQL-only
features such as JSONB operators need a working SQLite fallback.

Store large checkpoints, traces and high-volume telemetry in filesystem or
object storage, not in large relational rows. Version and compress graph
payloads.

## 15. AI-assisted understanding

LLMs are optional assistants, not the source of truth. Deterministic
analysis comes first.

An LLM may explain custom modules, summarize source, identify likely
relationships, explain tensor transformations or draft documentation.

- Give it the relevant source, NO-IR, runtime evidence and framework
  metadata.
- Validate its structured output.
- Store explanations separately from canonical graph data.
- Cite source locations and label uncertainty.
- Never let an LLM silently mutate verified graph data.

## 16. Repository layout

```text
neural-observatory/
├── apps/
│   ├── web/
│   └── desktop/            # deferred (Rules.md §12); do not create yet
├── services/
│   ├── api/
│   ├── analysis-worker/
│   └── runtime-agent/
├── packages/
│   ├── no-ir/              # canonical Pydantic schemas
│   ├── event-schema/
│   ├── python-sdk/
│   └── frontend-types/     # generated from no-ir / event-schema (ADR 0004)
├── integrations/
│   ├── pytorch/
│   ├── huggingface/
│   ├── onnx/
│   ├── tensorflow/
│   └── rag/
├── tests/
│   ├── fixtures/
│   ├── unit/
│   ├── integration/
│   ├── e2e/
│   └── benchmarks/
├── examples/
│   ├── mlp/
│   ├── cnn/
│   ├── transformer/
│   ├── moe/
│   └── rag/
├── docs/
│   ├── architecture/
│   │   └── adr/            # Architecture Decision Records
│   ├── api/
│   ├── adapters/
│   ├── development/
│   └── security/
├── scripts/
├── docker/
├── docker-compose.yml
├── CLAUDE.md
├── Architecture.md
├── Rules.md
└── Security.md
```

This is the target layout. Create directories only when they are needed.

## 17. Roadmap

The canonical, dependency-ordered roadmap is the **Priority order** in
[CLAUDE.md](CLAUDE.md). Do not start a phase before the preceding phases
are validated.

## 18. Validation

The golden fixtures and required test categories are listed in
[Rules.md §9](Rules.md).

Validate:

- Layer identification.
- Parameter counts.
- Tensor shapes and dtypes.
- Edge relationships and operation order.
- Residual connections.
- Source mappings and runtime mapping.
- Metric consistency.
- Lost or duplicate events.
- Instrumentation overhead.

Initial targets to benchmark (not existing guarantees):

- Small repository scan in under 10 seconds.
- A 1,000-node graph displayed in under 2 seconds once the graph data is
  available.
- Default telemetry at 2–5 updates per second.
- Search in under 200 ms for 10,000 nodes.

## 19. AtlasLLM validation

AtlasLLM is the first serious integration. It is the project owner's own
decoder-only transformer, built from scratch in PyTorch. It is not
complete, but it goes beyond an MVP.

- **Local path:** `D:\WorkSpace\LLMs\AtlasLLM`. The upstream repository is
  `github.com/igmoiiz/AtlasLLM`.
- **Validation pin:** commit `d579d5374690c63cbc818ada60afdb8f66ab949f`
  (2026-11-08, the `main` HEAD at pin time). Golden graphs are captured
  against this commit. Move the pin only through an ADR README update.
- **Package:** `atlas-llm` 0.1.0, Python ≥ 3.11, `torch>=2.0`.
- **Areas:** `model/`, `inference/` (including a KV cache), `training/`,
  `tokenizer/`, `data_pipeline/`, `evaluation/`, `harness/`, `safety/`,
  `monitoring/` and `scripts/`, plus YAML configs and its own test suite.
- **Model shape:** model code reads hyperparameters only from a frozen
  `ModelConfig` dataclass (`model/config.py`).
- **Static notes:** these come from reading the files, not from
  instantiating the model, so they have `static` evidence only. Re-verify
  them by structural inspection:
  - learned positional embeddings;
  - a custom LayerNorm;
  - GELU feed-forward;
  - multi-head causal self-attention with a cached-prefix path.
- **Checkpoints:** the checkpoints under `checkpoints/` are untrusted
  artifacts. Load them only through the approved runtime path
  (Security.md §12).
- **AtlasMoE:** located at `D:\WorkSpace\LLMs\AtlasMoE`. As of 2026-12-07
  it has no commits and no source files, so it cannot be validated yet.

Analyze its actual source and configuration. Do not assume its
architecture before inspecting it.

Inspect:

- Embeddings and positional mechanism.
- Attention, Q/K/V, normalization, feed-forward and residuals.
- LM head and parameter counts.
- Training loss, gradients and optimizer.
- Inference, token generation, and KV cache where present.

For AtlasMoE, inspect the router, experts, top-k selection, routing
distribution, expert utilization and load balancing.

Then validate against an independent small CNN or MLP repository, to make
sure the engine is reusable and not Atlas-specific.

## 20. Differentiation

- Repository-to-architecture reconstruction.
- Architecture-to-source navigation.
- Static and dynamic evidence.
- Hierarchical inspection from application down to operation and selected
  neuron or tensor.
- Unified neural network, transformer, MoE and RAG views.
- Local-first analysis.

The primary purpose is understanding what an AI system consists of and
how it operates, not duplicating an experiment-tracking dashboard.
