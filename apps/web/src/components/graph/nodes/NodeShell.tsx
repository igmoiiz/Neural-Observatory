import { Handle, Position, type NodeProps } from "@xyflow/react";
import { displayName } from "@/lib/collapse";
import { evidenceKinds, formatShape } from "@/lib/graph";
import { EvidenceBadges } from "../EvidenceBadge";
import { ToggleButton } from "../ToggleButton";
import type { FlowNode } from "./types";

export type ShellVariant = "box" | "pill" | "double" | "dashed";

const VARIANT: Record<ShellVariant, string> = {
  box: "rounded-md border-2",
  pill: "rounded-[2rem] border-2",
  double: "rounded-md border-4 border-double",
  dashed: "rounded-md border-2 border-dashed",
};

export interface ShellProps extends NodeProps<FlowNode> {
  glyph: string;
  variant?: ShellVariant;
  accent: string;
}

/** Shared body for leaf nodes. Shows only values present in the NO-IR node. */
export function NodeShell({ data, selected, glyph, variant = "box", accent }: ShellProps) {
  const { node, limitationCount, insideCount } = data;
  const output = node.outputs[0];
  return (
    <div
      className={`flex h-full w-full flex-col gap-1 bg-white px-2.5 py-2 text-left shadow-sm ${VARIANT[variant]} ${accent} ${
        selected ? "outline-3 outline-offset-2 outline-blue-700" : ""
      }`}
      data-testid="no-node"
      data-node-id={node.id}
      data-category={node.category}
    >
      <Handle type="target" position={Position.Top} isConnectable={false} />
      <div className="flex items-center gap-1.5">
        <span aria-hidden="true" className="w-4 text-center text-base leading-none">
          {glyph}
        </span>
        <span className="min-w-0 flex-1 truncate text-sm font-semibold text-stone-900">{displayName(node)}</span>
        {insideCount > 0 ? <ToggleButton id={node.id} name={displayName(node)} expanded={false} hidden={insideCount} /> : null}
      </div>
      <div className="truncate text-[11px] text-stone-700">
        <span className="font-medium">{node.category.replace(/^custom:/, "")}</span> · {node.operation.split(".").at(-1)}
      </div>
      {output ? (
        <div className="truncate font-mono text-[11px] text-stone-700" title="First output shape">
          out {formatShape(output.shape)}
        </div>
      ) : null}
      <div className="mt-auto flex items-center justify-between gap-1">
        <EvidenceBadges kinds={evidenceKinds(node)} />
        <span className="flex shrink-0 items-center gap-1 text-[10px] text-stone-800">
          {node.confidence != null ? <span title="Confidence">conf {node.confidence.toFixed(2)}</span> : null}
          {limitationCount > 0 ? (
            <span className="rounded border border-amber-600 bg-amber-50 px-1 font-semibold" title="Capture limitations on this node">
              ⚠ {limitationCount}
            </span>
          ) : null}
        </span>
      </div>
      <Handle type="source" position={Position.Bottom} isConnectable={false} />
    </div>
  );
}
