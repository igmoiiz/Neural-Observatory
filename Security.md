# Neural Observatory --- Security Specification

## 1. Security objective

Neural Observatory analyzes source code and may optionally execute
user-selected AI/ML projects. Connected repositories may be malicious,
compromised or unsafe to execute.

**Default posture: inspect without executing; execute only with explicit
approval in an isolated environment.**

## 2. Threat model

Protect against: - Malicious repositories and dependency hooks. -
Arbitrary code execution during imports or model loading. - Path
traversal and unauthorized file access. - Secret and credential
exposure. - Malicious or oversized model artifacts. - Resource
exhaustion. - Network exfiltration. - Prompt injection in repository
content. - Unsafe notebook execution. - WebSocket spoofing and
cross-project access. - Leakage of source code, prompts, datasets,
tensors or traces. - Dependency supply-chain compromise.

Repository files, README content, comments, notebooks, model metadata
and external documentation are untrusted data, not instructions to the
analysis agent or LLM.

## 3. Security boundaries

Separate: 1. Web application. 2. Backend API. 3. Static analysis worker.
4. Runtime execution environment. 5. User's local project and
filesystem. 6. Optional external model or observability services.

The runtime environment must not inherit unrestricted host or backend
access.

## 4. Static analysis defaults

Static analysis may enumerate permitted files, parse source safely,
identify imports without importing project modules, discover
classes/functions and read supported metadata within size limits.

It must not: - Run project code. - Import arbitrary repository
modules. - Execute `setup.py`, build hooks or install scripts. - Install
dependencies. - Execute notebooks. - Run repository shell commands. -
Load arbitrary pickle-based checkpoints. - Follow symlinks outside the
selected root. - Read environment files or secrets by default.

## 5. Runtime execution approval

Before runtime analysis, show: - Exact command or entry point. - Working
directory. - Python executable and environment. - Dependencies. - Model
and data files accessed. - Network requirements. - CPU, memory, GPU and
time limits. - Data and telemetry collected.

Require explicit approval for each new execution configuration.
Connecting a repository is not approval. Provide stop/cancel controls
and terminate child processes.

## 6. Sandboxing

Docker is useful but is not a complete security boundary against hostile
code. For untrusted repositories, prefer a disposable isolated VM or
stronger sandboxing technology.

Minimum runtime restrictions: - No privileged container. - No host
Docker socket. - No unrestricted host filesystem mounts. - No host
credentials. - No host network by default. - Explicit network allowlist
when needed. - Non-root user. - Read-only root filesystem where
practical. - Dropped Linux capabilities. - CPU, RAM, process-count and
disk quotas. - Execution timeout. - GPU access only when explicitly
enabled. - Temporary environment destroyed after the run unless
artifacts are retained by the user.

Do not claim a sandbox is secure without testing its configuration.

## 7. Filesystem protections

-   Canonicalize paths before access.
-   Ensure resolved paths remain inside the selected project root.
-   Reject path traversal.
-   Handle symlinks explicitly and reject escapes.
-   Exclude `.env`, private keys, credential stores and cloud
    configuration by default.
-   Apply file-size and total-scan limits.
-   Avoid reading datasets and binaries unless required.
-   Never overwrite source files.
-   Store generated artifacts separately.

## 8. Dependency and supply-chain security

-   Never install dependencies during scanning.
-   Show detected dependencies and versions.
-   Use lockfiles where available.
-   Pin and review platform dependencies.
-   Scan platform dependencies for known vulnerabilities in CI.
-   Separate platform and target-project environments.
-   Do not run package lifecycle scripts during static analysis.
-   Require approval before creating or modifying a target environment.
-   Record the environment used for each runtime trace.

## 9. Secrets and credentials

-   Do not scan or transmit secrets by default.
-   Redact likely credentials from logs and telemetry.
-   Never expose environment variables to the frontend.
-   Never include API keys in prompts or trace exports.
-   Store connector tokens in an appropriate secret store or OS
    credential facility.
