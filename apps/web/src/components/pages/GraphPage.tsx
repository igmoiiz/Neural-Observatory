"use client";

import { useGraph } from "@/lib/queries";
import { GraphView } from "../graph/GraphView";
import { ErrorState, LoadingState } from "../states";

export function GraphPage({ recordId }: { recordId: string }) {
  const graph = useGraph(recordId);
  if (graph.isPending) return <LoadingState label="Loading graph…" />;
  if (graph.isError) {
    return <ErrorState title="Could not load graph" error={graph.error} onRetry={() => graph.refetch()} />;
  }
  return <GraphView graph={graph.data} recordId={recordId} />;
}
