"use client";

import Link from "next/link";
import { useProjects } from "@/lib/queries";
import { EmptyState, ErrorState, LoadingState } from "../states";

export function ProjectsPage() {
  const query = useProjects();
  const projects = query.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <div className="mx-auto max-w-3xl p-6">
      <h1 className="mb-4 text-xl font-semibold">Projects</h1>
      {query.isPending ? (
        <LoadingState label="Loading projects…" />
      ) : query.isError ? (
        <ErrorState title="Could not load projects" error={query.error} onRetry={() => query.refetch()} />
      ) : projects.length === 0 ? (
        <EmptyState title="No projects yet.">
          Projects are created through the API (<code>POST /api/v1/projects</code>). This viewer is read-only.
        </EmptyState>
      ) : (
        <>
          <ul className="divide-y divide-stone-200 rounded-md border border-stone-300 bg-white">
            {projects.map((p) => (
              <li key={p.id}>
                <Link href={`/projects/${encodeURIComponent(p.id)}`} className="block px-4 py-3 hover:bg-stone-100">
                  <span className="font-medium">{p.name}</span>
                  <span className="block truncate font-mono text-xs text-stone-600">{p.root_path}</span>
                </Link>
              </li>
            ))}
          </ul>
          {query.hasNextPage ? (
            <button
              type="button"
              className="mt-3 rounded border border-stone-500 px-3 py-1 text-sm"
              disabled={query.isFetchingNextPage}
              onClick={() => query.fetchNextPage()}
            >
              {query.isFetchingNextPage ? "Loading…" : "Load more projects"}
            </button>
          ) : null}
        </>
      )}
    </div>
  );
}
