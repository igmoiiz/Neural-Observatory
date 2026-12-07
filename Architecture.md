# Neural Observatory --- Architecture Specification

## 1. Product definition

Neural Observatory is a local-first platform for reconstructing,
inspecting, visualizing and profiling AI/ML systems. A developer
connects a repository, model artifact or pipeline. The platform
discovers relevant components, creates an evidence-backed
representation, and presents interactive architecture and execution
views.

It should answer: what the project contains; which frameworks it uses;
where models are defined; how layers connect; what tensors flow through
operations; what executes during training/inference; how transformer
attention, KV cache and token generation work; how RAG requests move
through retrieval and generation; and where performance bottlenecks
occur.

Static source analysis, instantiated-model inspection and runtime
tracing are different forms of evidence and must never be conflated.

## 2. Users and product subsystems

Target users: ML engineers, researchers, LLM engineers, RAG developers,
students, AI teams and open-source maintainers.

Subsystems: 1. Repository Intelligence --- scans files, dependencies,
entry points, models and pipeline components. 2. Architecture Engine ---
reconstructs model structures and computational graphs. 3. Neural
Network Visualizer --- layers, neurons, connections, weights,
activations and gradients. 4. Transformer/LLM Explorer --- embeddings,
attention, Q/K/V, transformer blocks, KV cache and generation. 5. RAG
Explorer --- ingestion, chunking, embedding, retrieval, reranking,
context and generation. 6. Execution Observatory --- training and
inference events. 7. Performance Observatory --- timing, throughput,
memory and hardware telemetry.

## 3. Framework scope

Initial priority: PyTorch, custom MLP/CNN, custom transformers, Hugging
Face, MoE and RAG.

Planned adapters: ONNX, TensorFlow/Keras, JAX/Flax, scikit-learn,
LangChain, LlamaIndex, Haystack and custom pipelines.

Support is capability-based. An adapter may provide static discovery and
structural inspection without runtime tracing or gradient capture.

## 4. System architecture

Logical components: - Web frontend: Next.js UI, graph canvas,
inspectors, dashboards and source navigation. - Backend API: FastAPI,
projects, job orchestration, graph access and persistence. - Analysis
worker: scanner, static analyzer, model discovery, adapters and graph
normalization. - Runtime agent: explicitly approved execution and
instrumentation. - NO-IR package: shared versioned graph and event
schemas. - Storage: relational metadata and filesystem/object storage
for large artifacts.

A modular monolith is acceptable for the MVP; preserve boundaries
without premature microservices.

``` text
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
        +-----------+-----------+
        |                       |
 Structural Inspection     Approved Runtime
        |                       |
 Framework Adapter        Runtime Instrumentation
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

Conceptual starting model:

``` python
class ArchitectureGraph:
    id: str
    schema_version: str
    project_id: str
    model_id: str
    framework: str
    framework_version: str | None
    graph_type: str
    nodes: list["ArchitectureNode"]
    edges: list["ArchitectureEdge"]
    metadata: dict


class ArchitectureNode:
    id: str
    name: str
    operation: str
    category: str
    source_file: str | None
    source_line: int | None
    input_shapes: list
    output_shapes: list
    parameters: dict
    attributes: dict
    evidence: str
    confidence: float | None


class ArchitectureEdge:
    id: str
    source: str
    target: str
    tensor_name: str | None
    tensor_shape: list | None
    tensor_dtype: str | None
    edge_type: str
    attributes: dict
```

This is conceptual pseudocode. Production schemas require Pydantic
validation, explicit types, stable IDs, versioning and documented
optionality.

Initial node categories: Input, Output, Linear, Convolution, Activation,
Normalization, Attention, Embedding, Pooling, Dropout, Residual,
FeedForward, Router, Expert, Loss, Optimizer and CustomOperation. Custom
categories must remain possible.

Evidence provenance: - `static`: found in source. - `structural`:
inspected from an instantiated model. - `traced`: extracted from a graph
tracing/export process. - `runtime`: observed during execution. -
`inferred`: heuristic or AI-derived. - `user_defined`: supplied by the
user.

Preserve source references, capture method and limitations. Do not use a
confidence score as a substitute for provenance.

Support nested graphs: application, pipeline, model, block, operation
and selected neuron/tensor detail.

## 6. Framework adapters

Adapters isolate framework-specific logic. Conceptual interface:

``` python
class FrameworkAdapter:
    def detect(self, project): ...
    def discover_models(self, project): ...
    def inspect(self, model): ...
    def trace(self, model, example_inputs): ...
    def normalize(self, result): ...
    def capabilities(self): ...
