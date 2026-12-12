"use client";

import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  useEdgesState,
  useNodesState,
  type Edge as FlowEdge,
  type EdgeChangeset,
  type NodeChangeset,
  type ReactFlowInstance,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { descendantCount, displayName, visibleGraph, type VisibleGraph } from "@/lib/collapse";
import { EDGE_STYLE, EVIDENCE } from "@/lib/evidence";
import { childrenByParent, evidenceKinds, limitationsFor, type Graph } from "@/lib/graph";
import { layoutGraph, type LayoutResult } from "@/lib/layout";
import { LoadingState } from "../states";
import type { Selection } from "./Inspector";
import { nodeTypeFor, nodeTypes } from "./nodes/registry";
import type { FlowNode } from "./nodes/types";

export function buildFlowNodes(
  graph: Graph,
  visible: VisibleGraph,
  expanded: ReadonlySet<string>,
  layout: LayoutResult,
): FlowNode[] {
  const byParent = childrenByParent(visible.nodes);
  const inside = descendantCount(graph);
  const out: FlowNode[] = [];
  // Parents must precede their children for React Flow sub-flows.
  const visit = (parent: string | null) => {
    for (const node of byParent.get(parent) ?? []) {
      const box = layout.boxes.get(node.id) ?? { x: 0, y: 0, width: 0, height: 0 };
      const childCount = byParent.get(node.id)?.length ?? 0;
      const insideCount = inside.get(node.id) ?? 0;
      const isOpen = expanded.has(node.id) && childCount > 0;
      const limitationCount = limitationsFor(graph, "node", node.id).length;
      const evidence = evidenceKinds(node).map((k) => EVIDENCE[k].label).join(", ");
      out.push({
        id: node.id,
        type: nodeTypeFor(node.category, isOpen),
        position: { x: box.x, y: box.y },
        width: box.width,
        height: box.height,
        parentId: parent ?? undefined,
        draggable: false,
        connectable: false,
        ariaLabel:
          `${displayName(node)}, ${node.category}, evidence: ${evidence}` +
          (limitationCount > 0 ? `, ${limitationCount} limitation${limitationCount === 1 ? "" : "s"}` : ""),
        zIndex: childCount > 0 ? 0 : 1,
        data: { node, childCount, insideCount, expanded: isOpen, limitationCount },
      });
      visit(node.id);
    }
  };
  visit(null);
  return out;
}

export function buildFlowEdges(graph: Graph, visible: VisibleGraph): FlowEdge[] {
  const name = new Map(graph.nodes.map((n) => [n.id, displayName(n)]));
  return visible.edges.map((e) => {
    const style = EDGE_STYLE[e.edge_type];
    const limited = e.members.some((m) => limitationsFor(graph, "edge", m.id).length > 0);
    const grouped = e.members.length > 1 ? `×${e.members.length}` : null;
    const label = [e.edge_type !== "data" ? style.label : null, grouped, limited ? "⚠" : null].filter(Boolean).join(" ");
    return {
      id: e.id,
      source: e.source,
      target: e.target,
      type: "smoothstep",
      zIndex: 2,
      label: label || undefined,
      ariaLabel:
        `${style.label} edge from ${name.get(e.source) ?? e.source} to ${name.get(e.target) ?? e.target}` +
        (grouped ? `, ${e.members.length} connections` : "") +
        (limited ? ", has limitations" : ""),
      markerEnd: { type: MarkerType.ArrowClosed, width: 16, height: 16 },
      style: { strokeWidth: style.width, strokeDasharray: style.dash, stroke: "#44403c" },
      labelStyle: { fontSize: 11, fontWeight: 600 },
      labelBgStyle: { fill: "#fff" },
    };
  });
}

export interface CanvasProps {
  graph: Graph;
  expanded: ReadonlySet<string>;
  selection: Selection;
  onSelect: (s: Selection) => void;
}

