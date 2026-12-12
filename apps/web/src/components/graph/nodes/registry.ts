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
  input: InputNode,
  output: OutputNode,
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
  Input: "input",
  Output: "output",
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
