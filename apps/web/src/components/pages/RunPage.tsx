"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import type { RunOut, RunTelemetry } from "@/lib/api-types";
import { isActive, useProjectGraphs, useRun, useRunEvents } from "@/lib/queries";
import { anySampled, formatNumber, latestActivations, METRIC_LABELS, metricSeries } from "@/lib/training";
import { GenerationView } from "../generation/GenerationView";
import { ErrorState, LoadingState } from "../states";

const STATUS: Record<RunOut["status"], string> = {
  created: "Waiting to start",
  starting: "Starting",
  running: "Running",
  succeeded: "Finished",
  failed: "Failed",
  cancelled: "Stopped",
  timeout: "Hit its time limit",
};

function MetricChart({ name, events }: { name: string; events: Parameters<typeof metricSeries>[0] }) {
  const series = metricSeries(events, name);
  if (series.length === 0) return null;
  const nonFinite = series.filter((p) => p.nonFinite);
  const last = series[series.length - 1]!;
  return (
    <figure className="rounded-md border border-stone-300 bg-white p-3" data-testid={`chart-${name}`}>
      <figcaption className="flex items-baseline justify-between gap-2 text-sm">
        <span className="font-medium">{METRIC_LABELS[name] ?? name}</span>
        <span className="font-mono text-xs">
          step {last.step}: {last.nonFinite ?? formatNumber(last.value)}
        </span>
      </figcaption>
      <div className="h-40" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={series} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="#e7e5e4" />
            <XAxis dataKey="step" type="number" domain={["dataMin", "dataMax"]} tick={{ fontSize: 11 }} />
            <YAxis width={56} tick={{ fontSize: 11 }} tickFormatter={(v: number) => formatNumber(v)} />
            <Tooltip formatter={(v) => formatNumber(v as number)} labelFormatter={(s) => `step ${s}`} />
            <Line type="monotone" dataKey="value" stroke="#1d4ed8" dot={series.length < 40} isAnimationActive={false} connectNulls={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      {nonFinite.length > 0 ? (
        <p role="status" className="mt-1 text-xs font-semibold text-red-900">
          <span aria-hidden="true">⚠ </span>
          {nonFinite.length} step{nonFinite.length === 1 ? "" : "s"} reported {nonFinite[0]!.nonFinite} (first at step{" "}
          {nonFinite[0]!.step}); the line has gaps there.
        </p>
      ) : null}
    </figure>
  );
}

function Activations({ events }: { events: Parameters<typeof latestActivations>[0] }) {
  const rows = latestActivations(events);
  if (rows.length === 0) return <p className="text-sm text-stone-700">No activation snapshot yet.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm" aria-label="Latest activation summaries">
        <thead className="text-xs text-stone-600">
          <tr>
            {["Module", "Step", "Shape", "Mean", "Std", "Min", "Max", "NaN", "Inf"].map((h) => (
              <th key={h} className="px-2 py-1 font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="font-mono text-xs">
          {rows.map((a) => (
            <tr key={a.module_path} className="border-t border-stone-200">
              <td className="px-2 py-1">{a.module_path || "(model)"}</td>
              <td className="px-2 py-1">{a.step}</td>
              <td className="px-2 py-1">[{a.summary.shape.join(", ")}]</td>
              <td className="px-2 py-1">{formatNumber(a.summary.mean)}</td>
              <td className="px-2 py-1">{formatNumber(a.summary.std)}</td>
              <td className="px-2 py-1">{formatNumber(a.summary.min)}</td>
              <td className="px-2 py-1">{formatNumber(a.summary.max)}</td>
              <td className={`px-2 py-1 ${a.summary.nan_count ? "font-bold text-red-900" : ""}`}>{a.summary.nan_count}</td>
              <td className={`px-2 py-1 ${a.summary.inf_count ? "font-bold text-red-900" : ""}`}>{a.summary.inf_count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Summary({ telemetry }: { telemetry: RunTelemetry }) {
  const s = telemetry.summary;
  const files = telemetry.files_changed;
  return (
    <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
      {s ? (
        <>
          <div>
            <dt className="inline text-stone-700">{s.model_calls !== undefined ? "Model calls" : "Optimizer steps"}: </dt>
            <dd className="inline">
              {s.model_calls ?? s.optimizer_steps}
              {s.stopped_at_limit ? " (stopped at the limit)" : ""}
            </dd>
          </div>
          <div>
            <dt className="inline text-stone-700">Time in Neural Observatory hooks: </dt>
            <dd className="inline">
              {s.hook_seconds.toFixed(2)} s of {s.wall_seconds.toFixed(1)} s (
              {s.wall_seconds > 0 ? ((100 * s.hook_seconds) / s.wall_seconds).toFixed(1) : "0"}%)
            </dd>
          </div>
        </>
      ) : (
        <div>The script ended before reporting a summary.</div>
      )}
      {telemetry.dropped_messages > 0 ? (
        <div>
          <dt className="inline text-stone-700">Messages dropped by the rate limit: </dt>
          <dd className="inline">{telemetry.dropped_messages}</dd>
        </div>
      ) : null}
      {files ? (
        <div className="sm:col-span-2">
          <dt className="text-stone-700">Files the run created, changed or deleted in the project</dt>
          <dd>
            {files.counts.created + files.counts.modified + files.counts.deleted === 0 ? (
              "None."
            ) : (
              <ul className="mt-1 max-h-40 overflow-y-auto font-mono text-xs" aria-label="Changed files">
                {files.created.map((f) => (
                  <li key={`c${f}`}>+ {f}</li>
                ))}
                {files.modified.map((f) => (
                  <li key={`m${f}`}>~ {f}</li>
                ))}
                {files.deleted.map((f) => (
                  <li key={`d${f}`}>− {f}</li>
                ))}
              </ul>
            )}
            {files.truncated ? " The project was too large to compare completely." : null}
          </dd>
        </div>
      ) : null}
    </dl>
  );
}

function GraphLinks({ run }: { run: RunOut }) {
  const graphs = useProjectGraphs(run.project_id);
  const items = graphs.data?.pages.flatMap((p) => p.items) ?? [];
  if (items.length === 0) return <p className="text-sm text-stone-700">Inspect the model to get a graph to show these on.</p>;
  return (
    <ul className="text-sm">
      {items.map((g) => (
        <li key={g.id}>
          <Link className="text-blue-800 underline" href={`/graphs/${encodeURIComponent(g.id)}?run=${encodeURIComponent(run.id)}`}>
            {g.model_id}
          </Link>{" "}
          <span className="text-xs text-stone-600">(shown only if it is exactly the model this run trained)</span>
        </li>
      ))}
    </ul>
  );
}

export function RunPage({ runId }: { runId: string }) {
  const query = useRun(runId);
  const run = query.data;
  const active = run ? isActive(run) : true;
  const metrics = useRunEvents(runId, "training.metrics", active);
  const activations = useRunEvents(runId, "node.activation", active);
  const stop = useMutation({ mutationFn: () => api.stopRun(runId), onSettled: () => query.refetch() });

  if (query.isError) return <ErrorState title="Could not load the run" error={query.error} onRetry={() => query.refetch()} />;
  if (!run) return <LoadingState label="Loading run…" />;
  const names = ["backward_value", "lr", "grad_norm_at_step", "step_seconds"];
  return (
    <div className="h-full overflow-y-auto px-[max(1.5rem,calc((100%-64rem)/2))] py-6">
      <nav aria-label="Breadcrumb" className="mb-2 text-sm">
        <Link href={`/projects/${encodeURIComponent(run.project_id)}`} className="text-blue-800 underline">
          Project
        </Link>
      </nav>
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">
          {{ training_run: "Training run", generation_trace: "Generation run" }[run.task] ?? "Run"} ·{" "}
          <span data-testid="run-status">{STATUS[run.status]}</span>
        </h1>
        {active ? (
          <button type="button" className="rounded border border-red-800 px-3 py-1.5 text-sm text-red-900" disabled={stop.isPending} onClick={() => stop.mutate()}>
            Stop now
          </button>
        ) : null}
      </div>
      {run.error_message ? (
        <p role="alert" className="mt-2 rounded border-2 border-red-700 bg-red-50 p-2 text-sm">
          {run.error_message} <span className="font-mono text-xs">({run.error_code})</span>
        </p>
      ) : null}
      {run.task === "generation_trace" ? (
        <div className="mt-6">
          <GenerationView runId={runId} active={active} />
        </div>
      ) : null}
      {run.task === "training_run" ? (
      <>
      {metrics.error ? <ErrorState title="Could not load metrics" error={metrics.error} /> : null}

      <h2 className="mt-6 text-base font-semibold">Training metrics</h2>
      <p className="text-xs text-stone-700">
        As observed by hooks in the training process. Steps count completed optimizer steps from 1. Sampled to a few updates per second
        {anySampled(metrics.events) ? "; some steps were skipped" : ""}.
      </p>
      {metrics.events.length === 0 ? (
        <p className="mt-2 text-sm">{active ? "Waiting for the first optimizer step…" : "No optimizer step was observed."}</p>
      ) : (
        <div className="mt-2 grid gap-3 md:grid-cols-2">
          {names.map((n) => (
            <MetricChart key={n} name={n} events={metrics.events} />
          ))}
        </div>
      )}

      <h2 className="mt-6 text-base font-semibold">Activations</h2>
      <p className="text-xs text-stone-700">Statistics of each module&apos;s output over finite values. No tensor values are recorded.</p>
      <Activations events={activations.events} />
      {!active ? (
        <>
          <h3 className="mt-3 text-sm font-semibold">Show on a graph</h3>
          <GraphLinks run={run} />
        </>
      ) : null}
      </>
      ) : null}

      {run.telemetry ? (
        <>
          <h2 className="mt-6 text-base font-semibold">Summary</h2>
          <Summary telemetry={run.telemetry} />
        </>
      ) : null}

      <h2 className="mt-6 text-base font-semibold">Output</h2>
      <pre className="mt-1 max-h-72 overflow-auto rounded border border-stone-300 bg-white p-2 text-xs" data-testid="run-output">
        {run.stdout_tail || (active ? "No output yet." : "No output.")}
      </pre>
      {run.stderr_tail ? (
        <details className="mt-2 text-xs">
          <summary className="cursor-pointer">Error output</summary>
          <pre className="max-h-72 overflow-auto whitespace-pre-wrap">{run.stderr_tail}</pre>
        </details>
      ) : null}
    </div>
  );
}
