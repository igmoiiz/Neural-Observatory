"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/lib/api";
import type { DiscoveryReport } from "@/lib/api-types";
import { modelChoices } from "@/lib/inspection";
import { useScan } from "@/lib/queries";
import { ErrorState, LoadingState } from "../states";
import { InspectForm } from "./InspectForm";
import { TrainForm } from "./TrainForm";
import { SECONDARY } from "./ui";

function Models({ projectId, report }: { projectId: string; report: DiscoveryReport }) {
  const [chosen, setChosen] = useState<string | null>(null);
  const models = modelChoices(report);
  if (models.length === 0) return <p className="mt-3 text-sm">No PyTorch model classes were found.</p>;
  return (
    <ul className="mt-3 divide-y divide-stone-200 rounded-md border border-stone-300 bg-white" aria-label="Models found">
      {models.map(({ discovery, isRoot, inTests }) => {
        const key = `${discovery.source.path}:${discovery.name}`;
        const open = chosen === key;
        return (
          <li key={key} className="px-4 py-2">
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <span className="font-medium">{discovery.name}</span>{" "}
                <span className="text-xs text-stone-700">
                  {inTests ? "test code" : isRoot ? "top-level model" : "used inside another model"}
                </span>
                <span className="block truncate font-mono text-xs text-stone-600">
                  {discovery.source.path}:{discovery.source.line_start}
                </span>
              </div>
              <button type="button" className={SECONDARY} aria-expanded={open} onClick={() => setChosen(open ? null : key)}>
                {open ? "Close" : `Inspect ${discovery.name}`}
              </button>
            </div>
            {open ? <InspectForm projectId={projectId} report={report} discovery={discovery} /> : null}
          </li>
        );
      })}
    </ul>
  );
}

function describeFrameworks(report: DiscoveryReport): string {
  return (
    report.frameworks
      .map((f) => `${f.framework}${f.declared_version ?? ""}${f.adapter ? "" : " (not supported yet)"}`)
      .join(", ") || "no framework found"
  );
}

export function ScanPanel({ projectId }: { projectId: string }) {
  const scan = useScan(projectId);
  const client = useQueryClient();
  const start = useMutation({
    mutationFn: () => api.startScan(projectId),
    onSuccess: () => client.invalidateQueries({ queryKey: ["scan", projectId] }),
  });
  if (scan.isPending) return <LoadingState label="Loading scan…" />;
  if (scan.isError) return <ErrorState title="Could not load the scan" error={scan.error} onRetry={() => scan.refetch()} />;
  const job = scan.data?.job;
  const report = scan.data?.report;
  const busy = start.isPending || job?.status === "queued" || job?.status === "running";
  return (
    <section aria-labelledby="scan-heading">
      <div className="flex items-center justify-between gap-3">
        <h2 id="scan-heading" className="text-base font-semibold">
          Models
        </h2>
        <button type="button" className={SECONDARY} disabled={busy} onClick={() => start.mutate()}>
          {busy ? "Scanning…" : job ? "Scan again" : "Scan project"}
        </button>
      </div>
      <p className="text-xs text-stone-700">Scanning reads source files only. It never runs project code.</p>
      {start.isError ? <ErrorState title="Could not start the scan" error={start.error} /> : null}
      {job?.status === "failed" ? (
        <p role="alert" className="mt-2 rounded border-2 border-red-700 bg-red-50 p-2 text-sm">
          The scan failed: {job.error_message} ({job.error_code})
        </p>
      ) : null}
      {report ? (
        <>
          <p className="mt-2 text-sm">
            {report.summary.file_count} files · {describeFrameworks(report)}
            {report.summary.truncated ? " · stopped at a size limit, so results are partial" : ""}
          </p>
          <Models key={report.scanned_at} projectId={projectId} report={report} />
          <details className="mt-6" data-testid="train-section">
            <summary className="cursor-pointer text-base font-semibold">Train and observe</summary>
            <p className="mt-1 text-xs text-stone-700">
              Runs one of the project&apos;s scripts with hooks that report training metrics and activation summaries.
            </p>
            <TrainForm key={report.scanned_at} projectId={projectId} report={report} />
          </details>
          <details className="mt-3" data-testid="generate-section">
            <summary className="cursor-pointer text-base font-semibold">Generate and observe</summary>
            <p className="mt-1 text-xs text-stone-700">
              Runs one of the project&apos;s generation scripts and records each model call, the cache it returns, its
              next-token probabilities and attention maps.
            </p>
            <TrainForm key={`g${report.scanned_at}`} projectId={projectId} report={report} mode="generation" />
          </details>
        </>
      ) : null}
    </section>
  );
}
