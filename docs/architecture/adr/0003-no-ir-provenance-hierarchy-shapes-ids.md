# ADR 0003 — NO-IR provenance, hierarchy, symbolic shapes and stable IDs

- **Status:** Proposed (resolution drafted during the documentation cleanup; the project owner may reverse it). The exact Pydantic schema is Phase 0 work.
- **Date:** 2026-12-07

## Context

The earlier conceptual NO-IR sketch had four gaps:

- Each node had a single `evidence: str`, but one fact can be supported by
  several sources (for example a static finding and a structural
  inspection).
- Edges carried no evidence.
- Nested graphs were required, but the sketch had no way to express
  nesting.
- Shapes were untyped lists, so symbolic dimensions such as `batch` and
  `seq_len` could not be represented.

"Stable IDs" was required, but no strategy was given.

## Options considered

- **Provenance:** a single enum per element, versus a list of provenance
  records. A single enum loses information when sources agree or
  conflict.
- **Hierarchy:** a separate graph per level linked by reference, versus a
  `parent_id` on nodes plus optional subgraph references. Both are
  workable. `parent_id` keeps one graph queryable and supports lazy
  expansion.
- **IDs:** random UUIDs, versus IDs derived from content. Random UUIDs
  change on every re-scan and break diffs, bookmarks and annotations.

## Decision

1. Nodes and edges carry `provenance: list[Provenance]`. Each record holds
   an evidence kind (`static`, `structural`, `traced`, `runtime`,
   `inferred` or `user_defined`), the capture method, the adapter name and
   version, an optional source reference, and a timestamp. `confidence` is
   optional and never replaces provenance.
2. Nodes carry an optional `parent_id`. A node may reference a lazily
   loaded subgraph. The levels are application, pipeline, model, block,
   operation, and selected neuron or tensor detail.
3. A shape is a list of dimensions. Each dimension is an integer, a named
   symbol (for example `batch`), or explicitly unknown.
4. A node ID is derived deterministically from the model identity plus the
   node's hierarchical qualified path (for example `encoder.layers.3.attn`)
   or the traced op name. An edge ID is derived from its endpoint IDs and
   the output/input slots. Where no stable path exists, the ID is
   generated and recorded as unstable.

## Consequences

- Graphs diff cleanly across re-scans.
- The frontend can show every source of evidence for a fact.
- Validation must check that every node and edge has at least one
  provenance record, that each `parent_id` resolves, and that the parent
  links contain no cycles.

## Revisit when

- Golden-graph tests show that qualified paths are unstable for a
  framework (for example a dynamically named module).
