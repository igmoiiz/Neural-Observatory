import type {
  ArchitectureEdge,
  ArchitectureGraph,
  ArchitectureNode,
  EvidenceKind,
  Limitation,
  TensorSpec,
} from "@neural-observatory/frontend-types";

// The generated types make schema-defaulted fields optional (validation-mode
// schema). Fill in exactly the schema's defaults once, at the fetch boundary,
// so the UI never has to guess. Nothing else is added or inferred.

export type Node = Required<
  Pick<ArchitectureNode, "inputs" | "outputs" | "parameters" | "attributes">
> &
  Omit<ArchitectureNode, "inputs" | "outputs" | "parameters" | "attributes">;

export type Edge = Required<Pick<ArchitectureEdge, "edge_type" | "attributes">> &
  Omit<ArchitectureEdge, "edge_type" | "attributes">;

export interface Graph
  extends Omit<ArchitectureGraph, "nodes" | "edges" | "limitations" | "is_complete" | "metadata"> {
  nodes: Node[];
  edges: Edge[];
  limitations: Limitation[];
  /** Schema default is false: completeness is never assumed. */
  is_complete: boolean;
  metadata: Record<string, unknown>;
}

export function normalizeGraph(raw: ArchitectureGraph): Graph {
  return {
    ...raw,
    nodes: (raw.nodes ?? []).map((n) => ({
      ...n,
      inputs: n.inputs ?? [],
      outputs: n.outputs ?? [],
      parameters: n.parameters ?? [],
      attributes: n.attributes ?? {},
    })),
    edges: (raw.edges ?? []).map((e) => ({
      ...e,
      edge_type: e.edge_type ?? "data",
      attributes: e.attributes ?? {},
    })),
    limitations: (raw.limitations ?? []).map((l) => ({ ...l, target_kind: l.target_kind ?? "graph" })),
    is_complete: raw.is_complete === true,
    metadata: raw.metadata ?? {},
  };
}

export function limitationsFor(graph: Graph, kind: "node" | "edge", id: string): Limitation[] {
  return graph.limitations.filter((l) => l.target_kind === kind && l.target_id === id);
}

export function graphLimitations(graph: Graph): Limitation[] {
  return graph.limitations.filter((l) => (l.target_kind ?? "graph") === "graph");
}

/** Distinct evidence kinds, in the order first recorded. */
export function evidenceKinds(node: Pick<Node, "provenance">): EvidenceKind[] {
  return [...new Set(node.provenance.map((p) => p.kind))];
}

export function childrenByParent(nodes: Node[]): Map<string | null, Node[]> {
  const ids = new Set(nodes.map((n) => n.id));
  const map = new Map<string | null, Node[]>();
  for (const node of nodes) {
    // A dangling parent cannot pass NO-IR validation; treat it as top level defensively.
    const parent = node.parent_id && ids.has(node.parent_id) ? node.parent_id : null;
    const list = map.get(parent) ?? [];
    list.push(node);
    map.set(parent, list);
  }
  return map;
}

export type Dim = number | string | null;

export function formatDim(dim: Dim): string {
  return dim === null ? "?" : String(dim);
}

/** `null` shape means the rank itself is unknown; `?` marks one unknown dimension. */
export function formatShape(shape: Dim[] | null | undefined): string {
  if (shape === null || shape === undefined) return "rank unknown";
  return `[${shape.map(formatDim).join(", ")}]`;
}

export function formatTensor(spec: TensorSpec): string {
  const dtype = spec.dtype ?? "dtype not recorded";
  return `${formatShape(spec.shape)} ${dtype}`;
}
