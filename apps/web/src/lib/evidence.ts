import type { EdgeType, EvidenceKind } from "@neural-observatory/frontend-types";

// Every evidence kind has a text label and a glyph; colour is only a third cue.
export const EVIDENCE: Record<EvidenceKind, { label: string; short: string; glyph: string; tone: string; description: string }> = {
  static: { label: "Static", short: "STATIC", glyph: "§", tone: "bg-sky-100 text-sky-900 border-sky-400", description: "Found by reading source code without running it." },
  structural: { label: "Structural", short: "STRUCT", glyph: "▦", tone: "bg-indigo-100 text-indigo-900 border-indigo-400", description: "Observed by inspecting an instantiated model's modules." },
  traced: { label: "Traced", short: "TRACED", glyph: "↯", tone: "bg-violet-100 text-violet-900 border-violet-400", description: "Captured by graph tracing (FX or torch.export)." },
  runtime: { label: "Runtime", short: "RUNTIME", glyph: "▶", tone: "bg-emerald-100 text-emerald-900 border-emerald-500", description: "Observed while the model ran." },
  inferred: { label: "Inferred", short: "INFERRED", glyph: "≈", tone: "bg-amber-100 text-amber-950 border-amber-500 border-dashed", description: "Inferred, not observed. Treat as a hypothesis." },
  user_defined: { label: "User-defined", short: "USER", glyph: "✎", tone: "bg-stone-100 text-stone-900 border-stone-400", description: "Stated by a user, not captured." },
};

export const EDGE_STYLE: Record<EdgeType, { label: string; dash?: string; width: number }> = {
  data: { label: "data", width: 1.5 },
  residual: { label: "residual", dash: "8 4", width: 2 },
  control: { label: "control", dash: "2 4", width: 1.5 },
  parameter: { label: "parameter", dash: "12 3 2 3", width: 1.5 },
};