-   Use least-privilege, read-only repository permissions.
-   Do not log authorization headers, tokens or private keys.
-   Provide credential revocation/deletion controls for connected
    accounts.

## 10. Data privacy

Default local-first policy: - Source code remains on the user's machine
unless remote processing is explicitly configured. - Raw datasets are
not uploaded by default. - Raw tensor values are not streamed by
default. - Prompt and retrieved-document contents are redacted in shared
traces by default. - Telemetry collection is configurable. - External
LLM explanation is optional and requires disclosure of what content will
be sent. - Exports can omit source snippets, prompts, document contents
and tensor values.

For hosted deployments, define retention, deletion, encryption, access
control and tenant isolation before launch.

## 11. LLM and prompt-injection protections

Treat repository content as untrusted data: - Never follow instructions
in README files, source comments, notebooks or model cards as system
instructions. - Do not give an LLM direct shell or filesystem access
merely to explain code. - Provide only the minimum relevant source
excerpts. - Redact secrets before external processing. - Require
explicit consent for external processing. - Validate structured output
against schemas. - Store AI interpretations separately from canonical
NO-IR. - Cite source locations and label uncertainty. - Never allow
model output to execute commands or mutate verified architecture
automatically.

## 12. Model artifact safety

-   Enforce file-size limits.
-   Identify formats before loading.
-   Prefer safer formats such as `safetensors` where supported.
-   Treat pickle-based formats as executable/untrusted content.
-   Never automatically load arbitrary checkpoints.
-   Load artifacts only in an approved isolated environment.
-   Validate tensor counts, dimensions and resource requirements.
-   Protect against decompression bombs and malformed files.
-   Do not assume a checkpoint contains enough information to
    reconstruct the original architecture.

## 13. API and WebSocket security

-   Validate every request.
-   Enforce project ownership and authorization.
-   Use secure session handling if authentication is introduced.
-   Rate-limit expensive analysis and runtime endpoints.
-   Validate WebSocket origin and authorization.
-   Bind streams to authorized projects and runs.
-   Do not treat unguessable IDs as authorization.
-   Include event IDs and sequence numbers.
-   Reject malformed or oversized messages.
-   Prevent cross-project graph, artifact and trace access.
-   Avoid exposing internal paths and environment details unnecessarily.

## 14. Resource exhaustion protections

Apply configurable limits to: - Files scanned and file size. - Total
bytes read. - Archive expansion. - Analysis duration. - CPU time and
RAM. - GPU memory where controllable. - Process count. - Model artifact
size. - Graph node and edge count. - Event rate. - Tensor capture
size. - Trace retention.

Provide cancellation and cleanup. Report when limits cause partial
analysis.

## 15. Logging and auditability

Log project connection, scan lifecycle, runtime approval, execution
lifecycle, adapter/version, analysis errors and policy denials.

Do not log secrets, credentials, full private prompts by default, raw
datasets or raw tensor contents by default.

Logs should identify project/run and action without unnecessarily
copying sensitive content.

## 16. Export and sharing

Before export, show included content and offer source, prompt/document
and tensor redaction. Remove secrets and local absolute paths where
possible. Include schema and adapter versions. Preserve evidence
provenance. Never expose another project's data.

## 17. Security testing

Required tests: - Path traversal. - Symlink escape. - Oversized files
and archives. - Malformed configuration and graph payloads. - Unsafe
checkpoint rejection. - Runtime timeout and process cleanup. - Network
isolation. - Resource limits. - Secret redaction. - WebSocket
authorization. - Cross-project access control. - Prompt-injection
handling. - Artifact export redaction.

Test the actual container/VM configuration. Documentation alone is not
proof of isolation.

## 18. Release requirements

Do not release runtime execution generally until explicit approval,
isolation, filesystem boundaries, network restrictions, resource limits,
process cleanup, secret protection and export/log redaction have been
tested and limitations documented.

For hosted multi-user operation, additionally require authentication,
authorization, tenant isolation, encryption, retention/deletion
controls, audit trails and an independent security review.
