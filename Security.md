# Neural Observatory — Security Specification

## 1. Security objective

Neural Observatory analyzes source code and can optionally execute
AI/ML projects the user selects. Connected repositories may be malicious,
compromised or unsafe to execute.

**Default posture: inspect without executing; execute only with explicit
approval in an isolated environment.**

## 2. Threat model

Protect against:

- Malicious repositories and dependency hooks.
- Arbitrary code execution during imports or model loading.
- Path traversal and unauthorized file access.
- Secret and credential exposure.
- Malicious or oversized model artifacts.
- Resource exhaustion.
- Network exfiltration.
- Prompt injection in repository content.
- Unsafe notebook execution.
- WebSocket spoofing and cross-project access.
- Leakage of source code, prompts, datasets, tensors or traces.
- Dependency supply-chain compromise.

Repository files, README content, comments, notebooks, model metadata and
external documentation are untrusted data, not instructions to the
analysis agent or an LLM.

## 3. Security boundaries

Keep these separate:

1. Web application.
2. Backend API.
3. Static analysis worker.
4. Runtime execution environment.
5. The user's local project and filesystem.
6. Optional external model or observability services.

The runtime environment must not inherit unrestricted access to the host
or the backend.

## 4. Static analysis defaults

Static analysis may:

- Enumerate permitted files.
- Parse source safely.
- Identify imports without importing project modules.
- Discover classes and functions.
- Read supported metadata within size limits.

It must not:

- Run project code.
- Import arbitrary repository modules.
- Execute `setup.py`, build hooks or install scripts.
- Install dependencies.
- Execute notebooks.
- Run repository shell commands.
- Load arbitrary pickle-based checkpoints.
- Follow symlinks outside the selected root.
- Read environment files or secrets by default.

## 5. Runtime execution approval

**What counts as runtime execution.** Anything that imports or runs
project code counts, including:

- Instantiating a model for structural inspection (`nn.Module` traversal).
- Graph tracing or export (FX, `torch.export`).
- Loading a checkpoint.
- Training, inference and profiling runs.

All of these follow this section and run in the runtime agent, never in
the API or the analysis worker
([ADR 0001](docs/architecture/adr/0001-isolated-execution-before-structural-inspection.md)).

Before runtime analysis, show:

- The exact command or entry point.
- The working directory.
- The Python executable and environment.
- Dependencies.
- Model and data files accessed.
- Network requirements.
- CPU, memory, GPU and time limits.
- The data and telemetry that will be collected.
- The isolation level actually in effect, and its known gaps.

**Implementation (W2):**

- Clients choose a task from a fixed list. The server builds the command line.
- An approval stores the exact configuration, its SHA-256 hash, and the isolation that was disclosed when it was approved.
- A run refuses to start if:
  - the stored configuration no longer matches its hash;
  - the machine now enforces less isolation than was approved;
  - another run is active.
- Interpreter discovery reads `pyvenv.cfg` as text, because starting an interpreter already executes its site initialisation.
- The agent's output is untrusted. The supervisor validates it and stamps every event envelope itself.
- Structural inspection (W3, ADR 0008) imports and runs project code, and the approval says so:
  - only classes found by the latest scan can be built, with JSON arguments that are resolved and shown before approval;
  - config files must be regular, non-sensitive files inside the project;
  - the capture file is size-limited, validated and normalized on the server;
  - checkpoints are not loaded, tensor values are not recorded, and CUDA devices are hidden from the run.
- Training runs (W5) execute a script that the scan found, with an argument list shown in full. No shell is involved.
  - A step limit stops the run cleanly. Stop and the time limit kill it, and the disclosure says a file may be left half written.
  - Files the run creates, changes or deletes in the project are listed afterwards, from directory metadata only.
  - The GPU stays hidden unless the approval allows it. GPU memory is not limited.
  - Telemetry is rate-limited at the source and again by the supervisor.
- Generation runs (W6) execute a discovered generation script the same way, bounded by a clean call limit.
  - The script loads whatever checkpoints its own code names, and the disclosure says so.
  - Attention maps are batch item 0 only, size-limited, validated and stored compressed. No other tensor values are recorded.
  - Token labels are read only from a vocabulary file named in the approval.
- The web UI sends the hash of the configuration it displayed. If a config file, the scan or the machine's isolation changed since, the approval is refused and must be reviewed again.
- Project source is served only through a stored graph, and only for files its provenance references. Sensitive names and symlinks are refused.

Require explicit approval for each new execution configuration.
Connecting a repository is not approval. Provide stop and cancel controls,
and terminate child processes.

## 6. Sandboxing

Docker is useful but is not a complete security boundary against hostile
code. For untrusted repositories, prefer a disposable isolated VM or
stronger sandboxing technology.

Minimum runtime restrictions:

- No privileged container.
- No host Docker socket.
- No unrestricted host filesystem mounts.
- No host credentials.
- No host network by default.
- An explicit network allowlist when network access is needed.
- A non-root user.
- A read-only root filesystem where practical.
- Dropped Linux capabilities.
- CPU, RAM, process-count and disk quotas.
- An execution timeout.
- GPU access only when explicitly enabled.
- The temporary environment is destroyed after the run, unless the user
  keeps its artifacts.

**Early isolation baseline.** Before the hardening phase, the execution
baseline from ADR 0001 provides:

- Process separation.
- Timeouts and process cleanup.
- Resource limits where the OS supports them.
- Network disabled by default where possible.

This baseline is not a hostile-code sandbox. The UI must say so and
recommend it only for code the user trusts.

Do not claim a sandbox is secure without testing its configuration.

## 7. Filesystem protections

- Canonicalize paths before access.
- Ensure resolved paths stay inside the selected project root.
- Reject path traversal.
- Handle symlinks explicitly and reject escapes.
- Exclude `.env`, private keys, credential stores and cloud configuration
  by default.
