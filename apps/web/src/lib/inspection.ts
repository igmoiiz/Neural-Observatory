import type { Discovery, DiscoveryReport } from "./api-types";

// Helpers for the inspection form. They only prefill what the scan found in the
// source; anything the scan cannot know is left for the user to fill in.

export const DTYPES = ["int64", "float32", "int32", "float16", "bfloat16", "bool"] as const;

export interface ModelChoice {
  discovery: Discovery;
  /** Not built by another class the scan found, so likely a whole model. */
  isRoot: boolean;
  inTests: boolean;
}

export function modelChoices(report: DiscoveryReport): ModelChoice[] {
  return report.discoveries
    .filter((d) => d.kind === "model_class")
    .map((discovery) => ({
      discovery,
      isRoot: discovery.details.used_as_submodule !== true,
      inTests: discovery.details.in_tests === true,
    }))
    .sort((a, b) => Number(a.inTests) - Number(b.inTests) || Number(b.isRoot) - Number(a.isRoot));
}

export interface InitParameter {
  name: string;
  annotation: string | null;
}

export function initParameters(discovery: Discovery): InitParameter[] {
  const raw = discovery.details.init_parameters;
  return Array.isArray(raw) ? (raw as InitParameter[]) : [];
}

export function configFiles(report: DiscoveryReport): string[] {
  return report.discoveries.filter((d) => d.kind === "config_file").map((d) => d.source.path);
}

/**
 * Argument skeleton. A parameter annotated with a config class the scan found
 * exactly once becomes a `$construct`; every other parameter is left out, since
 * the scan does not know its value.
 */
export function argumentTemplate(
  report: DiscoveryReport,
  discovery: Discovery,
  config?: { file: string; key: string },
): Record<string, unknown> {
  const fromFile = config?.file ? { $config: { file: config.file, ...(config.key ? { key: config.key } : {}) } } : undefined;
  const out: Record<string, unknown> = {};
  for (const { name, annotation } of initParameters(discovery)) {
    const wanted = annotation?.split(".").at(-1);
    const matches = report.discoveries.filter((d) => d.kind === "config_class" && d.name === wanted);
    if (matches.length !== 1) continue;
    out[name] = {
      $construct: { source_path: matches[0]!.source.path, class_name: matches[0]!.name, arguments: fromFile ?? {} },
    };
  }
  return Object.keys(out).length === 0 && fromFile ? fromFile : out;
}

export function parseShape(text: string): number[] | null {
  const parts = text.split(/[\s,x×]+/).filter(Boolean);
  const dims = parts.map(Number);
  return dims.length > 0 && dims.every((d) => Number.isInteger(d) && d >= 1) ? dims : null;
}

export function parseArguments(text: string): Record<string, unknown> | null {
  try {
    const value: unknown = JSON.parse(text);
    return typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}
