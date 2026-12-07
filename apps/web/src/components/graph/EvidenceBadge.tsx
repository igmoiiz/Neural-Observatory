import type { EvidenceKind } from "@neural-observatory/frontend-types";
import { EVIDENCE } from "@/lib/evidence";

/** Text + glyph + colour, so evidence never depends on colour alone. */
export function EvidenceBadge({ kind, size = "sm" }: { kind: EvidenceKind; size?: "sm" | "md" }) {
  const e = EVIDENCE[kind];
  const pad = size === "sm" ? "px-1.5 py-0 text-[10px]" : "px-2 py-0.5 text-xs";
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border font-semibold tracking-wide ${pad} ${e.tone}`}
      title={`${e.label} evidence: ${e.description}`}
      data-evidence={kind}
    >
      <span aria-hidden="true">{e.glyph}</span>
      {size === "sm" ? e.short : e.label}
    </span>
  );
}

export function EvidenceBadges({ kinds }: { kinds: EvidenceKind[] }) {
  return (
    <span className="flex flex-wrap gap-1" aria-label={`Evidence: ${kinds.map((k) => EVIDENCE[k].label).join(", ")}`}>
      {kinds.map((k) => (
        <EvidenceBadge key={k} kind={k} />
      ))}
    </span>
  );
}
