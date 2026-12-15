import ELK, { type ElkExtendedEdge, type ElkNode } from "elkjs/lib/elk.bundled.js";
import { childrenByParent, type Node } from "./graph";

// Fixed leaf size so layout does not depend on DOM measurement.
export const LEAF_WIDTH = 264;
export const LEAF_HEIGHT = 112;
const CONTAINER_PADDING = "[top=56,left=20,bottom=20,right=20]";

export interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** Just what layout needs; satisfied by a full graph and by a collapsed view of one. */
export interface LayoutInput {
  nodes: Node[];
  edges: { id: string; source: string; target: string }[];
}

export interface LayoutResult {
  /** Positions are relative to the parent container, as React Flow expects. */
  boxes: Map<string, Box>;
  /** "elk" normally; "fallback" if ELK failed and a plain column layout was used. */
  engine: "elk" | "fallback";
  error?: string;
}

const elk = new ELK();

function buildElk(graph: LayoutInput): ElkNode {
  const byParent = childrenByParent(graph.nodes);
  const toElk = (parent: string | null): ElkNode[] =>
    (byParent.get(parent) ?? []).map((node) => {
      const children = toElk(node.id);
      if (children.length === 0) return { id: node.id, width: LEAF_WIDTH, height: LEAF_HEIGHT };
      return {
        id: node.id,
        children,
        layoutOptions: { "elk.padding": CONTAINER_PADDING },
      };
    });
  const edges: ElkExtendedEdge[] = graph.edges.map((e) => ({
    id: e.id,
    sources: [e.source],
    targets: [e.target],
  }));
  return {
    id: "__root__",
    layoutOptions: {
      "elk.algorithm": "layered",
      "elk.direction": "DOWN",
      "elk.hierarchyHandling": "INCLUDE_CHILDREN",
      "elk.layered.spacing.nodeNodeBetweenLayers": "56",
      "elk.spacing.nodeNode": "40",
      "elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX",
    },
    children: toElk(null),
    edges,
  };
}

function collect(nodes: ElkNode[] | undefined, out: Map<string, Box>): void {
  for (const n of nodes ?? []) {
    out.set(n.id, { x: n.x ?? 0, y: n.y ?? 0, width: n.width ?? LEAF_WIDTH, height: n.height ?? LEAF_HEIGHT });
    collect(n.children, out);
  }
}

/** Plain nested column layout, used only when ELK throws. */
function fallbackLayout(graph: LayoutInput): Map<string, Box> {
  const byParent = childrenByParent(graph.nodes);
  const boxes = new Map<string, Box>();
  const place = (parent: string | null, top: number, left: number): { width: number; height: number } => {
    let y = top;
    let width = LEAF_WIDTH;
    for (const node of byParent.get(parent) ?? []) {
      const kids = byParent.get(node.id);
      let size = { width: LEAF_WIDTH, height: LEAF_HEIGHT };
      if (kids?.length) {
        const inner = place(node.id, 56, 20);
        size = { width: inner.width + 40, height: inner.height + 20 };
      }
      boxes.set(node.id, { x: left, y, ...size });
      y += size.height + 32;
      width = Math.max(width, size.width);
    }
    return { width, height: y - top };
  };
  place(null, 0, 0);
  return boxes;
}

export async function layoutGraph(graph: LayoutInput): Promise<LayoutResult> {
  try {
    const result = await elk.layout(buildElk(graph));
    const boxes = new Map<string, Box>();
    collect(result.children, boxes);
    return { boxes, engine: "elk" };
  } catch (err) {
    return {
      boxes: fallbackLayout(graph),
      engine: "fallback",
      error: err instanceof Error ? err.message : String(err),
    };
  }
}
