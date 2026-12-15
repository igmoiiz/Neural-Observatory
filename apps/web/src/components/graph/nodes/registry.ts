import type { NodeTypes } from "@xyflow/react";
import {
  ActivationNode,
  AttentionNode,
  ContainerNode,
  ConvNode,
  CustomOperationNode,
  EmbeddingNode,
  ExpertNode,
  InputNode,
  LinearNode,
  NormalizationNode,
  OperationNode,
  OutputNode,
  ResidualNode,
  RouterNode,
  TransformerBlockNode,
} from "./CategoryNodes";

export const nodeTypes = {
  // Not "input"/"output": React Flow draws its own box around those type names.
  modelInput: InputNode,
  modelOutput: OutputNode,
  linear: LinearNode,
  conv: ConvNode,
  attention: AttentionNode,
  transformerBlock: TransformerBlockNode,
  normalization: NormalizationNode,
  embedding: EmbeddingNode,
  activation: ActivationNode,
  residual: ResidualNode,
  router: RouterNode,
  expert: ExpertNode,
  custom: CustomOperationNode,
  operation: OperationNode,
  container: ContainerNode,
} satisfies NodeTypes;

export type NodeTypeKey = keyof typeof nodeTypes;

const BY_CATEGORY: Record<string, NodeTypeKey> = {
  Input: "modelInput",
  Output: "modelOutput",
  Linear: "linear",
  Convolution: "conv",
  Attention: "attention",
  TransformerBlock: "transformerBlock",
  Normalization: "normalization",
  Embedding: "embedding",
  Activation: "activation",
  Residual: "residual",
  Router: "router",
  Expert: "expert",
  CustomOperation: "custom",
};

/** Every category renders: unknown known-categories fall back to `operation`. */
export function nodeTypeFor(category: string, hasChildren: boolean): NodeTypeKey {
  if (hasChildren) return "container";
  if (category.startsWith("custom:")) return "custom";
  return BY_CATEGORY[category] ?? "operation";
}
