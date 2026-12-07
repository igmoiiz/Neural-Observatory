# ADR 0001 — Approved, isolated execution before structural inspection

- **Status:** Proposed (resolution drafted during the documentation cleanup; the project owner may reverse it)
- **Date:** 2026-12-07

## Context

Structural inspection (`nn.Module` traversal), FX tracing, `torch.export`
and checkpoint loading all require importing and instantiating project
code. Security.md requires that project code runs only after explicit
approval and inside an isolated environment.

The previous priority order placed PyTorch structural inspection at step 5
and security hardening at step 13. Read literally, step 5 would have
executed untrusted code with no approval flow and no isolation.

## Options considered

1. **Static-only MVP.** Postpone all instantiation until hardening is done.
   Safe, but the MVP cannot report tensor shapes, parameter counts or
   traced edges, which are the product's core value.
2. **Execute in the backend process during inspection.** Fast to build, but
   it violates Security.md and conflates scanning with execution.
3. **Insert a minimal approval-and-isolation baseline before structural
   inspection.** Full hardening stays last.

## Decision

Option 3. A new phase, *Execution approval and isolation baseline*, comes
before PyTorch structural inspection. It delivers:

- the approval screen and record from Security.md §5;
- execution in a separate process and environment that the user selects,
  never in the API or scanner process;
- a timeout, stop/cancel controls and child-process cleanup;
- CPU, RAM and process limits where the OS allows them;
- network disabled by default where the platform allows it, with any gap
  reported.

Structural inspection, tracing and checkpoint loading are classified as
runtime execution (Security.md §5) and go only through this path.

## Consequences

- Shapes, parameter counts and traces become available early and
  honestly gated.
- The baseline is **not** a hostile-code sandbox. Until the hardening phase
  is tested, the UI must state that inspection runs the user's own code
  with limited isolation, and that it is meant for repositories the user
  trusts.
- General release of runtime execution still requires the full Security.md
  §18 checklist.

## Revisit when

- The hardening phase delivers tested VM or strong-sandbox isolation. The
  baseline should then route through it.
- A safe metadata-only path (for example ONNX or `safetensors` plus a
  config) covers enough models that instantiation is rarely needed.
