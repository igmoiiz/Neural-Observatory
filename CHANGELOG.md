# Changelog

## Unreleased

### Added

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
