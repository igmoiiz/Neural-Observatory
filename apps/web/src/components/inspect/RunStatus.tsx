"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect } from "react";
import { api } from "@/lib/api";
import { isActive, useRun } from "@/lib/queries";
import { ErrorState, LoadingState } from "../states";
import { SECONDARY } from "./ui";

const FAILURE_TITLE: Record<string, string> = {
  cancelled: "The run was stopped.",
  timeout: "The run hit its time limit.",
};

export function RunStatus({ runId, projectId }: { runId: string; projectId: string }) {
  const query = useRun(runId);
  const client = useQueryClient();
  const stop = useMutation({ mutationFn: () => api.stopRun(runId), onSettled: () => query.refetch() });
  const run = query.data;
  const graphId = run?.graph_record_id;
  useEffect(() => {
    if (graphId) void client.invalidateQueries({ queryKey: ["project-graphs", projectId] });
  }, [graphId, client, projectId]);

  if (query.isError) return <ErrorState title="Could not read the run" error={query.error} onRetry={() => query.refetch()} />;
  if (!run || isActive(run)) {
    return (
      <div className="mt-4 flex items-center gap-3">
        <LoadingState label="Running the model code…" />
        <button type="button" className={SECONDARY} disabled={stop.isPending} onClick={() => stop.mutate()}>
          Stop
        </button>
      </div>
    );
  }
  if (run.status === "succeeded" && graphId) {
    return (
      <p role="status" className="mt-4 rounded-md border-2 border-emerald-700 bg-emerald-50 p-3 text-sm">
        The graph was captured.{" "}
        <Link className="font-medium text-blue-800 underline" href={`/graphs/${encodeURIComponent(graphId)}`}>
          Open the graph
        </Link>
      </p>
    );
  }
  return (
    <div role="alert" className="mt-4 rounded-md border-2 border-red-700 bg-red-50 p-3 text-sm text-red-950">
      <p className="font-semibold">{FAILURE_TITLE[run.status] ?? "The run failed."}</p>
      {run.error_message ? <p className="mt-1 break-words">{run.error_message}</p> : null}
      {run.error_code ? <p className="mt-1 font-mono text-xs">{run.error_code}</p> : null}
      {run.stderr_tail ? (
        <details className="mt-2 text-xs">
          <summary className="cursor-pointer">Error output from the project</summary>
          <pre className="max-h-60 overflow-auto whitespace-pre-wrap">{run.stderr_tail}</pre>
        </details>
      ) : null}
    </div>
  );
}
