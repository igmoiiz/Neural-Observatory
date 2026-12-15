"use client";

import Link from "next/link";
import { useProject, useProjectGraphs } from "@/lib/queries";
import { RunsList } from "../inspect/RunsList";
import { ScanPanel } from "../inspect/ScanPanel";
import { EmptyState, ErrorState, LoadingState } from "../states";

export function ProjectPage({ projectId }: { projectId: string }) {
  const project = useProject(projectId);
  const graphs = useProjectGraphs(projectId);
  const items = graphs.data?.pages.flatMap((p) => p.items) ?? [];

  if (project.isError) {
    return <ErrorState title="Could not load project" error={project.error} onRetry={() => project.refetch()} />;
  }
  return (
    <div className="h-full overflow-y-auto px-[max(1.5rem,calc((100%-45rem)/2))] py-6">
      <nav aria-label="Breadcrumb" className="mb-2 text-sm">
        <Link href="/" className="text-blue-800 underline">
          Projects
        </Link>
      </nav>
      <h1 className="text-xl font-semibold">{project.data?.name ?? "Project"}</h1>
      {project.data ? <p className="mb-4 font-mono text-xs text-stone-600">{project.data.root_path}</p> : null}
      <ScanPanel projectId={projectId} />
      <h2 className="mb-2 mt-8 text-base font-semibold">Runs</h2>
      <RunsList projectId={projectId} />
      <h2 className="mb-2 mt-8 text-base font-semibold">Architecture graphs</h2>
      {graphs.isPending ? (
        <LoadingState label="Loading graphs…" />
      ) : graphs.isError ? (
        <ErrorState title="Could not load graphs" error={graphs.error} onRetry={() => graphs.refetch()} />
      ) : items.length === 0 ? (
        <EmptyState title="No graphs stored for this project.">
          Scan the project, then inspect one of its models to capture a graph.
        </EmptyState>
      ) : (
        <>
          <ul className="divide-y divide-stone-200 rounded-md border border-stone-300 bg-white">
            {items.map((g) => (
              <li key={g.id}>
                <Link href={`/graphs/${encodeURIComponent(g.id)}`} className="block px-4 py-3 hover:bg-stone-100">
                  <span className="font-medium">{g.model_id}</span>{" "}
                  <span className="text-sm text-stone-700">
                    ({g.graph_id}, level {g.level})
                  </span>
                  <span className="block text-xs text-stone-700">
                    {g.node_count} nodes · {g.edge_count} edges · NO-IR {g.schema_version} ·{" "}
                    {g.is_complete ? (
                      "complete"
                    ) : (
                      <span className="font-semibold text-amber-900">
                        <span aria-hidden="true">⚠ </span>incomplete capture
                      </span>
                    )}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          {graphs.hasNextPage ? (
            <button
              type="button"
              className="mt-3 rounded border border-stone-500 px-3 py-1 text-sm"
              disabled={graphs.isFetchingNextPage}
              onClick={() => graphs.fetchNextPage()}
            >
              {graphs.isFetchingNextPage ? "Loading…" : "Load more graphs"}
            </button>
          ) : null}
        </>
      )}
    </div>
  );
}
