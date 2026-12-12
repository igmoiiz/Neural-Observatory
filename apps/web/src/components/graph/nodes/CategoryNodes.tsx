import type { NodeProps } from "@xyflow/react";
import { displayName } from "@/lib/collapse";
import { evidenceKinds } from "@/lib/graph";
import { Handle, Position } from "@xyflow/react";
import { EvidenceBadges } from "../EvidenceBadge";
import { ToggleButton } from "../ToggleButton";
import { NodeShell } from "./NodeShell";
import type { FlowNode } from "./types";

// One component per node family (Architecture.md §8). Each differs by glyph and
// outline shape as well as colour, so families stay distinguishable without colour.
type P = NodeProps<FlowNode>;

export const InputNode = (p: P) => <NodeShell {...p} glyph="⇣" variant="pill" accent="border-teal-700" />;
export const OutputNode = (p: P) => <NodeShell {...p} glyph="⇥" variant="pill" accent="border-teal-900" />;
export const LinearNode = (p: P) => <NodeShell {...p} glyph="⊞" accent="border-blue-600" />;
export const ConvNode = (p: P) => <NodeShell {...p} glyph="▩" accent="border-cyan-700" />;
export const AttentionNode = (p: P) => <NodeShell {...p} glyph="◎" variant="double" accent="border-purple-700" />;
export const TransformerBlockNode = (p: P) => <NodeShell {...p} glyph="▤" variant="double" accent="border-purple-900" />;
export const NormalizationNode = (p: P) => <NodeShell {...p} glyph="≋" accent="border-slate-600" />;
export const EmbeddingNode = (p: P) => <NodeShell {...p} glyph="⌗" accent="border-green-700" />;
export const ActivationNode = (p: P) => <NodeShell {...p} glyph="ƒ" accent="border-orange-600" />;
export const ResidualNode = (p: P) => <NodeShell {...p} glyph="⊕" variant="pill" accent="border-rose-700" />;
export const RouterNode = (p: P) => <NodeShell {...p} glyph="⑂" variant="double" accent="border-fuchsia-700" />;
export const ExpertNode = (p: P) => <NodeShell {...p} glyph="◆" accent="border-fuchsia-500" />;
export const CustomOperationNode = (p: P) => <NodeShell {...p} glyph="✱" variant="dashed" accent="border-stone-700" />;
/** Known categories without a dedicated component (Pooling, Dropout, Loss, ...). */
export const OperationNode = (p: P) => <NodeShell {...p} glyph="○" accent="border-stone-500" />;

/** An expanded node with children, drawn as a frame around them. */
export function ContainerNode({ data, selected }: P) {
  const { node, limitationCount, childCount, insideCount } = data;
  return (
    <div
      className={`h-full w-full rounded-lg border-2 border-dashed border-stone-500 bg-stone-50/70 ${
        selected ? "outline-3 outline-offset-2 outline-blue-700" : ""
      }`}
      data-testid="no-node"
      data-node-id={node.id}
      data-category={node.category}
    >
      <Handle type="target" position={Position.Top} isConnectable={false} />
      <div className="flex items-center justify-between gap-2 rounded-t-lg border-b border-stone-300 bg-white/80 px-3 py-1.5">
        <div className="min-w-0">
          <div className="truncate text-sm font-semibold text-stone-900">
            <span aria-hidden="true">▣ </span>
            {displayName(node)}
          </div>
          <div className="truncate text-[11px] text-stone-700">
            {node.category} · {childCount} child{childCount === 1 ? "" : "ren"}
          </div>
        </div>
        <span className="flex items-center gap-1">
          <EvidenceBadges kinds={evidenceKinds(node)} />
          {limitationCount > 0 ? (
            <span className="rounded border border-amber-600 bg-amber-50 px-1 text-[10px] font-semibold">⚠ {limitationCount}</span>
          ) : null}
          <ToggleButton id={node.id} name={displayName(node)} expanded hidden={insideCount} />
        </span>
      </div>
      <Handle type="source" position={Position.Bottom} isConnectable={false} />
    </div>
  );
}
