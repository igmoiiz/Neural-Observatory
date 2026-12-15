import type { Node as FlowNodeBase } from "@xyflow/react";
import type { Node } from "@/lib/graph";

export interface NoNodeData extends Record<string, unknown> {
  node: Node;
  limitationCount: number;
  childCount: number;
  /** Nodes inside this one at any depth. */
  insideCount: number;
  expanded: boolean;
}

export type FlowNode = FlowNodeBase<NoNodeData>;
