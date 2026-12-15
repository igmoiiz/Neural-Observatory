import type { ActivationPayload, DiscoveryReport, MetricValue, RunEvent } from "./api-types";

/** Scripts a training run may start: training scripts first, then other entry points. */
export function trainingScripts(report: DiscoveryReport): { path: string; kind: string }[] {
  const order = ["training_script", "entry_point"];
  const seen = new Set<string>();
  return report.discoveries
    .filter((d) => order.includes(d.kind))
    .sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind))
    .filter((d) => (seen.has(d.source.path) ? false : (seen.add(d.source.path), true)))
    .map((d) => ({ path: d.source.path, kind: d.kind }));
}

/**
 * Split a command line into arguments: whitespace separates, double quotes group,
 * a backslash escapes a quote. Returns null for an unclosed quote. No shell runs.
 */
export function splitArguments(text: string): string[] | null {
  const out: string[] = [];
  let current = "";
  let quoted = false;
  let started = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i]!;
    if (c === "\\" && text[i + 1] === '"') {
      current += '"';
      started = true;
      i++;
    } else if (c === '"') {
      quoted = !quoted;
      started = true;
    } else if (!quoted && /\s/.test(c)) {
      if (started) out.push(current);
      current = "";
      started = false;
    } else {
      current += c;
      started = true;
    }
  }
  if (quoted) return null;
  if (started) out.push(current);
  return out;
}

export const METRIC_LABELS: Record<string, string> = {
  backward_value: "Value .backward() was called on",
  lr: "Learning rate used by the step",
  grad_norm_at_step: "Gradient norm applied (after any clipping)",
  step_seconds: "Seconds per step",
};

export interface MetricPoint {
  step: number;
  value: number | null;
  /** Set when the reported value was NaN or infinite; the chart leaves a gap. */
  nonFinite?: "nan" | "inf" | "-inf";
}

export function metricSeries(events: RunEvent[], name: string): MetricPoint[] {
  return events.flatMap((e): MetricPoint[] => {
    const metrics = e.payload.metrics as Record<string, MetricValue> | undefined;
    const value = metrics?.[name];
    if (value === undefined) return [];
    const step = e.payload.step as number;
    return typeof value === "number" ? [{ step, value }] : [{ step, value: null, nonFinite: value }];
  });
}

export function anySampled(events: RunEvent[]): boolean {
  return events.some((e) => e.payload.sampled === true);
}

/** Latest summary per module path, in the order modules first reported. */
export function latestActivations(events: RunEvent[]): ActivationPayload[] {
  const latest = new Map<string, ActivationPayload>();
  for (const e of events) {
    const payload = e.payload as unknown as ActivationPayload;
    latest.set(payload.module_path, payload);
  }
  return [...latest.values()];
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  if (value === 0) return "0";
  const abs = Math.abs(value);
  return abs >= 1e4 || abs < 1e-3 ? value.toExponential(3) : value.toPrecision(4);
}
