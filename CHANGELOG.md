# Changelog

## Unreleased

### Added

- W6, transformer explorer (ADR 0010):
  - `generation_trace` task: runs the project's own generation script with hooks.
  - Each model call is recorded: inputs, returned cache tensors and their size, and top next-token probabilities before sampling.
  - Attention maps per module and head, from softmax or recomputed from `scaled_dot_product_attention`.
  - Token labels from a project vocabulary file.
  - Generation view: calls table, KV-cache growth chart, top-token bars, and an attention heatmap with a table alternative.
  - Event schema 0.3.0 (`generation.step`); migration `0006` (`run_artifacts`).

- W5, training telemetry (ADR 0009):
  - `training_run` task: runs a discovered script with its arguments and an optional clean step limit, with hooks installed and no changes to project code.
  - Live charts of the value `.backward()` was called on, learning rate, gradient norm and step time; diverged values are shown as gaps.
  - Activation summaries of the model's top module levels.
  - Hook overhead, dropped messages and project files changed by the run.
  - Activations on a graph only when the run trained exactly that model.
  - Event schema 0.2.0 (additive): non-finite metric values, activations by module path.
  - Supervisor: batched event writes, rate limiting, live output; migration `0005`.

- W4, the MVP flow in the browser:
  - Add a local folder, scan it, pick a model, review exactly what will run, approve, run, and open the graph.
  - An approval is refused if what would run has changed since it was reviewed (`expected_hash`).
  - Collapsible blocks. Larger graphs open as an outline; edges into a collapsed block are drawn to the block, and grouped lines list every recorded edge.
  - Source panel: the code behind a node, highlighted, with a warning if the file changed after the capture.
  - `GET /graphs/{id}/source` serves only files that the graph's own provenance references.
  - Virtual environments in `~/.neural-observatory/envs` are offered as interpreters.

- W3, structural inspection of PyTorch models (ADR 0008):
  - `structural_inspection` task: builds a discovered class from a declarative, approved recipe, on the `meta` device by default.
  - Capture of the module tree, parameters and buffers, module input and output shapes, and data flow from `torch.export` with FX as a fallback.
  - Server-side normalization to NO-IR with separate `structural`, `traced`, `runtime` and `inferred` evidence, residual-connection detection and explicit limitations.
  - Runs link to the graph they produced (`graph_record_id`, migration `0004`); `trace.completed` and `trace.failed` events.
  - Golden fixtures: MLP, residual CNN, small transformer and a dynamic-control-flow model. CI `inspection` job with CPU-only torch.
  - CUDA devices are hidden from approved runs.

- W2, run approval and isolation baseline (ADR 0001):
  - `services/runtime-agent`: a stdlib-only agent, launched by file path with `python -I`, that reports the environment from package metadata.
  - Isolation capability probe and full approval disclosure, with immutable hashed approvals bound to the disclosed isolation.
  - Run supervisor:
    - Windows Job Object (kill-on-close, memory and process limits) or a POSIX process group, plus network namespace where available;
    - scrubbed environment and private temp HOME;
    - bounded stdout and stderr tails;
    - a dedicated events channel with supervisor-stamped envelopes;
    - a synthesized `run.stopped` event;
    - one active run at a time, and interrupted-run recovery.
  - Runtime and run endpoints, with migration `0003`.
  - Origin and content-type guard against cross-site state-changing requests.
- Phase 7a (UI track):
  - Host allowlist in the web server (`apps/web/src/proxy.ts`), closing a DNS-rebinding read path through the API rewrite.
  - `packages/frontend-types`: TypeScript types generated from the NO-IR JSON Schema by pinned `json-schema-to-typescript` 16.0.0, with a CI drift check (ADR 0004 records the choice).
  - `apps/web`: Next.js 16 + TypeScript (strict) + Tailwind 4 read-only viewer. Projects and graph lists, React Flow canvas with ELK layout and per-category node components, evidence badge on every node, incomplete-capture banner, inspector with shapes, parameters, attributes, every provenance record and limitations, a keyboard-accessible node list, and loading, empty, error and partial states. `/api/v1` is proxied to the loopback API by a Next.js rewrite (no CORS).
  - Vitest component tests and a Playwright smoke test against the real API, fed by `apps/web/e2e/fixture_api.py` (schema test data stored through `save_graph`, not golden graphs). CI `web` job.
- W1, scanner and static discovery:
  - `packages/adapter-sdk`: the adapter contract, plus a bounded read-only `ProjectSnapshot`.
  - `services/analysis-worker` (`observatory_scanner`) scanner:
    - honours root and nested `.gitignore` files;
    - default exclusions;
    - sensitive-file refusal;
    - never follows symlinks or junctions;
    - lists checkpoints and data without reading them, and flags pickle formats;
    - file, depth and read-budget limits;
    - manifest dependency parsing (`setup.py` via its AST, never executed);
    - import census;
    - entry points;
    - a discovery report with `executed_code: false`.
  - `integrations/pytorch` static discovery:
    - `nn.Module` classes resolved through aliases, relative imports, re-exports and project inheritance;
    - `__init__` attribute calls;
    - root/submodule roles;
    - config classes;
    - training and inference scripts (heuristic).
  - API: `POST/GET /projects/{id}/scan` and `GET /jobs/{id}`, backed by an in-process job runner; migration `0002`.

- Phase 1:
  - `packages/event-schema` 0.1.0: typed runtime events, sequence tracking, bounded parsing, committed JSON Schema.
  - `services/api` 0.1.0: FastAPI skeleton (loopback only, Host allowlist, error format, request IDs, cursor pagination), projects endpoints, read-only NO-IR graph endpoints, SQLite storage with Alembic migration `0001`.
- AtlasLLM validation pinned to commit `d579d537`.
- Delivery plan: v1 by 2027-01-31 in 8 weekly sprints with two parallel tracks (`docs/architecture/delivery-plan.md`, ADR 0007).

### Fixed

- CI checkout: the repository uses SHA-256 object IDs, which `actions/checkout` cannot fetch, so CI now checks out with plain git.

### Phase 0

- Phase 0 technical design (`docs/architecture/phase-0-design.md`).
- ADR 0006: uv workspace.
- `packages/no-ir` 0.1.0, containing:
  - Pydantic models with provenance, hierarchy, symbolic shapes and limitations;
  - graph integrity validation;
  - deterministic IDs;
  - the schema-version compatibility rule;
  - a committed JSON Schema with a drift test.
- uv workspace (Python 3.12), Ruff and pytest configuration, and a GitHub Actions CI workflow.
- `.gitignore` and `.gitattributes`.

### Changed

- ADRs 0001–0005 are now Accepted.
- Architecture.md §5 now reflects the implemented schema, and §19 corrects the list of AtlasLLM areas.

## 2026-12-07: Documentation cleanup (PR #1)

- Specs restructured, ADRs 0001–0005 added, proprietary license and README added.
