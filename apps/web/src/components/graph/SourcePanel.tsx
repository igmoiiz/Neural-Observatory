"use client";

import type { SourceRef } from "@neural-observatory/frontend-types";
import { useEffect, useRef, useState } from "react";
import { useSource } from "@/lib/queries";
import { ErrorState, LoadingState } from "../states";

export function formatSource(source: SourceRef): string {
  const end = source.line_end != null && source.line_end !== source.line_start ? `–${source.line_end}` : "";
  const line = source.line_start != null ? `:${source.line_start}${end}` : "";
  return `${source.path}${line}${source.column != null ? ` col ${source.column}` : ""}`;
}

function SourceCode({ recordId, source }: { recordId: string; source: SourceRef }) {
  const query = useSource(recordId, source.path);
  const first = useRef<HTMLLIElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const text = query.data?.text;
  useEffect(() => {
    // Scroll only inside the box, never the page.
    if (first.current && box.current) box.current.scrollTop = Math.max(0, first.current.offsetTop - 48);
  }, [text]);

  if (query.isPending) return <LoadingState label="Loading source…" />;
  if (query.isError) return <ErrorState title="Could not load source" error={query.error} onRetry={() => query.refetch()} />;
  const from = source.line_start ?? 0;
  const to = source.line_end ?? from;
  return (
    <>
      {query.data.changed_since_capture ? (
        <p role="status" className="my-1 rounded border border-amber-600 bg-amber-50 px-2 py-1 text-xs text-amber-950">
          <span aria-hidden="true">⚠ </span>This file changed after the capture, so the highlighted lines may be wrong.
        </p>
      ) : null}
      <div
        ref={box}
        tabIndex={0}
        role="region"
        aria-label={`Source of ${source.path}`}
        data-testid="source-code"
        className="relative mt-1 max-h-96 overflow-auto rounded border border-stone-300 bg-white font-mono text-[11px] leading-5"
      >
        <ol className="w-max min-w-full">
          {query.data.text.split("\n").map((line, i) => {
            const n = i + 1;
            const marked = n >= from && n <= to;
            return (
              <li
                key={n}
                ref={n === from ? first : undefined}
                data-marked={marked || undefined}
                className={`flex whitespace-pre ${marked ? "border-l-4 border-blue-700 bg-blue-50" : "border-l-4 border-transparent"}`}
              >
                <span aria-hidden="true" className="w-10 shrink-0 select-none pr-2 text-right text-stone-500">
                  {n}
                </span>
                <code>{line || " "}</code>
              </li>
            );
          })}
        </ol>
      </div>
    </>
  );
}

/** Source location with an expandable view of the file. Nothing is fetched until opened. */
export function SourceLink({ recordId, source }: { recordId?: string; source: SourceRef }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="pt-0.5 text-sm">
      <span className="text-stone-600">Source </span>
      <span className="break-all font-mono text-xs">{formatSource(source)}</span>
      {recordId ? (
        <>
          {" "}
          <button type="button" aria-expanded={open} className="text-xs text-blue-800 underline" onClick={() => setOpen(!open)}>
            {open ? "Hide source" : "View source"}
          </button>
          {open ? <SourceCode recordId={recordId} source={source} /> : null}
        </>
      ) : null}
    </div>
  );
}
