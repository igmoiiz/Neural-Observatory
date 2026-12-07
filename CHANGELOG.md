# Changelog

## Unreleased

### Added

- Phase 7a (UI track):
  - `packages/frontend-types`: TypeScript types generated from the NO-IR JSON Schema by pinned `json-schema-to-typescript` 16.0.0, with a CI drift check (ADR 0004 records the choice).
  - `apps/web`: Next.js 16 + TypeScript (strict) + Tailwind 4 read-only viewer. Projects and graph lists, React Flow canvas with ELK layout and per-category node components, evidence badge on every node, incomplete-capture banner, inspector with shapes, parameters, attributes, every provenance record and limitations, a keyboard-accessible node list, and loading, empty, error and partial states. `/api/v1` is proxied to the loopback API by a Next.js rewrite (no CORS).
  - Vitest component tests and a Playwright smoke test against the real API, fed by `apps/web/e2e/fixture_api.py` (schema test data stored through `save_graph`, not golden graphs). CI `web` job.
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
