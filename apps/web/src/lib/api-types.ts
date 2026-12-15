// Response shapes of services/api that are not part of the NO-IR JSON Schema.
// Hand-written to match observatory_api.routes.projects and .pagination;
// they are not generated (see README "Known limitations").

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
}

export interface ProjectOut {
  id: string;
  name: string;
  root_path: string;
  created_at: string;
}

/** Summary of a stored graph. `id` is the storage record ID used by GET /graphs/{id}. */
export interface GraphSummary {
  id: string;
  graph_id: string;
  model_id: string;
  schema_version: string;
  level: string;
  is_complete: boolean;
  node_count: number;
  edge_count: number;
  created_at: string;
}

export interface ErrorEnvelope {
  error: { code: string; message: string; details?: unknown; request_id?: string };
}

// ---------------------------------------------------------------- scan and runs
// Match observatory_api.routes.scans, .runtime and observatory_scanner.report.

export interface JobOut {
  id: string;
  status: "queued" | "running" | "succeeded" | "failed";
  finished_at: string | null;
  error_code: string | null;
  error_message: string | null;
}

export interface SourceLocation {
  path: string;
  line_start?: number | null;
  line_end?: number | null;
}

export interface Discovery {
  kind: string;
  name: string;
  source: SourceLocation;
  classification: string;
  details: Record<string, unknown>;
}

export interface DiscoveryReport {
  scanned_at: string;
  executed_code: boolean;
  summary: { file_count: number; truncated: boolean };
  frameworks: { framework: string; adapter: string | null; declared_version: string | null }[];
  discoveries: Discovery[];
  notes: string[];
}

export interface ScanOut {
  job: JobOut;
  report: DiscoveryReport | null;
}

export interface InterpreterCandidate {
  path: string;
  venv_dir: string;
  version: string | null;
}

export interface IsolationCapabilities {
  network_block: "enforced" | "not_enforced";
}

export interface ExecutionRequest {
  task: "structural_inspection";
  interpreter: string;
  network: "blocked" | "unrestricted";
  inspection: {
    source_path: string;
    class_name: string;
    arguments: Record<string, unknown>;
    inputs: { shape: number[]; dtype: string }[];
    device: "meta" | "cpu";
  };
}

/** What Security.md §5 requires the user to see before approving. */
export interface Disclosure {
  config: {
    interpreter: string;
    working_dir: string;
    recipe: { module: string; class_name: string; arguments: unknown; inputs: unknown; device: string } | null;
  };
  config_hash: string;
  task_description: string;
  command_line: string;
  environment_variables: string[];
  files_accessed: string;
  network: string;
  limits: Record<string, string>;
  telemetry_collected: string;
  warnings: string[];
}

export interface RunOut {
  id: string;
  status: "created" | "starting" | "running" | "succeeded" | "failed" | "cancelled" | "timeout";
  error_code: string | null;
  error_message: string | null;
  stderr_tail: string | null;
  graph_record_id: string | null;
}

export interface SourceFile {
  path: string;
  text: string;
  modified_at: string;
  changed_since_capture: boolean;
}
