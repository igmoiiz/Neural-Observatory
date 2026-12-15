"use client";

import Link from "next/link";
import { useRuns } from "@/lib/queries";
import { ErrorState } from "../states";

const TASK: Record<string, string> = {
  training_run: "Training",
  structural_inspection: "Inspection",
  environment_probe: "Environment check",
  generation_trace: "Generation",
};

export function RunsList({ projectId }: { projectId: string }) {
  const runs = useRuns(projectId);
  if (runs.isError) return <ErrorState title="Could not load runs" error={runs.error} onRetry={() => runs.refetch()} />;
  const items = runs.data ?? [];
  if (items.length === 0) return <p className="text-sm text-stone-700">Nothing has been run yet.</p>;
  return (
    <ul className="divide-y divide-stone-200 rounded-md border border-stone-300 bg-white" aria-label="Runs">
      {items.map((r) => (
        <li key={r.id}>
          <Link href={`/runs/${encodeURIComponent(r.id)}`} className="flex justify-between gap-3 px-4 py-2 text-sm hover:bg-stone-100">
            <span>
              {TASK[r.task] ?? r.task} · {r.status}
            </span>
            <time className="text-xs text-stone-600" dateTime={r.created_at}>
              {new Date(r.created_at).toLocaleString()}
            </time>
          </Link>
        </li>
      ))}
    </ul>
  );
}
