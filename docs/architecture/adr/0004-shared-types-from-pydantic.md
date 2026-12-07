# ADR 0004 — Frontend types are generated from the Pydantic schemas

- **Status:** Proposed (resolution drafted during the documentation cleanup; the project owner may reverse it)
- **Date:** 2026-12-07

## Context

The repository layout contains `packages/no-ir`, `packages/event-schema`
and `packages/frontend-types`, but the documents never said which side is
the source of truth or how the TypeScript types stay in sync.

## Options considered

1. **Hand-write the TypeScript types.** They drift silently.
2. **Make the TypeScript or JSON Schema files the source and generate
   Python from them.** That loses Pydantic validators as the primary
   definition.
3. **Make Pydantic the source, export JSON Schema, and generate TypeScript
   from it.**

## Decision

Option 3. The Pydantic models in `packages/no-ir` and
`packages/event-schema` are canonical. A script exports versioned JSON
Schema files, and a pinned code generator produces `packages/frontend-types`
from them. Generated files are committed. CI regenerates them and fails if
the result differs from what is committed.

The specific generator tool is chosen when the frontend package is created
and recorded in this ADR.

## Consequences

- There is one source of truth, and the JSON Schema files double as a
  published contract.
- Validators that JSON Schema cannot express (cross-field checks) exist
  only in Python. The frontend must treat backend validation as
  authoritative.

## Revisit when

- A schema feature needed by NO-IR cannot round-trip through JSON Schema.
