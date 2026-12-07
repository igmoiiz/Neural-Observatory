# ADR 0007 — v1 scope fitted to the 2027-01-31 deadline

- **Status:** Accepted 2026-12-07 (owner set the deadline)
- **Date:** 2026-12-07

## Context

The owner set a hard deadline: v1 no later than 2027-01-31, which is
about 8 weeks away. The owner also has other projects. The earlier
estimate for the full roadmap was 28–43 weeks at 20–25 hours a week.

## Options considered

1. **Keep the full scope and move the date.** Rejected by the owner.
2. **Keep the full scope with no isolation or tests.** Violates
   CLAUDE.md, Rules.md and Security.md.
3. **Keep the phase order, cap each phase at about one sprint, run
   backend and UI in parallel, and defer the breadth items.**

## Decision

Option 3, as laid out in [delivery-plan.md](../delivery-plan.md).

The following are deferred until after v1:

- Phase 13 adapters (except an optional ONNX import).
- VM or strong-sandbox isolation.
- Framework-specific RAG integrations.
- The PostgreSQL CI job (ADR 0002 still holds).
- AtlasMoE validation.

## Consequences

- v1 supports PyTorch and Hugging Face models.
- Runtime execution is the ADR 0001 baseline. It is labelled for **trusted
  code only**, and it is not generally released for untrusted
  repositories (Security.md §18).
- MoE is validated on a small fixture model until AtlasMoE has source.

## Revisit when

- Any sprint slips by more than 2 days: cut scope, record it in the plan.
- After v1: schedule the deferred items.
