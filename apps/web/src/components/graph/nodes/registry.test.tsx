import { ReactFlowProvider, type NodeProps } from "@xyflow/react";
import { render, screen } from "@testing-library/react";
import { nodeByName, partialGraph } from "../../../../test/fixtures";
import { nodeTypeFor, nodeTypes } from "./registry";
import type { FlowNode } from "./types";

// Mirrors KNOWN_NODE_CATEGORIES in packages/no-ir/src/no_ir/models.py.
const KNOWN = [
  "Input", "Output", "Linear", "Convolution", "Activation", "Normalization", "Attention",
  "Embedding", "Pooling", "Dropout", "Residual", "FeedForward", "Router", "Expert", "Loss",
  "Optimizer", "TransformerBlock", "Container", "CustomOperation",
];

function props(node: ReturnType<typeof nodeByName>, extra: Partial<FlowNode["data"]> = {}): NodeProps<FlowNode> {
  return {
    id: node.id,
    type: "x",
    data: { node, limitationCount: 0, childCount: 0, ...extra },
    selected: false,
    dragging: false,
    draggable: false,
    selectable: true,
    deletable: false,
    isConnectable: false,
    zIndex: 0,
    positionAbsoluteX: 0,
    positionAbsoluteY: 0,
  } as NodeProps<FlowNode>;
}

describe("node registry", () => {
  it("maps every known category and any custom: category to a component", () => {
    for (const category of [...KNOWN, "custom:Anything"]) {
      expect(nodeTypes[nodeTypeFor(category, false)]).toBeTypeOf("function");
    }
    expect(nodeTypeFor("custom:RotaryEmbedding", false)).toBe("custom");
    expect(nodeTypeFor("Linear", true)).toBe("container");
    expect(nodeTypeFor("Pooling", false)).toBe("operation");
  });

  it("renders name, category, shape and every evidence kind as text", () => {
    const embed = nodeByName(partialGraph(), "embed");
    const Component = nodeTypes[nodeTypeFor(embed.category, false)];
    render(
      <ReactFlowProvider>
        <Component {...props(embed)} />
      </ReactFlowProvider>,
    );
    expect(screen.getByText("embed")).toBeInTheDocument();
    expect(screen.getByText("Embedding")).toBeInTheDocument();
    expect(screen.getByText("out [batch, seq, 16]")).toBeInTheDocument();
    expect(screen.getByText("STRUCT")).toBeInTheDocument();
    expect(screen.getByText("STATIC")).toBeInTheDocument();
  });

  it("shows confidence and limitation markers only when present", () => {
    const g = partialGraph();
    const rope = nodeByName(g, "rope");
    const Component = nodeTypes[nodeTypeFor(rope.category, false)];
    const { rerender } = render(
      <ReactFlowProvider>
        <Component {...props(rope)} />
      </ReactFlowProvider>,
    );
    expect(screen.getByText("conf 0.60")).toBeInTheDocument();
    expect(screen.getByText("INFERRED")).toBeInTheDocument();
    expect(screen.queryByText(/⚠/)).toBeNull();
    rerender(
      <ReactFlowProvider>
        <Component {...props(rope, { limitationCount: 2 })} />
      </ReactFlowProvider>,
    );
    expect(screen.getByText("⚠ 2")).toBeInTheDocument();
  });
});
