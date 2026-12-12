"use client";

import Link from "next/link";
import { useState } from "react";
import type { Graph } from "@/lib/graph";
import { EmptyState } from "../states";
import { GraphCanvas } from "./GraphCanvas";
import { IncompleteBanner } from "./IncompleteBanner";
import { Inspector, type Selection } from "./Inspector";
import { NodeList } from "./NodeList";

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
        · {graph.is_complete ? "producer asserts complete capture" : "incomplete capture"}
      </p>
      {meta.length > 0 ? (
        <p className="text-xs text-stone-600">
          {meta.map(([k, v]) => (
            <span key={k} className="mr-3">
              {k}: {typeof v === "string" ? v : JSON.stringify(v)}
            </span>
          ))}
        </p>
      ) : null}
    </header>
  );
}

export function GraphView({ graph }: { graph: Graph }) {
  const [selection, setSelection] = useState<Selection>(null);
  return (
    <div className="flex h-full min-h-0 flex-col">
      <GraphHeader graph={graph} />
      <IncompleteBanner graph={graph} />
      {graph.nodes.length === 0 ? (
        <EmptyState title="This graph has no nodes.">
          The stored graph is valid but records no nodes. Nothing is drawn rather than guessing a structure.
        </EmptyState>
      ) : (
        <div className="grid min-h-0 flex-1 grid-cols-[16rem_1fr_24rem]">
          <div className="min-h-0 border-r border-stone-300 bg-stone-50">
            <NodeList graph={graph} selection={selection} onSelect={setSelection} />
          </div>
          <div className="min-h-0">
            <GraphCanvas graph={graph} selection={selection} onSelect={setSelection} />
          </div>
          <div className="min-h-0 border-l border-stone-300 bg-white">
            <Inspector graph={graph} selection={selection} onSelect={setSelection} />
          </div>
        </div>
      )}
    </div>
  );
}
