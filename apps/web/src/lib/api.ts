import type { ArchitectureGraph } from "@neural-observatory/frontend-types";
import type {
  ActivationOverlay,
  Disclosure,
  EventsPage,
  ErrorEnvelope,
  ExecutionRequest,
  GraphSummary,
  InterpreterCandidate,
  IsolationCapabilities,
  JobOut,
  Page,
  ProjectOut,
  RunOut,
  ScanOut,
  SourceFile,
} from "./api-types";

/** Same-origin prefix; next.config.ts rewrites it to the loopback API. */
export const API_PREFIX = "/api/v1";

export class ApiRequestError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly requestId?: string,
  ) {
    super(message);
    this.name = "ApiRequestError";
  }
}

function isErrorEnvelope(body: unknown): body is ErrorEnvelope {
  if (typeof body !== "object" || body === null || !("error" in body)) return false;
  const error = (body as { error: unknown }).error;
  return (
    typeof error === "object" &&
    error !== null &&
    typeof (error as { code?: unknown }).code === "string" &&
    typeof (error as { message?: unknown }).message === "string"
  );
}

export async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_PREFIX}${path}`, {
      ...init,
      headers: { Accept: "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiRequestError(0, "network_error", "Could not reach the web server.");
  }
  const text = await response.text();
  let body: unknown = undefined;
  try {
    body = text ? JSON.parse(text) : undefined;
  } catch {
    // Not JSON: typically the dev proxy reporting that the API is down.
  }
  if (response.ok) {
    if (body === undefined) {
      throw new ApiRequestError(response.status, "invalid_response", "The API returned no JSON.");
    }
    return body as T;
  }
  if (isErrorEnvelope(body)) {
    const { code, message, request_id } = body.error;
    throw new ApiRequestError(response.status, code, message, request_id);
  }
  throw new ApiRequestError(
    response.status,
    "api_unavailable",
    `The API did not return a usable response (HTTP ${response.status}). ` +
      "Check that it is running on 127.0.0.1:8765.",
  );
}

function post<T>(path: string, body?: unknown): Promise<T> {
  if (body === undefined) return fetchJson<T>(path, { method: "POST" });
  return fetchJson<T>(path, {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  });
}

const id = encodeURIComponent;

function pageQuery(cursor: string | null | undefined): string {
  return cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
}

export const api = {
  listProjects: (cursor?: string | null) =>
    fetchJson<Page<ProjectOut>>(`/projects${pageQuery(cursor)}`),
  getProject: (projectId: string) =>
    fetchJson<ProjectOut>(`/projects/${encodeURIComponent(projectId)}`),
  listGraphs: (projectId: string, cursor?: string | null) =>
    fetchJson<Page<GraphSummary>>(
      `/projects/${encodeURIComponent(projectId)}/graphs${pageQuery(cursor)}`,
    ),
  getGraph: (recordId: string) =>
    fetchJson<ArchitectureGraph>(`/graphs/${encodeURIComponent(recordId)}`),
  getSource: (recordId: string, path: string) =>
    fetchJson<SourceFile>(`/graphs/${id(recordId)}/source?path=${id(path)}`),

  createProject: (name: string, rootPath: string) => post<ProjectOut>("/projects", { name, root_path: rootPath }),
  startScan: (projectId: string) => post<JobOut>(`/projects/${id(projectId)}/scan`),
  getScan: (projectId: string) => fetchJson<ScanOut>(`/projects/${id(projectId)}/scan`),
  listInterpreters: (projectId: string) =>
    fetchJson<InterpreterCandidate[]>(`/projects/${id(projectId)}/interpreters`),
  getCapabilities: () => fetchJson<IsolationCapabilities>("/runtime/capabilities"),
  previewApproval: (projectId: string, request: ExecutionRequest) =>
    post<Disclosure>(`/projects/${id(projectId)}/approvals/preview`, request),
  /** Refused by the API unless what would run still matches `shownHash`. */
  approve: (projectId: string, request: ExecutionRequest, shownHash: string) =>
    post<{ id: string }>(`/projects/${id(projectId)}/approvals?expected_hash=${id(shownHash)}`, request),
  createRun: (approvalId: string) => post<RunOut>("/runs", { approval_id: approvalId }),
  startRun: (runId: string) => post<RunOut>(`/runs/${id(runId)}/start`),
  stopRun: (runId: string) => post<RunOut>(`/runs/${id(runId)}/stop`),
  getRun: (runId: string) => fetchJson<RunOut>(`/runs/${id(runId)}`),
  getAttention: (runId: string) => fetchJson<unknown>(`/runs/${id(runId)}/attention`),
  getTokens: (runId: string) => fetchJson<{ labels: Record<string, string>; source: string | null }>(`/runs/${id(runId)}/tokens`),
  listRuns: (projectId: string) => fetchJson<RunOut[]>(`/projects/${id(projectId)}/runs`),
  getEvents: (runId: string, after: number, type: string) =>
    fetchJson<EventsPage>(`/runs/${id(runId)}/events?after=${after}&limit=2000&type=${id(type)}`),
  getOverlay: (runId: string, graphRecordId: string) =>
    fetchJson<ActivationOverlay>(`/runs/${id(runId)}/activations?graph=${id(graphRecordId)}`),
};
