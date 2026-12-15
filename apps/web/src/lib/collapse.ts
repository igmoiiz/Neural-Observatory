import { childrenByParent, type Edge, type Graph, type Node } from "./graph";

// Collapsing is purely a view: the NO-IR graph is never changed. An edge whose
// end is hidden is drawn to the nearest visible ancestor, and several recorded
// edges that end up between the same two boxes are drawn as one group that still
// lists every member.

/** Graphs up to this size open fully expanded. */
const SMALL_GRAPH = 30;
/** Automatic expansion stops before showing more nodes than this. */
const INITIAL_LIMIT = 40;

export interface VisibleEdge {
  /** The recorded edge's own ID, or `group:…` when several are drawn as one. */
  id: string;
  source: string;
  target: string;
  edge_type: Edge["edge_type"];
  members: Edge[];
}

export interface VisibleGraph {
  nodes: Node[];
  edges: VisibleEdge[];
}

/** Every node that has children. */
export function expandableIds(graph: Graph): Set<string> {
  return new Set([...childrenByParent(graph.nodes).keys()].filter((id) => id !== null));
}

export function initialExpansion(graph: Graph): Set<string> {
  if (graph.nodes.length <= SMALL_GRAPH) return expandableIds(graph);
  const byParent = childrenByParent(graph.nodes);
  const expanded = new Set<string>();
  let shown = byParent.get(null)?.length ?? 0;
  // Open the top level, then plain containers (e.g. a ModuleList of blocks),
  // breadth first, so the first view is the model's outline.
  const queue = [...(byParent.get(null) ?? [])];
  for (let node = queue.shift(); node; node = queue.shift()) {
    const children = byParent.get(node.id) ?? [];
    const topLevel = !node.parent_id;
    if (children.length === 0 || (!topLevel && node.category !== "Container")) continue;
    if (!topLevel && shown + children.length > INITIAL_LIMIT) continue;
    expanded.add(node.id);
    shown += children.length;
    queue.push(...children);
  }
  return expanded;
}

/** Ancestors of a node, nearest first. */
export function ancestors(graph: Graph, id: string): string[] {
  const parents = new Map(graph.nodes.map((n) => [n.id, n.parent_id ?? null]));
  const out: string[] = [];
  for (let p = parents.get(id) ?? null; p && !out.includes(p); p = parents.get(p) ?? null) out.push(p);
  return out;
}

export function visibleGraph(graph: Graph, expanded: ReadonlySet<string>): VisibleGraph {
  const byParent = childrenByParent(graph.nodes);
  const nodes: Node[] = [];
  const shownAs = new Map<string, string>();
  const visit = (parent: string | null, hiddenIn: string | null) => {
    for (const node of byParent.get(parent) ?? []) {
      if (hiddenIn === null) nodes.push(node);
      shownAs.set(node.id, hiddenIn ?? node.id);
      visit(node.id, hiddenIn ?? (expanded.has(node.id) ? null : node.id));
    }
  };
  visit(null, null);

  const groups = new Map<string, VisibleEdge>();
  for (const edge of graph.edges) {
    const source = shownAs.get(edge.source) ?? edge.source;
    const target = shownAs.get(edge.target) ?? edge.target;
    // Entirely inside one collapsed box.
    if (source === target && edge.source !== edge.target) continue;
    const lifted = source !== edge.source || target !== edge.target;
    const key = lifted ? `${source}|${target}|${edge.edge_type}` : edge.id;
    const group = groups.get(key);
    if (group) group.members.push(edge);
    else groups.set(key, { id: edge.id, source, target, edge_type: edge.edge_type, members: [edge] });
  }
  const edges = [...groups].map(([key, g]) => (g.members.length > 1 ? { ...g, id: `group:${key}` } : g));
  return { nodes, edges };
}

export function descendantCount(graph: Graph): Map<string, number> {
  const byParent = childrenByParent(graph.nodes);
  const counts = new Map<string, number>();
  const count = (id: string): number => {
    const total = (byParent.get(id) ?? []).reduce((sum, child) => sum + 1 + count(child.id), 0);
    counts.set(id, total);
    return total;
  };
  for (const node of byParent.get(null) ?? []) count(node.id);
  return counts;
}

/** A bare index such as `0` says nothing on its own; show `blocks.0` instead. */
export function displayName(node: Pick<Node, "name" | "qualified_path">): string {
  if (!/^\d+$/.test(node.name) || !node.qualified_path) return node.name;
  return node.qualified_path.split(".").slice(-2).join(".");
}
