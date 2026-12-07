# ADR 0005 — The runtime agent runs inside the target project's environment

- **Status:** Proposed (resolution drafted during the documentation cleanup; the project owner may reverse it)
- **Date:** 2026-12-07

## Context

Inspecting or tracing a model requires the project's own framework
versions (for example a specific torch, transformers or CUDA build). The
platform's environment cannot assume it matches. Installing the project's
dependencies into the platform environment would violate the rule that
platform and target-project environments stay separate (Security.md §8).

## Options considered

1. **Import the project into the platform's Python.** Version conflicts,
   and it breaks environment separation.
2. **Create a fresh environment automatically from the project's
   lockfile.** Convenient, but it installs dependencies without approval
   and can run package lifecycle scripts.
3. **Run a thin agent inside an interpreter or environment the user
   selects and approves.** The agent talks to the backend over the
   versioned event protocol.

## Decision

Option 3. The runtime agent is a small package with minimal dependencies
(the standard library, plus the framework already present in the target
environment). It is launched with the interpreter the user approves and
reports its own detected framework versions. It sends results as NO-IR
fragments and versioned events over a local channel. Creating or modifying
a target environment is a separate action that needs its own approval.

## Consequences

- The platform supports many framework versions without bundling them.
- The agent's own dependency footprint must stay minimal and be tested
  against a range of framework versions.
- Every trace records the interpreter path, the framework versions and the
  environment identity.

## Revisit when

- A supported framework requires an agent dependency that conflicts with
  common target environments.
