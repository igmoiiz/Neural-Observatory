"use client";

import { useInterpreters } from "@/lib/queries";
import { ErrorState } from "../states";
import { FIELD } from "./ui";

export const OTHER_INTERPRETER = "__other__";

interface Props {
  projectId: string;
  picked: string | null;
  typed: string;
  onPick: (value: string) => void;
  onType: (value: string) => void;
}

/** The chosen interpreter path ("" until one is chosen or typed). */
export function chosenInterpreter(candidates: { path: string }[] | undefined, picked: string | null, typed: string) {
  const choice = picked ?? candidates?.[0]?.path ?? OTHER_INTERPRETER;
  return { choice, path: choice === OTHER_INTERPRETER ? typed.trim() : choice };
}

export function InterpreterSelect({ projectId, picked, typed, onPick, onType }: Props) {
  const interpreters = useInterpreters(projectId);
  const { choice } = chosenInterpreter(interpreters.data, picked, typed);
  return (
    <>
      <label className="block">
        Python environment (must have this project&apos;s PyTorch installed)
        <select className={FIELD} value={choice} onChange={(e) => onPick(e.target.value)}>
          {(interpreters.data ?? []).map((c) => (
            <option key={c.path} value={c.path}>
              {c.venv_dir} (Python {c.version ?? "version unknown"})
            </option>
          ))}
          <option value={OTHER_INTERPRETER}>Other interpreter…</option>
        </select>
      </label>
      {choice === OTHER_INTERPRETER ? (
        <label className="block">
          Full path to python
          <input className={`${FIELD} font-mono`} value={typed} spellCheck={false} onChange={(e) => onType(e.target.value)} />
        </label>
      ) : null}
      {interpreters.isError ? (
        <ErrorState title="Could not look for environments" error={interpreters.error} onRetry={() => interpreters.refetch()} />
      ) : null}
    </>
  );
}
