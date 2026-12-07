/* eslint-disable */
/**
 * GENERATED from packages/no-ir/schema/no-ir-0.1.0.schema.json
 * by json-schema-to-typescript (pinned in package.json). Do not edit by hand:
 * run `npm run generate -w @neural-observatory/frontend-types`.
 *
 * Fields with a schema default are optional here because the schema is exported
 * in validation mode. Cross-field validators exist only in Python (ADR 0004).
 */

export type JsonValue = unknown;
export type EdgeType = "data" | "residual" | "control" | "parameter";
export type EvidenceKind =
  "static" | "structural" | "traced" | "runtime" | "inferred" | "user_defined";
export type GraphLevel = "application" | "pipeline" | "model" | "block" | "operation" | "tensor";
export type LimitationCode =
  | "dynamic_control_flow"
  | "unsupported_operation"
  | "missing_source_mapping"
  | "missing_shape"
  | "capture_truncated"
  | "resource_limit"
  | "adapter_error"
  | "other";
export type LimitationTarget = "graph" | "node" | "edge";
export type NodeKind = "module" | "op" | "synthetic" | "component";

export interface ArchitectureGraph {
  edges?: ArchitectureEdge[];
  framework: string;
  framework_version?: string | null;
  id: string;
  is_complete?: boolean;
  level: GraphLevel;
  limitations?: Limitation[];
  metadata?: {
    [k: string]: JsonValue | undefined;
  };
  model_id: string;
  nodes?: ArchitectureNode[];
  project_id: string;
  schema_version?: string;
}
export interface ArchitectureEdge {
  attributes?: {
    [k: string]: JsonValue | undefined;
  };
  edge_type?: EdgeType;
  id: string;
  /**
   * @minItems 1
   */
  provenance: [Provenance, ...Provenance[]];
  source: string;
  source_slot?: number | null;
  target: string;
  target_slot?: number | null;
  tensor?: TensorSpec | null;
}
/**
 * One piece of evidence supporting a node or edge.
 */
export interface Provenance {
  adapter: string;
  adapter_version: string;
  captured_at: string;
  detail?: string | null;
  kind: EvidenceKind;
  method: string;
  source?: SourceRef | null;
}
/**
 * A location inside the project, as a relative POSIX path.
 */
export interface SourceRef {
  column?: number | null;
  line_end?: number | null;
  line_start?: number | null;
  path: string;
}
export interface TensorSpec {
  dtype?: string | null;
  name?: string | null;
  shape?: (number | string | null)[] | null;
}
export interface Limitation {
  code: LimitationCode;
  message: string;
  target_id?: string | null;
  target_kind?: LimitationTarget;
}
export interface ArchitectureNode {
  attributes?: {
    [k: string]: JsonValue | undefined;
  };
  category: string;
  confidence?: number | null;
  id: string;
  id_stable: boolean;
  inputs?: TensorSpec[];
  kind: NodeKind;
  name: string;
  operation: string;
  outputs?: TensorSpec[];
  parameters?: ParameterSpec[];
  parent_id?: string | null;
  /**
   * @minItems 1
   */
  provenance: [Provenance, ...Provenance[]];
  qualified_path?: string | null;
  subgraph_ref?: string | null;
}
export interface ParameterSpec {
  count?: number | null;
  dtype?: string | null;
  name: string;
  shape: (number | string | null)[];
  trainable?: boolean | null;
}

export const NO_IR_SCHEMA_VERSION = "0.1.0";
