# Architecture Decision Records

Each ADR records its context, the options considered, the decision, its
consequences and when to revisit it (see Rules.md §10).

| ADR | Title | Status |
|---|---|---|
| [0001](0001-isolated-execution-before-structural-inspection.md) | Approved, isolated execution before structural inspection | Proposed |
| [0002](0002-sqlite-default-storage.md) | SQLite by default, PostgreSQL optional | Proposed |
| [0003](0003-no-ir-provenance-hierarchy-shapes-ids.md) | NO-IR provenance, hierarchy, symbolic shapes and stable IDs | Proposed |
| [0004](0004-shared-types-from-pydantic.md) | Frontend types are generated from the Pydantic schemas | Proposed |
| [0005](0005-runtime-agent-in-target-environment.md) | The runtime agent runs inside the target project's environment | Proposed |

## Resolved by the owner

- **License:** proprietary, all rights reserved ([LICENSE.md](../../../LICENSE.md)).
- **AtlasLLM:** the owner's from-scratch LLM, at `D:\WorkSpace\LLMs\AtlasLLM`
  (Architecture.md §19). AtlasMoE has no source yet.

## Open decisions (owner input needed)

- **AtlasLLM validation version.** Choose which commit or tag to pin the
  golden validation against. This is needed before the PyTorch structural
  inspection phase.
- **Desktop app.** `apps/desktop/` is deferred (Rules.md §12). Whether to
  build it, and with what technology, is undecided.