```

Use typed inputs/outputs and explicit capability/limitation reports in
the final interface.

### PyTorch

Use complementary approaches: - Python static analysis for discovery. -
`nn.Module` traversal for instantiated hierarchy. - PyTorch FX for
supported symbolic graph tracing. - `torch.export` for supported
exported graphs. - Hooks for selected activations and gradients. -
PyTorch Profiler for operator and performance traces.

Dynamic control flow, custom operators and data-dependent behavior may
prevent complete capture. Preserve partial results and report
limitations.

### Other adapters

-   Hugging Face: config, module hierarchy, outputs and supported hooks.
-   ONNX: imported graph and tensor metadata.
-   TensorFlow/Keras: layer inspection and supported graph tracing.
-   JAX/Flax: adapter-specific tracing and graph capture.
-   scikit-learn: estimator and pipeline structure.
-   RAG: framework instrumentation plus source analysis and explicit
    integrations.

## 7. Repository analysis workflow

1.  Connect local directory, repository or archive.
2.  Validate path and source.
3.  Scan files respecting ignore rules.
4.  Detect languages, frameworks and dependency versions.
5.  Find model classes, configs, entry points, training and inference
    scripts.
6.  Produce discovery report.
7.  User selects model/pipeline.
8.  Explain runtime requirements and request approval if needed.
9.  Inspect or trace.
10. Normalize to NO-IR.
11. Validate graph and provenance.
12. Render and report partial capture.

Scanner requirements: respect `.gitignore`; exclude virtual
environments, `node_modules`, build outputs and caches by default;
detect notebooks without executing; detect common checkpoints; identify
configs/training/inference files; handle monorepos and nested packages;
support multiple models; avoid secrets and large datasets by default.

Never execute project code or install dependencies during scanning.

## 8. Visualization design

Main workspace: - Left: project/file/model explorer. - Center:
interactive architecture canvas. - Right: node/edge inspector. - Bottom:
logs, metrics, execution events and diagnostics.

Navigation: Overview, Architecture, Neural Network, Transformer, RAG
Pipeline, Training, Inference, Profiling, Source Explorer and Settings.
Hide irrelevant views when the project does not contain that system
type.

Initial node components: InputNode, OutputNode, LinearNode, ConvNode,
AttentionNode, TransformerBlockNode, NormalizationNode, EmbeddingNode,
ActivationNode, ResidualNode, MoENode, ExpertNode, RAGNode and
CustomOperationNode.

Interactions: pan/zoom, selection, multi-selection, expand/collapse,
search, filtering, minimap, auto-layout, grouping, highlighting, source
navigation and SVG/PNG export.

Large graph strategy: hierarchical graphs, lazy expansion, layer
aggregation, neuron drill-down, connection filtering, weight thresholds,
virtualized inspectors, level-of-detail rendering, canvas/WebGL for
dense views and sampling where appropriate. Do not render every neuron
or parameter of a large model at once.

## 9. Neural network explorer

Provide architecture-level and neuron-level modes. Architecture mode
displays operations and meaningful blocks. Neuron mode expands
manageable layers into individual neurons and weighted connections.

Allow positive/negative weight encoding, magnitude-based
thickness/opacity, threshold filtering and value inspection. When actual
execution data exists, show activations and gradients. Never animate
invented values.

## 10. Transformer and LLM explorer

A GPT-style decoder may contain token embeddings, positional
mechanisms/RoPE, transformer blocks, normalization, self-attention,
Q/K/V projections, attention scores/masks, softmax, output projection,
residual connections, feed-forward layers, final normalization, LM head
and logits.

This is not a hardcoded template. Derive actual components from model
config, module structure and implementation.

Support MHA, MQA, GQA, differing normalization placements, positional
methods, MLP variants, shared embeddings and sparse routing where
implemented.

Attention inspector: layer/head selection, token selection, heatmaps,
Q/K/V inspection, score matrices, softmax, head outputs and
cross-attention where applicable. Label attention values as
measurements, not complete explanations of reasoning.

KV cache inspector: key/value tensors, per-layer cache structure,
sequence length, shapes, dtype, memory and growth during generation,
where supported.

Token generation: prompt, tokenizer, token IDs, embeddings, transformer
execution, logits, decoding/sampling and next-token iteration. Expose
temperature, top-k and top-p only when supported by the actual
implementation.

MoE inspector: router logits/probabilities, top-k selection, selected
experts, execution, output combination, utilization and load balancing.
Distinguish configured experts from those activated for a specific
input.

## 11. RAG explorer

Represent actual stages when present:

``` text
Document Sources -> Loader -> Text Extraction -> Chunking
 -> Embedding Model -> Vector Database

User Query -> Query Embedding -> Retriever -> Reranker
 -> Context Construction -> LLM -> Response