export function GraphCanvas({ graph, expanded, selection, onSelect }: CanvasProps) {
  const visible = useMemo(() => visibleGraph(graph, expanded), [graph, expanded]);
  const flow = useRef<ReactFlowInstance<FlowNode, FlowEdge> | null>(null);
  const [layout, setLayout] = useState<LayoutResult | null>(null);
  const [nodes, setNodes, onNodesChange] = useNodesState<FlowNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<FlowEdge>([]);

  useEffect(() => {
    let cancelled = false;
    layoutGraph(visible).then((result) => {
      if (cancelled) return;
      setNodes(buildFlowNodes(graph, visible, expanded, result));
      setEdges(buildFlowEdges(graph, visible));
      setLayout(result);
      requestAnimationFrame(() => void flow.current?.fitView());
    });
    return () => {
      cancelled = true;
    };
  }, [graph, visible, expanded, setNodes, setEdges]);

  // Reflect selection made elsewhere (node list, inspector links) on the canvas.
  // Depends on `layout` too, so a selection made before layout finished (or
  // before a refetch rebuilt the nodes) is applied to the new nodes.
  useEffect(() => {
    setNodes((ns) => ns.map((n) => ({ ...n, selected: selection?.kind === "node" && selection.id === n.id })));
    setEdges((es) => es.map((e) => ({ ...e, selected: selection?.kind === "edge" && selection.id === e.id })));
  }, [selection, layout, setNodes, setEdges]);

  // Selection lives in the parent (shared with the node list and inspector).
  // React Flow's own "select" changes are turned into onSelect calls and not
  // applied directly; the effect above then marks the selected element. This
  // keeps a single source of truth and avoids select/deselect feedback loops.
  const handleNodesChange = useCallback(
    (changes: NodeChangeset<FlowNode>) => {
      const selects = changes.getByType("select");
      const picked = selects.find((c) => c.selected);
      if (picked) onSelect({ kind: "node", id: picked.id });
      for (const c of selects) changes.remove(c);
      if (!changes.isEmpty()) onNodesChange(changes);
    },
    [onNodesChange, onSelect],
  );
  const handleEdgesChange = useCallback(
    (changes: EdgeChangeset<FlowEdge>) => {
      const selects = changes.getByType("select");
      const picked = selects.find((c) => c.selected);
      if (picked) onSelect({ kind: "edge", id: picked.id });
      for (const c of selects) changes.remove(c);
      if (!changes.isEmpty()) onEdgesChange(changes);
    },
    [onEdgesChange, onSelect],
  );

  if (!layout) {
    return (
      <div className="h-full" data-testid="graph-canvas" data-layout-state="pending">
        <LoadingState label="Laying out graph…" />
      </div>
    );
  }

  return (
    <div className="relative h-full" data-testid="graph-canvas" data-layout-state={layout.engine === "elk" ? "ready" : "fallback"}>
      {layout.engine === "fallback" ? (
        <p role="status" className="absolute left-2 top-2 z-10 rounded border border-amber-600 bg-amber-50 px-2 py-1 text-xs">
          Auto-layout failed ({layout.error}); showing a simple column layout.
        </p>
      ) : null}
      <ReactFlow<FlowNode, FlowEdge>
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        onNodesChange={handleNodesChange}
        onEdgesChange={handleEdgesChange}
        multiSelectionKeyCode={null}
        selectionKeyCode={null}
        onPaneClick={() => onSelect(null)}
        nodesDraggable={false}
        nodesConnectable={false}
        nodesFocusable
        edgesFocusable
        elementsSelectable
        deleteKeyCode={null}
        onInit={(instance) => {
          flow.current = instance;
        }}
        fitView
        minZoom={0.1}
        proOptions={{ hideAttribution: false }}
        className="light"
        aria-label={`Architecture graph of ${graph.model_id}`}
      >
        <Background gap={24} />
        <Controls showInteractive={false} />
        <MiniMap pannable zoomable ariaLabel="Graph overview minimap" style={{ width: 160, height: 110 }} />
      </ReactFlow>
    </div>
  );
}
