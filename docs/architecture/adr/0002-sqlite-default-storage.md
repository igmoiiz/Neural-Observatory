# ADR 0002 — SQLite by default, PostgreSQL optional

- **Status:** Proposed (resolution drafted during the documentation cleanup; the project owner may reverse it)
- **Date:** 2026-12-07

## Context

The earlier documents named PostgreSQL as the primary store and SQLite as
an optional single-user mode. The product is local-first and single-user
for the MVP. Requiring a PostgreSQL server (usually via Docker) adds setup
friction that goes against the local-first principle.

## Options considered

1. **PostgreSQL only.** Strong concurrency and JSONB, but heavy local
   setup.
2. **PostgreSQL default, SQLite optional.** The previous position. Two
   code paths, and the less-tested path is the one most users would run.
3. **SQLite default, PostgreSQL optional.** Zero-setup local use, with
   PostgreSQL for shared or hosted deployments.

## Decision

Option 3. Use SQLAlchemy and Alembic with SQLite as the default and
PostgreSQL as a supported option. Flexible metadata is stored as JSON
through SQLAlchemy's portable JSON type. PostgreSQL-only features (JSONB
operators, GIN indexes) are allowed only behind an explicit dialect check,
with a working SQLite fallback.

## Consequences

- No database server is needed for local use.
- CI runs the migration and repository tests against both SQLite and
  PostgreSQL.
- SQLite write concurrency is limited. Telemetry ingestion must batch
  writes, and high-volume events may go to files (see Architecture.md
  §14).

## Revisit when

- Multi-user or hosted operation begins.
- Measured telemetry write rates exceed what batched SQLite handles.