```

Do not assume all stages exist or that LangChain is used.

For individual requests, show query, retrieved document IDs/chunks,
similarity and reranking scores, final context, prompt construction,
model invocation and output, subject to privacy controls.

Start with framework-neutral tracing, then add LangChain, LlamaIndex,
Haystack, custom FastAPI and direct vector DB integrations.

## 12. Execution and profiling

Training metrics: epoch, batch, training/validation loss, accuracy/task
metrics, learning rate, gradient norm, weight norm, throughput and
duration.

Tensor inspection: inputs, outputs, selected activations, selected
gradients, parameters and attention matrices. Capture summaries by
default; raw tensor capture is explicit and bounded.

Use PyTorch Profiler where appropriate for operator timing, shapes,
CPU/CUDA activity, memory and traces. Detailed profiling can introduce
overhead and must disclose it.

Hardware telemetry, where available: CPU, RAM, GPU utilization/memory,
temperature/power, disk and throughput. Label source and sampling
interval.

## 13. API architecture

Base path: `/api/v1`.

Projects: - `POST /projects` - `GET /projects` - `GET /projects/{id}` -
`DELETE /projects/{id}` - `POST /projects/{id}/scan` -
`GET /projects/{id}/scan`

Models: - `GET /projects/{id}/models` - `GET /models/{id}` -
`POST /models/{id}/inspect` - `POST /models/{id}/trace` -
`GET /models/{id}/architecture`

Runs: - `POST /runs` - `GET /runs/{id}` - `POST /runs/{id}/start` -
`POST /runs/{id}/stop` - `GET /runs/{id}/events` -
`GET /runs/{id}/metrics`

Graphs: - `GET /graphs/{id}` - `GET /graphs/{id}/nodes/{node_id}` -
`GET /graphs/{id}/edges/{edge_id}` - `GET /graphs/{id}/layers`

Define exact schemas, pagination, authorization, error format and
idempotency before implementation.

WebSocket events may include `run.started`, `run.stopped`,
`training.metrics`, `node.activation`, `trace.completed` and
`trace.failed`. Every event needs schema version, event ID, run ID,
timestamp and sequence number. Support reconnect and duplicate handling.
Do not stream raw tensors by default.

## 14. Database and storage

Core entities: User, Project, ProjectFile metadata, AnalysisJob,
DetectedModel, ArchitectureGraph, ArchitectureNode, ArchitectureEdge,
ExecutionRun, ExecutionEvent, MetricSeries, Artifact and Adapter
metadata.

Use PostgreSQL for persistent metadata and SQLite as an optional
single-user mode. JSON/JSONB can hold flexible metadata. Store large
checkpoints/traces in filesystem or object storage, not large relational
rows. Version and compress graph payloads.

## 15. AI-assisted understanding

LLMs are optional assistants, not the source of truth. Deterministic
analysis comes first.

An LLM may explain custom modules, summarize source, identify likely
relationships, explain tensor transformations or draft docs. Provide
relevant source, NO-IR, runtime evidence and framework metadata.
Validate structured output. Store explanations separately from canonical
graph data. Cite source locations and label uncertainty. Never let an
LLM silently mutate verified graph data.

## 16. Repository layout

``` text
neural-observatory/
├── apps/
│   ├── web/
│   └── desktop/
├── services/
│   ├── api/
│   ├── analysis-worker/
│   └── runtime-agent/
├── packages/
│   ├── no-ir/
│   ├── event-schema/
│   ├── python-sdk/
│   └── frontend-types/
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

This is the target layout; create directories as needed.

## 17. Milestones

1.  Foundation: decisions, repository structure, NO-IR and API
    contracts.
2.  Repository Intelligence: local connector, scanner,
    framework/dependency detection and model discovery.
3.  PyTorch Architecture Engine: module inspection, FX, `torch.export`,
    shapes and graph validation.
4.  Architecture Explorer: canvas, nodes, inspectors and source mapping.
5.  Runtime: agent, hooks, activations, gradients, metrics and
    profiling.
6.  Transformer Explorer: Hugging Face, attention, QKV, KV cache,
    generation and MoE.
7.  RAG Explorer: pipeline detection and request tracing.
8.  Framework expansion: ONNX, TensorFlow/Keras, JAX/Flax, scikit-learn
    and integrations.
9.  Production readiness: security, performance, packaging, docs and
    release.

## 18. Validation

Golden fixtures: MLP/XOR, CNN, residual network, custom transformer,
small Hugging Face model, MoE, RAG and dynamic-control-flow model.

Validate layer identification, parameter counts, tensor shapes/dtypes,
edge relationships, operation order, residual connections, source
mappings, runtime mapping, metric consistency, lost/duplicate events and
instrumentation overhead.

Initial targets to benchmark, not existing guarantees: - Small
repository scan under 10 seconds. - 1,000-node graph display under 2
seconds once graph data is available. - Default telemetry 2--5
updates/second. - Search under 200 ms for 10,000 nodes.

## 19. AtlasLLM validation

Use AtlasLLM as the first serious integration. Analyze its actual source
and configuration; do not assume architecture before inspection.

Inspect embeddings, positional mechanism, attention, Q/K/V,
normalization, feed-forward, residuals, LM head, training
loss/gradients/optimizer, inference, token generation, KV cache where
present, and parameter counts.

For AtlasMoE inspect router, experts, top-k selection, routing
distribution, expert utilization and load balancing.

Then validate against an independent small CNN or MLP repository to
ensure the engine is reusable and not Atlas-specific.

## 20. Differentiation

-   Repository-to-architecture reconstruction.
-   Architecture-to-source navigation.
-   Static and dynamic evidence.
-   Hierarchical inspection from application to operation and selected
    neuron/tensor.
-   Unified neural network, transformer, MoE and RAG views.
-   Local-first analysis.

The primary purpose is understanding what an AI system consists of and
how it operates, not duplicating an experiment-tracking dashboard.
