"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/lib/api";
import type { Discovery, DiscoveryReport, Disclosure, InspectionRequest } from "@/lib/api-types";
import { argumentTemplate, configFiles, DTYPES, initParameters, parseArguments, parseShape } from "@/lib/inspection";
import { useCapabilities, useInterpreters } from "@/lib/queries";
import { ErrorState } from "../states";
import { ApprovalReview } from "./ApprovalReview";
import { RunStatus } from "./RunStatus";
import { FIELD, PRIMARY } from "./ui";

const OTHER = "__other__";

interface Reviewed {
  request: InspectionRequest;
  disclosure: Disclosure;
}

export function InspectForm({ projectId, report, discovery }: { projectId: string; report: DiscoveryReport; discovery: Discovery }) {
  const interpreters = useInterpreters(projectId);
  const capabilities = useCapabilities();
  const [picked, setPicked] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [config, setConfig] = useState({ file: "", key: "" });
  const [args, setArgs] = useState(() => JSON.stringify(argumentTemplate(report, discovery), null, 2));
  const [shape, setShape] = useState("");
  const [dtype, setDtype] = useState<string>("int64");
  const [device, setDevice] = useState<"meta" | "cpu">("meta");
  const [shown, setShown] = useState<Reviewed | null>(null);
  const [runId, setRunId] = useState<string | null>(null);

  const candidates = interpreters.data ?? [];
  const choice = picked ?? candidates[0]?.path ?? OTHER;
  const interpreter = choice === OTHER ? typed.trim() : choice;
  const parsedArgs = parseArguments(args);
  const dims = shape.trim() ? parseShape(shape) : [];
  const parameters = initParameters(discovery);
  const files = configFiles(report);

  const preview = useMutation({
    mutationFn: async (): Promise<Reviewed> => {
      const request: InspectionRequest = {
        task: "structural_inspection",
        interpreter,
        network: capabilities.data?.network_block === "enforced" ? "blocked" : "unrestricted",
        inspection: {
          source_path: discovery.source.path,
          class_name: discovery.name,
          arguments: parsedArgs ?? {},
          inputs: dims && dims.length > 0 ? [{ shape: dims, dtype }] : [],
          device,
        },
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
    onSuccess: (id) => {
      setRunId(id);
      setShown(null);
    },
  });

  /** Any change makes an earlier review stale. */
  const changed = () => {
    setShown(null);
    preview.reset();
    run.reset();
  };
  const applyConfig = (next: { file: string; key: string }) => {
    setConfig(next);
    setArgs(JSON.stringify(argumentTemplate(report, discovery, next), null, 2));
    changed();
  };
  const ready = interpreter !== "" && parsedArgs !== null && dims !== null && capabilities.data !== undefined;

  return (
    <div className="my-3 border-t border-stone-200 pt-3">
      <form
        className="text-sm"
        onSubmit={(e) => {
          e.preventDefault();
          setRunId(null);
          preview.mutate();
        }}
      >
        {/* Locked while previewing so the review always matches what is in the form. */}
        <fieldset disabled={preview.isPending || run.isPending} className="space-y-3">
          <label className="block">
            Python environment (must have this project&apos;s PyTorch installed)
            <select
              className={FIELD}
              value={choice}
              onChange={(e) => {
                setPicked(e.target.value);
                changed();
              }}
            >
              {candidates.map((c) => (
                <option key={c.path} value={c.path}>
                  {c.venv_dir} (Python {c.version ?? "version unknown"})
                </option>
              ))}
              <option value={OTHER}>Other interpreter…</option>
            </select>
          </label>
          {choice === OTHER ? (
            <label className="block">
              Full path to python
              <input
                className={`${FIELD} font-mono`}
                value={typed}
                spellCheck={false}
                onChange={(e) => {
                  setTyped(e.target.value);
                  changed();
                }}
              />
            </label>
          ) : null}

          {files.length > 0 ? (
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block">
                Take arguments from a config file
                <select className={FIELD} value={config.file} onChange={(e) => applyConfig({ ...config, file: e.target.value })}>
                  <option value="">None</option>
                  {files.map((f) => (
                    <option key={f}>{f}</option>
                  ))}
                </select>
              </label>
              <label className="block">
                Section in that file (empty for the whole file)
                <input
                  className={`${FIELD} font-mono`}
                  value={config.key}
                  disabled={!config.file}
                  spellCheck={false}
                  onChange={(e) => applyConfig({ ...config, key: e.target.value })}
                />
              </label>
            </div>
          ) : null}
          <label className="block">
            Constructor arguments (JSON)
            <textarea
              className={`${FIELD} font-mono text-xs`}
              rows={Math.min(14, args.split("\n").length + 1)}
              value={args}
              spellCheck={false}
              aria-invalid={parsedArgs === null}
              onChange={(e) => {
                setArgs(e.target.value);
                changed();
              }}
            />
          </label>
          {parsedArgs === null ? <p className="text-red-900">This is not a valid JSON object.</p> : null}
          <p className="text-xs text-stone-700">
            {parameters.length > 0
              ? `${discovery.name} takes: ${parameters.map((p) => (p.annotation ? `${p.name}: ${p.annotation}` : p.name)).join(", ")}`
              : `The scan found no constructor parameters for ${discovery.name}.`}
          </p>

          <div className="grid gap-3 sm:grid-cols-3">
            <label className="block">
              Example input shape
              <input
                className={`${FIELD} font-mono`}
                value={shape}
                placeholder="1, 16"
                aria-invalid={dims === null}
                onChange={(e) => {
                  setShape(e.target.value);
                  changed();
                }}
              />
            </label>
            <label className="block">
              Input type
              <select
                className={FIELD}
                value={dtype}
                onChange={(e) => {
                  setDtype(e.target.value);
                  changed();
                }}
              >
                {DTYPES.map((d) => (
                  <option key={d}>{d}</option>
                ))}
              </select>
            </label>
            <label className="block">
              Weights
              <select
                className={FIELD}
                value={device}
                onChange={(e) => {
                  setDevice(e.target.value as "meta" | "cpu");
                  changed();
                }}
              >
                <option value="meta">Shapes only (no memory used)</option>
                <option value="cpu">Real weights on CPU</option>
              </select>
            </label>
          </div>
          {dims === null ? <p className="text-red-900">Use whole numbers of 1 or more, such as 1, 16.</p> : null}
          {dims?.length === 0 ? (
            <p className="text-xs text-stone-700">
              Without an input shape you get the layers and parameters, but no data flow or shapes.
            </p>
          ) : null}
          <button type="submit" className={PRIMARY} disabled={!ready}>
            {preview.isPending ? "Checking…" : "Review what will run"}
          </button>
        </fieldset>
      </form>
      {interpreters.isError ? (
        <ErrorState title="Could not look for environments" error={interpreters.error} onRetry={() => interpreters.refetch()} />
      ) : null}
      {capabilities.isError ? (
        <ErrorState title="Could not check isolation" error={capabilities.error} onRetry={() => capabilities.refetch()} />
      ) : null}
      {preview.isError ? <ErrorState title="This cannot be run" error={preview.error} /> : null}
      {shown ? (
        <ApprovalReview disclosure={shown.disclosure} busy={run.isPending} onApprove={() => run.mutate(shown)} onCancel={changed} />
      ) : null}
      {run.isError ? <ErrorState title="The run did not start" error={run.error} /> : null}
      {runId ? <RunStatus runId={runId} projectId={projectId} /> : null}
    </div>
  );
}
