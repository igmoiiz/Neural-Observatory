"use client";

import { createContext, useContext } from "react";

export const ToggleContext = createContext<(id: string) => void>(() => {});

/** Opens or closes a block. `nodrag nopan` keeps React Flow from eating the click. */
export function ToggleButton({ id, name, expanded, hidden }: { id: string; name: string; expanded: boolean; hidden: number }) {
  const toggle = useContext(ToggleContext);
  return (
    <button
      type="button"
      aria-expanded={expanded}
      aria-label={expanded ? `Collapse ${name}` : `Expand ${name}, ${hidden} inside`}
      className="nodrag nopan pointer-events-auto shrink-0 rounded border border-stone-500 bg-white px-1.5 text-[11px] font-semibold leading-5 text-stone-900 hover:bg-stone-200"
      onClick={(e) => {
        e.stopPropagation();
        toggle(id);
      }}
      onKeyDown={(e) => e.stopPropagation()}
    >
      <span aria-hidden="true">{expanded ? "−" : `+ ${hidden}`}</span>
    </button>
  );
}
