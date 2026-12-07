# ADR 0004 — Frontend types are generated from the Pydantic schemas

- **Status:** Accepted 2026-12-07 (owner approved merge of PR #1)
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

### Generator (recorded 2026-12-07, Phase 7a)

- **Tool:** [`json-schema-to-typescript`](https://www.npmjs.com/package/json-schema-to-typescript),
  pinned to exactly `16.0.0` in `packages/frontend-types/package.json` and
  locked in the root `package-lock.json`. It is MIT-licensed, has no runtime
  footprint (types only), and reads the committed JSON Schema directly, so
  generation needs no Python.
- **Alternatives considered:** `quicktype` (larger, aimed at JSON samples,
  weaker `$defs` handling); `openapi-typescript` (needs an OpenAPI document,
  which NO-IR is not); hand-written types (rejected above).
- **Input:** `packages/no-ir/schema/no-ir-<version>.schema.json`, unchanged.
  The script `packages/frontend-types/scripts/generate.mjs` strips Pydantic's
  per-property `title`s in memory (otherwise every field becomes its own
  alias type) and names the root `ArchitectureGraph`.
- **Output:** `packages/frontend-types/src/no-ir.ts`, LF line endings,
  committed.
- **Drift check:** `npm run types:check` regenerates in memory and fails if
  the committed file differs. CI runs it in the `web` job.
- **Optional fields:** the schema is exported in validation mode, so every
  field with a default is optional in TypeScript. The web app fills in
  exactly the schema defaults at the fetch boundary (`apps/web/src/lib/graph.ts`)
  and never assumes `is_complete` is true.
- **Scope:** NO-IR only for now. Event-schema types are generated the same
  way when the UI first consumes runtime events (Phase 9). API envelope types
  (`Page`, project and graph summaries, the error envelope) are not in a
  committed schema yet and are hand-written in `apps/web/src/lib/api-types.ts`.

## Consequences

- There is one source of truth, and the JSON Schema files double as a
  published contract.
- Validators that JSON Schema cannot express (cross-field checks) exist
  only in Python. The frontend must treat backend validation as
  authoritative.

## Revisit when

- A schema feature needed by NO-IR cannot round-trip through JSON Schema.
