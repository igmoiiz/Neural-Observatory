import type { RunEvent } from "./api-types";

export interface CacheTensor {
  path: string;
  shape: (number | string | null)[];
  dtype: string;
  bytes: number;
}

export interface GenerationStep {
  call: number;
  input_shape?: (number | string | null)[] | null;
  last_input_ids: number[];
  cache_tensors: CacheTensor[];
  top: { token_id: number; probability: number }[];
  non_finite_logits?: boolean;
}

export interface AttentionMap {
  call: number;
  module_path: string;
  source: string;
  heads: number;
  query_length: number;
  key_length: number;
  probabilities: (number | null)[][][];
}

export interface AttentionArtifact {
  maps: AttentionMap[];
  skipped_maps: number;
}

export function generationSteps(events: RunEvent[]): GenerationStep[] {
  return events.map((e) => e.payload as unknown as GenerationStep);
}

export function inputLength(step: GenerationStep): number | null {
  const last = step.input_shape?.at(-1);
  return typeof last === "number" ? last : null;
}

export function cacheBytes(step: GenerationStep): number {
  return step.cache_tensors.reduce((sum, t) => sum + t.bytes, 0);
}

/**
 * The token sequence the model saw, when the calls make it certain: the first
 * call's full input, then one new token per call (a KV cache) or a sequence that
 * grows by exactly one (no cache). Otherwise null; positions are then unlabeled.
 */
export function observedSequence(steps: GenerationStep[]): number[] | null {
  const first = steps[0];
  if (!first || inputLength(first) !== first.last_input_ids.length) return null;
  const sequence = [...first.last_input_ids];
  let previous = sequence.length;
  for (const step of steps.slice(1)) {
    const length = inputLength(step);
    const last = step.last_input_ids.at(-1);
    if (last === undefined || length === null) return null;
    if (length === 1 || length === previous + 1) sequence.push(last);
    else return null;
    previous = length === 1 ? previous + 1 : length;
  }
  return sequence;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / 1024 ** 2).toFixed(2)} MiB`;
}

export function tokenLabel(id: number, labels: Record<string, string>): string {
  const label = labels[String(id)];
  return label === undefined ? `#${id}` : `${JSON.stringify(label)} #${id}`;
}
