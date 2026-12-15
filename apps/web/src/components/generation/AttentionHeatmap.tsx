"use client";

import { useState } from "react";
import type { AttentionMap } from "@/lib/generation";

const CELL = 22;

/** Single-hue scale: lighter is lower. The value is also in each cell's title. */
function shade(p: number | null): string {
  if (p === null) return "repeating-linear-gradient(45deg,#d6d3d1 0 3px,#fff 3px 6px)";
  const l = Math.round(98 - p * 68);
  return `hsl(221 83% ${l}%)`;
}

interface Props {
  map: AttentionMap;
  head: number;
  /** Token label per key position (index 0 = first token), when known. */
  keyLabels: string[] | null;
}

export function AttentionHeatmap({ map, head, keyLabels }: Props) {
  const [asTable, setAsTable] = useState(false);
  const rows = map.probabilities[head] ?? [];
  // Query rows are the last `query_length` positions of the key sequence.
  const offset = map.key_length - map.query_length;
  const label = (i: number) => keyLabels?.[i] ?? `pos ${i}`;
  return (
    <figure className="mt-2" data-testid="attention-heatmap">
      <figcaption className="flex items-center justify-between gap-2 text-xs text-stone-700">
        <span>
          Rows: query positions; columns: key positions. Darker means more attention. Hatched cells are fully masked
          rows. {map.source === "scaled_dot_product_attention" ? "Recomputed from scaled_dot_product_attention's inputs." : "Captured from softmax."}
        </span>
        <button type="button" className="shrink-0 rounded border border-stone-500 px-2 py-0.5" onClick={() => setAsTable(!asTable)}>
          {asTable ? "Show heatmap" : "Show as table"}
        </button>
      </figcaption>
      {asTable ? (
        <div className="mt-1 max-h-96 overflow-auto">
          <table className="font-mono text-[11px]" aria-label={`Attention probabilities, head ${head}`}>
            <thead>
              <tr>
                <th />
                {Array.from({ length: map.key_length }, (_, k) => (
                  <th key={k} className="px-1 font-medium">
                    {label(k)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, q) => (
                <tr key={q}>
                  <th className="px-1 text-left font-medium">{label(q + offset)}</th>
                  {row.map((p, k) => (
                    <td key={k} className="px-1 text-right">
                      {p === null ? "—" : p.toFixed(3)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="mt-1 max-h-[32rem] overflow-auto">
          <div
            role="img"
            aria-label={`Attention heatmap for head ${head}: ${map.query_length} query by ${map.key_length} key positions`}
            className="grid w-max"
            style={{ gridTemplateColumns: `8rem repeat(${map.key_length}, ${CELL}px)` }}
          >
            <span />
            {Array.from({ length: map.key_length }, (_, k) => (
              <span key={k} className="h-20 truncate text-[10px] [writing-mode:vertical-rl]" title={label(k)}>
                {label(k)}
              </span>
            ))}
            {rows.map((row, q) => (
              <div key={q} className="contents">
                <span className="truncate pr-1 text-right text-[10px] leading-[22px]" title={label(q + offset)}>
                  {label(q + offset)}
                </span>
                {row.map((p, k) => (
                  <span
                    key={k}
                    data-p={p ?? ""}
                    title={`${label(q + offset)} → ${label(k)}: ${p === null ? "masked" : p.toFixed(4)}`}
                    style={{ width: CELL, height: CELL, background: shade(p) }}
                    className="border border-white"
                  />
                ))}
              </div>
            ))}
          </div>
        </div>
      )}
    </figure>
  );
}
