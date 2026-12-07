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
