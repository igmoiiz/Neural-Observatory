# Delivery Plan — v1 by 2027-01-31

- **Status:** Active (set 2026-12-07; see [ADR 0007](adr/0007-v1-scope-for-january-deadline.md))
- **Deadline:** v1 release candidate by **Sunday 2027-01-31** at the latest.
- **Cadence:** one-week sprints, Monday to Sunday. Each sprint ends with a
  merged PR and green CI.

The phase order in CLAUDE.md still applies. This plan gives each phase a
date and a scope cut, and runs two tracks in parallel from week 2.

## Done (as of 2026-12-07)

| Phase | Result |
|---|---|
| 0–2 Foundation and NO-IR | Merged in PR #1 and PR #2 |
| 1 Contracts | Event schema and API skeleton, merged in PR #3 |
| 10 Transformer explorer (W6) | Built 2026-12-15 on fixtures. The AtlasLLM generation run awaits the owner's approval (its tokenizer needs the `tokenizers` package) |
| 9 Runtime instrumentation and training telemetry (W5) | Built 2026-12-15 on fixtures. AtlasLLM training awaits the owner's approval |
| 7b and 8 Collapsible graph, source mapping and browser flow (W4) | Built 2026-12-12: the MVP flow works end to end |
| 6 Structural inspection (W3) | Merged in PR #8. AtlasLLM inspected at commit `d579d537` with `configs/debug.yaml`: 122 nodes, 124 edges and 232,064 parameters, checked by hand. The graph is kept locally, not in this public repository |
| 7a Web graph viewer (UI W2) | Merged in PR #6 |
| 5 Approval and isolation baseline (W2) | Delivered 2026-12-07 (see below) |
| 3–4 Scanner and static discovery (W1) | Scanner, PyTorch static discovery and scan jobs API, delivered 2026-12-07, ahead of the W1 slot |

### W2 isolation as delivered

| Protection | Windows (Job Object) | Linux/macOS |
|---|---|---|
| Process separation, timeout, stop | enforced | enforced |
| Kill the whole process tree | enforced | enforced (process group; a child that calls `setsid` escapes) |
| Memory limit | enforced (job memory) | not enforced (an address-space limit breaks CUDA and torch) |
| Process-count limit | enforced | not enforced (`RLIMIT_NPROC` applies per user) |
| Network block | not enforced | enforced only where unprivileged user and network namespaces are allowed; probed at startup |
| Environment scrubbing, private temp HOME | enforced | enforced |
| Filesystem restriction | not enforced | not enforced |

The Windows path is tested on the development machine. The Linux path is tested in CI only.

## Sprint plan

| Week | Dates | Backend track | UI track |
|---|---|---|---|
| W1 | Dec 7–13 | **Phase 3 Scanner** and **Phase 4 PyTorch static discovery** | — |
| W2 | Dec 14–20 | **Phase 5** Approval flow, runtime agent and isolation baseline | **Phase 7a** Next.js shell, React Flow canvas, inspector (built against stored schema-test graphs) |
| W3 | Dec 21–27 | **Phase 6** Structural inspection, FX and `torch.export`; AtlasLLM golden graph | **Phase 7b** Hierarchy expand/collapse, auto-layout, evidence and limitation badges |
| W4 | Dec 28–Jan 3 | **Phase 8** Source mapping (API side); end-to-end scan → inspect → graph | **Phase 8** Source panel and node ↔ source navigation |
| W5 | Jan 4–10 | **Phase 9** Hooks, activation summaries, training metrics, WebSocket replay | Run view: live metrics charts, activation overlays |
| W6 | Jan 11–17 | **Phase 10** Transformer capture: attention, Q/K/V, KV cache, generation steps | Transformer explorer: heatmaps, token stepping |
| W7 | Jan 18–24 | **Phase 11** MoE (small fixture) and **Phase 12** RAG (minimal) | MoE routing view, RAG pipeline view |
| W8 | Jan 25–31 | **v1 hardening**: security tests, packaging, docs, release candidate | UI polish, accessibility pass, end-to-end tests |

**Milestones:**

- **MVP:** end of W4 (2027-01-03). Scan → approve → inspect AtlasLLM → view
  the graph linked to source.
- **v1 RC:** 2027-01-31.

## v1 scope cuts

These items are moved after v1. They are deferred, not dropped.

| Deferred item | Why | v1 instead |
|---|---|---|
| Phase 13 adapters (ONNX, TF/Keras, JAX, scikit-learn) | 4–6 weeks of work | PyTorch and Hugging Face only. ONNX import is a stretch goal for W8 if ahead of plan |
| VM or strong-sandbox isolation | Security.md §18 bar | ADR 0001 baseline. v1 is labelled **"trusted code only"**, and runtime execution is not released for untrusted repositories |
| LangChain, LlamaIndex and Haystack integrations | Size | Framework-neutral RAG: static detection plus a small manual tracing SDK |
| PostgreSQL CI matrix (ADR 0002) | Not needed for local v1 | SQLite only. The PostgreSQL job is added after v1 |
| AtlasMoE validation | It has no source yet | A small MoE fixture model. AtlasMoE is added when its code exists |
| Monaco editor | Heavy dependency | A lightweight read-only source viewer |
| Desktop app, multi-user, hosted mode | Already deferred | — |

## Efficiency rules

1. **Two parallel tracks from W2.** Backend and UI work in separate
   sessions and worktrees. They connect only through the NO-IR JSON Schema
   and the API, which already exist.
2. **Thin vertical slices.** Each sprint ends usable end to end, not as a
   layer finished in isolation.
3. **Tests in proportion to risk.** Full tests for the scanner, security
   and graph correctness. Smoke and end-to-end tests for UI flows.
4. **Reuse before building.** React Flow plus ELK for layout, Recharts for
   charts, PyTorch's own FX, export and hooks. No custom renderers in v1.
5. **No new infrastructure.** No Redis, no task queue: background jobs run
   as in-process threads or subprocesses.
6. **Weekly checkpoint.** If a sprint slips by more than 2 days, cut its
   scope rather than move the deadline. Record the cut in this file.

## Risks to the date

| Risk | Mitigation |
|---|---|
| FX or `torch.export` fail on AtlasLLM | Module traversal plus hooks are enough for v1. Tracing failures are recorded as limitations |
| Windows isolation limits | Report the actual isolation level. Linux-only limits are documented |
| Holiday weeks (W3–W4) | The MVP is placed at W4 with UI work started in W2. W5 can absorb up to 3 days of slip |
| React Flow on large graphs | Collapsed hierarchy by default, and lazy subgraphs |