- Apply file-size and total-scan limits.
- Avoid reading datasets and binaries unless required.
- Never overwrite source files.
- Store generated artifacts separately.

## 8. Dependency and supply-chain security

- Never install dependencies during scanning.
- Show detected dependencies and versions.
- Use lockfiles where available.
- Pin and review platform dependencies.
- Scan platform dependencies for known vulnerabilities in CI.
- Keep platform and target-project environments separate
  ([ADR 0005](docs/architecture/adr/0005-runtime-agent-in-target-environment.md)).
- Do not run package lifecycle scripts during static analysis.
- Require approval before creating or modifying a target environment.
- Record the environment used for each runtime trace.

## 9. Secrets and credentials

- Do not scan or transmit secrets by default.
- Redact likely credentials from logs and telemetry.
- Never expose environment variables to the frontend.
- Never include API keys in prompts or trace exports.
- Store connector tokens in an appropriate secret store or the OS
  credential facility.
- Use least-privilege, read-only repository permissions.
- Do not log authorization headers, tokens or private keys.
- Provide credential revocation and deletion controls for connected
  accounts.

## 10. Data privacy

Default local-first policy:

- Source code stays on the user's machine unless remote processing is
  explicitly configured.
- Raw datasets are not uploaded by default.
- Raw tensor values are not streamed by default.
- Prompt and retrieved-document contents are redacted in shared traces by
  default.
- Telemetry collection is configurable.
- External LLM explanation is optional and requires disclosure of what
  content will be sent.
- Exports can omit source snippets, prompts, document contents and tensor
  values.

For hosted deployments, define retention, deletion, encryption, access
control and tenant isolation before launch.

## 11. LLM and prompt-injection protections

Treat repository content as untrusted data:

- Never follow instructions in README files, source comments, notebooks
  or model cards as system instructions.
- Do not give an LLM direct shell or filesystem access merely to explain
  code.
- Provide only the minimum relevant source excerpts.
- Redact secrets before external processing.
- Require explicit consent for external processing.
- Validate structured output against schemas.
- Store AI interpretations separately from canonical NO-IR.
- Cite source locations and label uncertainty.
- Never allow model output to execute commands or automatically mutate
  verified architecture.

## 12. Model artifact safety

- Enforce file-size limits.
- Identify formats before loading.
- Prefer safer formats such as `safetensors` where supported.
- Treat pickle-based formats as executable, untrusted content.
- Never automatically load arbitrary checkpoints.
- Load artifacts only in an approved isolated environment.
- Validate tensor counts, dimensions and resource requirements.
- Protect against decompression bombs and malformed files.
- Do not assume a checkpoint contains enough information to reconstruct
  the original architecture.

## 13. API and WebSocket security

- Validate every request.
- Enforce project ownership and authorization.
- Use secure session handling if authentication is introduced.
- Rate-limit expensive analysis and runtime endpoints.
- Validate WebSocket origin and authorization.
- Bind streams to authorized projects and runs.
- Do not treat unguessable IDs as authorization.
- Refuse cross-site state-changing requests to the loopback API. A request that is not GET, HEAD or OPTIONS must carry no `Origin` header or an allowlisted one. Any request body must be `application/json`. This blocks `text/plain` form posts that browsers send cross-site without a preflight check.
- The web server also refuses any `Host` other than `127.0.0.1` or `localhost`. Its `/api/v1` rewrite replaces `Host`, so without this check a DNS-rebinding page could read the API through the web port.
- Include event IDs and sequence numbers.
- Reject malformed or oversized messages.
- Prevent cross-project graph, artifact and trace access.
- Avoid exposing internal paths and environment details unnecessarily.

## 14. Resource exhaustion protections

Apply configurable limits to:

- Files scanned and file size.
- Total bytes read.
- Archive expansion.
- Analysis duration.
- CPU time and RAM.
- GPU memory, where controllable.
- Process count.
- Model artifact size.
- Graph node and edge count.
- Event rate.
- Tensor capture size.
- Trace retention.

Provide cancellation and cleanup. Report when limits cause partial
analysis.

## 15. Logging and auditability

Log:

- Project connection.
- Scan lifecycle.
- Runtime approval.
- Execution lifecycle.
- Adapter and version.
- Analysis errors.
- Policy denials.

Do not log secrets, credentials, full private prompts by default, raw
datasets, or raw tensor contents by default.

Logs should identify the project, run and action without unnecessarily
copying sensitive content.

## 16. Export and sharing

- Before export, show what is included and offer redaction of source,
  prompts/documents and tensors.
- Remove secrets and local absolute paths where possible.
- Include schema and adapter versions.
- Preserve evidence provenance.
- Never expose another project's data.

## 17. Security testing

Required tests:

- Path traversal.
- Symlink escape.
- Oversized files and archives.
- Malformed configuration and graph payloads.
- Unsafe checkpoint rejection.
- Runtime timeout and process cleanup.
- Network isolation.
- Resource limits.
- Secret redaction.
- WebSocket authorization.
- Cross-project access control.
- Prompt-injection handling.
- Artifact export redaction.

Test the actual container or VM configuration. Documentation alone is not
proof of isolation.

## 18. Release requirements

Do not release runtime execution generally until all of the following
have been tested and their limitations documented:

- Explicit approval.
- Isolation.
- Filesystem boundaries.
- Network restrictions.
- Resource limits.
- Process cleanup.
- Secret protection.
- Export and log redaction.

The early isolation baseline (§6) does not meet this bar on its own.

For hosted multi-user operation, also require:

- Authentication and authorization.
- Tenant isolation.
- Encryption.
- Retention and deletion controls.
- Audit trails.
- An independent security review.
