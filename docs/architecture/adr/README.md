# Architecture Decision Records

Each ADR records its context, the options considered, the decision, its
consequences and when to revisit it (see Rules.md §10).

| ADR | Title | Status |
|---|---|---|
| [0001](0001-isolated-execution-before-structural-inspection.md) | Approved, isolated execution before structural inspection | Accepted |
| [0002](0002-sqlite-default-storage.md) | SQLite by default, PostgreSQL optional | Accepted |
| [0003](0003-no-ir-provenance-hierarchy-shapes-ids.md) | NO-IR provenance, hierarchy, symbolic shapes and stable IDs | Accepted |
| [0004](0004-shared-types-from-pydantic.md) | Frontend types are generated from the Pydantic schemas | Accepted |
| [0005](0005-runtime-agent-in-target-environment.md) | The runtime agent runs inside the target project's environment | Accepted |
| [0006](0006-uv-workspace.md) | Python workspace managed with uv | Accepted |
| [0007](0007-v1-scope-for-january-deadline.md) | v1 scope fitted to the 2027-01-31 deadline | Accepted |
| [0008](0008-inspection-recipes-and-capture.md) | Inspection recipes, meta-device capture and server-side normalization | Proposed |
| [0009](0009-training-telemetry.md) | Training telemetry from hooks, delivered by polling | Proposed |
| [0010](0010-generation-tracing.md) | Observe the project's own generation loop | Proposed |

## Resolved by the owner

- **License:** proprietary, all rights reserved ([LICENSE.md](../../../LICENSE.md)).
- **AtlasLLM:** the owner's from-scratch LLM, at `D:\WorkSpace\LLMs\AtlasLLM`
  (Architecture.md §19). AtlasMoE has no source yet.
- **AtlasLLM validation pin:** commit `d579d5374690c63cbc818ada60afdb8f66ab949f`
  (chosen 2026-12-07 at the owner's delegation: the HEAD of `main` at the time).

## Open decisions (owner input needed)

- **Desktop app.** `apps/desktop/` is deferred (Rules.md §12). Whether to
  build it, and with what technology, is undecided.
