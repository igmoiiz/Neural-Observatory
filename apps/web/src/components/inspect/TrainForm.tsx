"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import type { Disclosure, DiscoveryReport, GenerationRequest, TrainingRequest } from "@/lib/api-types";
import { useCapabilities, useInterpreters } from "@/lib/queries";
import { splitArguments, trainingScripts } from "@/lib/training";
import { ErrorState } from "../states";
import { ApprovalReview } from "./ApprovalReview";
import { chosenInterpreter, InterpreterSelect } from "./InterpreterSelect";
import { FIELD, PRIMARY } from "./ui";

interface Reviewed {
  request: TrainingRequest | GenerationRequest;
  disclosure: Disclosure;
}

export type ScriptMode = "training" | "generation";

/** Run one of the project's scripts under observation: training telemetry or generation tracing. */
export function TrainForm({ projectId, report, mode = "training" }: { projectId: string; report: DiscoveryReport; mode?: ScriptMode }) {
  const scripts = trainingScripts(report);
  const interpreters = useInterpreters(projectId);
  const capabilities = useCapabilities();
  const router = useRouter();
  const client = useQueryClient();
  const [picked, setPicked] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [script, setScript] = useState(scripts[0]?.path ?? "");
  const [argsText, setArgsText] = useState("");
  const [limit, setLimit] = useState("100");
  const [every, setEvery] = useState("50");
  const [minutes, setMinutes] = useState("10");
  const [gpu, setGpu] = useState(false);
  const [calls, setCalls] = useState("64");
  const [attentionCalls, setAttentionCalls] = useState("4");
  const [vocab, setVocab] = useState("");
  const generating = mode === "generation";
  const [shown, setShown] = useState<Reviewed | null>(null);

  const interpreter = chosenInterpreter(interpreters.data, picked, typed).path;
  const args = splitArguments(argsText);
  const steps = (generating ? calls : limit).trim() === "" ? null : Number(generating ? calls : limit);
  const stepsValid = steps === null || (Number.isInteger(steps) && steps >= 1);
  const everyValue = Number(generating ? attentionCalls : every);
  const timeout = Number(minutes) * 60;
  const ready =
    script !== "" && interpreter !== "" && args !== null && stepsValid && Number.isInteger(everyValue) &&
    everyValue >= (generating ? 0 : 1) && Number.isInteger(timeout) && timeout >= 60 && timeout <= 3600 && capabilities.data !== undefined;

  const preview = useMutation({
    mutationFn: async (): Promise<Reviewed> => {
      const network = capabilities.data?.network_block === "enforced" ? "blocked" : "unrestricted";
      const request: TrainingRequest | GenerationRequest = generating
        ? {
            task: "generation_trace",
            interpreter,
            network,
            timeout_seconds: timeout,
            generation: {
              script_path: script,
              arguments: args ?? [],
              max_model_calls: steps,
              attention_calls: everyValue,
              top_k: 10,
              allow_gpu: gpu,
              vocab_file: vocab.trim() || null,
            },
          }
        : {
            task: "training_run",
            interpreter,
            network,
            timeout_seconds: timeout,
            training: { script_path: script, arguments: args ?? [], stop_after_steps: steps, activation_every: everyValue, allow_gpu: gpu },
          };
      return { request, disclosure: await api.previewApproval(projectId, request) };
    },
    onSuccess: setShown,
  });
  const run = useMutation({
    mutationFn: async (reviewed: Reviewed) => {
      const approval = await api.approve(projectId, reviewed.request, reviewed.disclosure.config_hash);
      const created = await api.createRun(approval.id);
      await api.startRun(created.id);
      return created.id;
    },
    onSuccess: async (runId) => {
      await client.invalidateQueries({ queryKey: ["runs", projectId] });
      router.push(`/runs/${encodeURIComponent(runId)}`);
    },
  });
  const changed = () => {
    setShown(null);
    preview.reset();
    run.reset();
  };
  const field = (setter: (v: string) => void) => (e: { target: { value: string } }) => {
    setter(e.target.value);
    changed();
  };

  if (scripts.length === 0) {
    return <p className="mt-2 text-sm">The scan found no training scripts or entry points to run.</p>;
  }
  return (
    <div className="mt-3 rounded-md border border-stone-300 bg-white p-4">
      <form
        className="text-sm"
        onSubmit={(e) => {
          e.preventDefault();
          preview.mutate();
        }}
      >
        <fieldset disabled={preview.isPending || run.isPending} className="space-y-3">
          <InterpreterSelect
            projectId={projectId}
            picked={picked}
            typed={typed}
            onPick={(v) => {
              setPicked(v);
              changed();
            }}
            onType={(v) => {
              setTyped(v);
              changed();
            }}
          />
          <label className="block">
            Script
            <select className={`${FIELD} font-mono`} value={script} onChange={field(setScript)}>
              {scripts.map((s) => (
                <option key={s.path} value={s.path}>
                  {s.path} {s.kind === "training_script" ? "(training script)" : "(entry point)"}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            Arguments for the script
            <input
              className={`${FIELD} font-mono`}
              value={argsText}
              placeholder="--config configs/debug.yaml --steps 20"
              spellCheck={false}
              aria-invalid={args === null}
              onChange={field(setArgsText)}
            />
          </label>
          {args === null ? <p className="text-red-900">A quote is not closed.</p> : null}
          {args && args.length > 0 ? (
            <p className="text-xs text-stone-700">
              Passed as {args.length} separate argument{args.length === 1 ? "" : "s"} (no shell):{" "}
              {args.map((a, i) => (
                <code key={i} className="mr-1 rounded bg-stone-100 px-1">
                  {a}
                </code>
              ))}
            </p>
          ) : null}
          {generating ? (
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="block">
              Stop after model calls (empty: no limit)
              <input className={FIELD} value={calls} inputMode="numeric" aria-invalid={!stepsValid} onChange={field(setCalls)} />
            </label>
            <label className="block">
              Keep attention maps for the first N calls
              <input className={FIELD} value={attentionCalls} inputMode="numeric" onChange={field(setAttentionCalls)} />
            </label>
            <label className="block">
              Time limit (minutes, 1–60)
              <input className={FIELD} value={minutes} inputMode="numeric" onChange={field(setMinutes)} />
            </label>
            <label className="block sm:col-span-3">
              Vocabulary JSON for token labels (optional, path in the project)
              <input className={`${FIELD} font-mono`} value={vocab} placeholder="tokenizer/vocab.json" spellCheck={false} onChange={field(setVocab)} />
            </label>
          </div>
          ) : (
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="block">
              Stop after optimizer steps (empty: no limit)
              <input className={FIELD} value={limit} inputMode="numeric" aria-invalid={!stepsValid} onChange={field(setLimit)} />
            </label>
            <label className="block">
              Activation snapshot every N steps
              <input className={FIELD} value={every} inputMode="numeric" onChange={field(setEvery)} />
            </label>
            <label className="block">
              Time limit (minutes, 1–60)
              <input className={FIELD} value={minutes} inputMode="numeric" onChange={field(setMinutes)} />
            </label>
          </div>
          )}
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={gpu}
              onChange={(e) => {
                setGpu(e.target.checked);
                changed();
              }}
            />
            Allow the GPU (its memory is not limited)
          </label>
          <p className="text-xs text-stone-700">
            The {generating ? "call" : "step"} limit stops the script cleanly. Stop and the time limit end it at once,
            which can leave a file half written.
          </p>
          <button type="submit" className={PRIMARY} disabled={!ready}>
            {preview.isPending ? "Checking…" : "Review what will run"}
          </button>
        </fieldset>
      </form>
      {preview.isError ? <ErrorState title="This cannot be run" error={preview.error} /> : null}
      {shown ? (
        <ApprovalReview disclosure={shown.disclosure} busy={run.isPending} onApprove={() => run.mutate(shown)} onCancel={changed} />
      ) : null}
      {run.isError ? <ErrorState title="The run did not start" error={run.error} /> : null}
    </div>
  );
}
