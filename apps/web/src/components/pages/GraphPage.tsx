"use client";

import { useGraph, useOverlay } from "@/lib/queries";
import { GraphView } from "../graph/GraphView";
import { ErrorState, LoadingState } from "../states";

export function GraphPage({ recordId, runId }: { recordId: string; runId: string | null }) {
  const graph = useGraph(recordId);
  const overlay = useOverlay(runId, recordId);
  if (graph.isPending) return <LoadingState label="Loading graph…" />;
  if (graph.isError) {
    return <ErrorState title="Could not load graph" error={graph.error} onRetry={() => graph.refetch()} />;
  }
  return <GraphView graph={graph.data} recordId={recordId} overlay={runId ? { runId, query: overlay } : undefined} />;
}
