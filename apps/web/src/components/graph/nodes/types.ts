import type { Node as FlowNodeBase } from "@xyflow/react";
import type { Node } from "@/lib/graph";

export interface NoNodeData extends Record<string, unknown> {
  node: Node;
  limitationCount: number;
  childCount: number;
}

export type FlowNode = FlowNodeBase<NoNodeData>;
