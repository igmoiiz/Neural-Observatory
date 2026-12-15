"use client";

import Link from "next/link";
import { useCallback, useMemo, useState } from "react";
import { ancestors, expandableIds, initialExpansion, visibleGraph } from "@/lib/collapse";
import type { Graph } from "@/lib/graph";
import { EmptyState } from "../states";
import { GraphCanvas } from "./GraphCanvas";
import type { UseQueryResult } from "@tanstack/react-query";
import type { ActivationOverlay } from "@/lib/api-types";
import { IncompleteBanner } from "./IncompleteBanner";
import { Inspector, type Selection } from "./Inspector";
import { NodeList } from "./NodeList";
import { ToggleContext } from "./ToggleButton";

export function GraphHeader({ graph }: { graph: Graph }) {
  const meta = Object.entries(graph.metadata);
  return (
    <header className="border-b border-stone-300 bg-white px-4 py-2">
      <nav aria-label="Breadcrumb" className="text-xs">
        <Link href="/" className="text-blue-800 underline">
          Projects
        </Link>{" "}
        /{" "}
        <Link href={`/projects/${encodeURIComponent(graph.project_id)}`} className="text-blue-800 underline">
          Project
        </Link>
      </nav>
      <h1 className="text-lg font-semibold">{graph.model_id}</h1>
      <p className="text-sm text-stone-700">
        {graph.framework} {graph.framework_version ?? "(version not recorded)"} · level {graph.level} · NO-IR{" "}
        {graph.schema_version ?? "version not recorded"} ·{" "}
        <span data-testid="graph-counts">
          {graph.nodes.length} nodes · {graph.edges.length} edges
        </span>{" "}
        {typeof graph.metadata.total_parameters === "number" ? (
          <>· {graph.metadata.total_parameters.toLocaleString("en-US")} parameters </>
        ) : null}
        · {graph.is_complete ? "producer asserts complete capture" : "incomplete capture"}
      </p>
      {meta.length > 0 ? (
        <details className="text-xs text-stone-700">
          <summary className="cursor-pointer">Capture details</summary>
          <dl className="max-h-40 overflow-y-auto pl-3">
            {meta.map(([k, v]) => (
              <div key={k} className="flex gap-2">
                <dt className="shrink-0 font-medium">{k.replaceAll("_", " ")}</dt>
                <dd className="min-w-0 break-all font-mono">{typeof v === "string" ? v : JSON.stringify(v)}</dd>
              </div>
            ))}
          </dl>
        </details>
      ) : null}
    </header>
  );
}

export interface OverlayState {
  runId: string;
  query: UseQueryResult<ActivationOverlay>;
}

function OverlayBanner({ overlay }: { overlay: OverlayState }) {
  const data = overlay.query.data;
  const href = `/runs/${encodeURIComponent(overlay.runId)}`;
  const text = overlay.query.isPending
    ? "Checking whether this run trained exactly this model…"
    : overlay.query.isError
      ? "Could not load the run's activations."
      : data?.matches
        ? `Showing the latest activation summaries from the training run on ${Object.keys(data.nodes).length} modules. Select one to see them.`
        : `The run's activations are not shown: ${data?.reason}.`;
  return (
    <p role="status" data-testid="overlay-banner" className="border-b border-stone-300 bg-sky-50 px-4 py-1 text-sm">
      {text}{" "}
      <Link className="text-blue-800 underline" href={href}>
        Open the run
      </Link>
    </p>
  );
}

export function GraphView({ graph, recordId, overlay }: { graph: Graph; recordId?: string; overlay?: OverlayState }) {
  const [selection, setSelection] = useState<Selection>(null);
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(() => initialExpansion(graph));
  const visible = useMemo(() => visibleGraph(graph, expanded), [graph, expanded]);
  const expandable = useMemo(() => expandableIds(graph), [graph]);

  const toggle = useCallback(
    (id: string) => {
      const next = new Set(expanded);
      if (!next.delete(id)) next.add(id);
      setExpanded(next);
      // Never leave something selected that is no longer drawn.
      setSelection((current) => {
        if (!current) return current;
        const shown = visibleGraph(graph, next);
        const list: { id: string }[] = current.kind === "node" ? shown.nodes : shown.edges;
        return list.some((item) => item.id === current.id) ? current : null;
      });
    },
    [expanded, graph],
  );

  // Selecting something inside a collapsed block opens the way to it.
  const select = useCallback(
    (next: Selection) => {
      setSelection(next);
      if (!next) return;
      const edge = next.kind === "edge" ? graph.edges.find((e) => e.id === next.id) : undefined;
      if (edge && visible.edges.some((e) => e.id === edge.id)) return;
      const targets = next.kind === "node" ? [next.id] : edge ? [edge.source, edge.target] : [];
      const missing = targets.flatMap((id) => ancestors(graph, id)).filter((id) => !expanded.has(id));
      if (missing.length > 0) setExpanded(new Set([...expanded, ...missing]));
    },
    [expanded, graph, visible],
  );
  const findGroup = useCallback((id: string) => visible.edges.find((e) => e.id === id), [visible]);
  return (
    <div className="flex h-full min-h-0 flex-col">
      <GraphHeader graph={graph} />
      <IncompleteBanner graph={graph} />
      {overlay ? <OverlayBanner overlay={overlay} /> : null}
      {graph.nodes.length === 0 ? (
        <EmptyState title="This graph has no nodes.">
          The stored graph is valid but records no nodes. Nothing is drawn rather than guessing a structure.
        </EmptyState>
      ) : (
        <ToggleContext value={toggle}>
          <div className="flex items-center gap-2 border-b border-stone-300 bg-white px-4 py-1 text-xs">
            <span data-testid="visible-count">
              Showing {visible.nodes.length} of {graph.nodes.length} nodes
            </span>
            <button
              type="button"
              className="rounded border border-stone-500 px-2 py-0.5"
              onClick={() => setExpanded(expandable)}
              disabled={expanded.size === expandable.size}
            >
              Expand all
            </button>
            <button
              type="button"
              className="rounded border border-stone-500 px-2 py-0.5"
              onClick={() => {
                setExpanded(initialExpansion(graph));
                setSelection(null);
              }}
            >
              Reset view
            </button>
          </div>
          <div className="grid min-h-0 flex-1 grid-cols-[16rem_1fr_24rem]">
            <div className="min-h-0 border-r border-stone-300 bg-stone-50">
              <NodeList graph={graph} expanded={expanded} selection={selection} onSelect={select} />
            </div>
            <div className="min-h-0">
              <GraphCanvas graph={graph} expanded={expanded} selection={selection} onSelect={select} />
            </div>
            <div className="min-h-0 border-l border-stone-300 bg-white">
              <Inspector graph={graph} selection={selection} onSelect={select} recordId={recordId} findGroup={findGroup} activations={overlay?.query.data?.matches ? overlay.query.data.nodes : undefined} />
            </div>
          </div>
        </ToggleContext>
      )}
    </div>
  );
}
