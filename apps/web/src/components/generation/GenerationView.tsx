"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import {
  cacheBytes,
  formatBytes,
  generationSteps,
  inputLength,
  observedSequence,
  tokenLabel,
  type AttentionArtifact,
} from "@/lib/generation";
import { useRunEvents } from "@/lib/queries";
import { ApiRequestError } from "@/lib/api";
import { ErrorState } from "../states";
import { AttentionHeatmap } from "./AttentionHeatmap";
import { FIELD } from "../inspect/ui";

export function GenerationView({ runId, active }: { runId: string; active: boolean }) {
  const events = useRunEvents(runId, "generation.step", active);
  const steps = generationSteps(events.events);
  const labels = useQuery({ queryKey: ["tokens", runId, steps.length], queryFn: () => api.getTokens(runId), enabled: !active });
  const attention = useQuery({
    queryKey: ["attention", runId],
    queryFn: async (): Promise<AttentionArtifact | null> => {
      try {
        return (await api.getAttention(runId)) as AttentionArtifact;
      } catch (e) {
        if (e instanceof ApiRequestError && e.code === "attention_not_found") return null;
        throw e;
      }
    },
    enabled: !active,
  });
  const [selected, setSelected] = useState(1);
  const [module, setModule] = useState<string | null>(null);
  const [head, setHead] = useState(0);
  const names = labels.data?.labels ?? {};
  const sequence = observedSequence(steps);
  const step = steps.find((s) => s.call === selected) ?? steps[0];

  const maps = attention.data?.maps.filter((m) => m.call === step?.call) ?? [];
  const modules = [...new Set(maps.map((m) => m.module_path))];
  const map = maps.find((m) => m.module_path === (module ?? modules[0])) ?? maps[0];
  const keyLabels = sequence && map ? sequence.slice(0, map.key_length).map((id) => tokenLabel(id, names)) : null;

  if (events.error) return <ErrorState title="Could not load generation steps" error={events.error} />;
  if (steps.length === 0) {
    return <p className="mt-2 text-sm">{active ? "Waiting for the first model call…" : "No model call was observed."}</p>;
  }
  const cache = steps.map((s) => ({ call: s.call, bytes: cacheBytes(s) }));
  return (
    <div className="space-y-6" data-testid="generation-view">
      <section>
        <h2 className="text-base font-semibold">Model calls</h2>
        <p className="text-xs text-stone-700">
          Top tokens are a plain softmax over the model&apos;s logits, before the project&apos;s own sampling (temperature,
          top-k, top-p). Select a call to inspect it.
        </p>
        <div className="mt-2 max-h-80 overflow-auto rounded border border-stone-300 bg-white">
          <table className="w-full text-left text-sm" aria-label="Model calls">
            <thead className="sticky top-0 bg-white text-xs text-stone-600">
              <tr>
                {["Call", "Input", "Last input tokens", "Returned cache", "Top token"].map((h) => (
                  <th key={h} className="px-2 py-1 font-medium">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="text-xs">
              {steps.map((s) => (
                <tr
                  key={s.call}
                  className={`cursor-pointer border-t border-stone-200 ${s.call === step?.call ? "bg-blue-50" : "hover:bg-stone-50"}`}
                  onClick={() => setSelected(s.call)}
                >
                  <td className="px-2 py-1">
                    <button type="button" className="underline" aria-pressed={s.call === step?.call} onClick={() => setSelected(s.call)}>
                      {s.call}
                    </button>
                  </td>
                  <td className="px-2 py-1 font-mono">{inputLength(s) ?? "—"} tokens</td>
                  <td className="px-2 py-1 font-mono">{s.last_input_ids.map((t) => tokenLabel(t, names)).join(" ")}</td>
                  <td className="px-2 py-1">
                    {s.cache_tensors.length} tensors · {formatBytes(cacheBytes(s))}
                  </td>
                  <td className="px-2 py-1 font-mono">
                    {s.non_finite_logits
                      ? "non-finite logits"
                      : s.top[0]
                        ? `${tokenLabel(s.top[0].token_id, names)} ${(100 * s.top[0].probability).toFixed(1)}%`
                        : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {cache.some((c) => c.bytes > 0) ? (
        <figure className="rounded-md border border-stone-300 bg-white p-3" data-testid="cache-chart">
          <figcaption className="text-sm font-medium">
            Tensors returned with the logits (for example a KV cache), total size per call
          </figcaption>
          <div className="h-40" aria-hidden="true">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={cache} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="#e7e5e4" />
                <XAxis dataKey="call" tick={{ fontSize: 11 }} />
                <YAxis width={70} tick={{ fontSize: 11 }} tickFormatter={(v: number) => formatBytes(v)} />
                <Tooltip formatter={(v) => formatBytes(v as number)} labelFormatter={(c) => `call ${c}`} />
                <Line type="stepAfter" dataKey="bytes" stroke="#7c3aed" isAnimationActive={false} dot={cache.length < 40} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          {step ? (
            <details className="text-xs">
              <summary className="cursor-pointer">Tensors returned by call {step.call}</summary>
              <ul className="font-mono">
                {step.cache_tensors.map((t) => (
                  <li key={t.path}>
                    {t.path} [{t.shape.join(", ")}] {t.dtype} · {formatBytes(t.bytes)}
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
        </figure>
      ) : null}

      {step && step.top.length > 0 ? (
        <section aria-labelledby="top-heading">
          <h3 id="top-heading" className="text-sm font-semibold">
            Next-token probabilities after call {step.call}
          </h3>
          <ol className="mt-1 space-y-1 text-xs" aria-label="Top next tokens">
            {step.top.map((t) => (
              <li key={t.token_id} className="grid grid-cols-[10rem_1fr_4rem] items-center gap-2">
                <span className="truncate font-mono">{tokenLabel(t.token_id, names)}</span>
                <span className="h-3 rounded bg-blue-700" style={{ width: `${Math.max(1, 100 * t.probability)}%` }} />
                <span className="text-right font-mono">{(100 * t.probability).toFixed(2)}%</span>
              </li>
            ))}
          </ol>
        </section>
      ) : null}

      <section aria-labelledby="attention-heading">
        <h2 id="attention-heading" className="text-base font-semibold">
          Attention
        </h2>
        {active ? (
          <p className="text-sm">Attention maps are available when the run ends.</p>
        ) : attention.isError ? (
          <ErrorState title="Could not load attention maps" error={attention.error} />
        ) : !attention.data || attention.data.maps.length === 0 ? (
          <p className="text-sm">No attention maps were recorded for this run.</p>
        ) : !map ? (
          <p className="text-sm">No attention map was recorded for call {step?.call}; maps are kept for the first calls only.</p>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-3">
              <label className="text-sm">
                Module
                <select className={FIELD} value={map.module_path} onChange={(e) => setModule(e.target.value)}>
                  {modules.map((m) => (
                    <option key={m} value={m}>
                      {m || "(model)"}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm">
                Head
                <select className={FIELD} value={Math.min(head, map.heads - 1)} onChange={(e) => setHead(Number(e.target.value))}>
                  {Array.from({ length: map.heads }, (_, h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </select>
              </label>
              <p className="self-end text-xs text-stone-700">
                Call {map.call}: {map.query_length} query × {map.key_length} key positions.
                {attention.data.skipped_maps ? ` ${attention.data.skipped_maps} larger maps were not kept.` : ""}
              </p>
            </div>
            <AttentionHeatmap map={map} head={Math.min(head, map.heads - 1)} keyLabels={keyLabels} />
            <p className="mt-1 text-xs text-stone-700">
              Attention weights are measurements of this computation, not an explanation of the model&apos;s reasoning.
            </p>
          </>
        )}
      </section>
    </div>
  );
}
