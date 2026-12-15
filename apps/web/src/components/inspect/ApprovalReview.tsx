import type { ReactNode } from "react";
import type { Disclosure } from "@/lib/api-types";
import { PRIMARY, SECONDARY } from "./ui";

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[8rem_1fr] gap-2 py-1">
      <dt className="text-stone-700">{label}</dt>
      <dd className="min-w-0 break-words">{children}</dd>
    </div>
  );
}

interface ReviewProps {
  disclosure: Disclosure;
  busy: boolean;
  onApprove: () => void;
  onCancel: () => void;
}

/** Everything the API disclosed, before anything runs. Nothing is pre-approved. */
export function ApprovalReview({ disclosure: d, busy, onApprove, onCancel }: ReviewProps) {
  const recipe = d.config.recipe;
  const training = d.config.training ?? d.config.generation;
  return (
    <section
      aria-labelledby="review-heading"
      data-testid="approval-review"
      className="mt-4 rounded-md border-2 border-amber-600 bg-white p-4 text-sm"
    >
      <h3 id="review-heading" className="text-base font-semibold">
        Review before running
      </h3>
      <p className="mt-1">{d.task_description}</p>
      <ul className="mt-2 list-disc space-y-1 rounded bg-amber-50 p-2 pl-7 text-amber-950" aria-label="Warnings">
        {d.warnings.map((w) => (
          <li key={w}>{w}</li>
        ))}
      </ul>
      <dl className="mt-2 divide-y divide-stone-200">
        {recipe ? (
          <>
            <Row label="Model">
              <code className="text-xs">
                {recipe.module}.{recipe.class_name}
              </code>{" "}
              on {recipe.device === "meta" ? "the meta device (no weights)" : recipe.device}
            </Row>
            <Row label="Arguments">
              <pre className="max-h-60 overflow-auto whitespace-pre-wrap break-all text-xs">
                {JSON.stringify(recipe.arguments, null, 2)}
              </pre>
            </Row>
            <Row label="Example inputs">
              <code className="text-xs">{JSON.stringify(recipe.inputs)}</code>
            </Row>
          </>
        ) : null}
        {training ? (
          <>
            <Row label="Script">
              <code className="text-xs">{training.script_path}</code>
            </Row>
            <Row label="Arguments">
              {training.arguments.length === 0
                ? "none"
                : training.arguments.map((a, i) => (
                    <code key={i} className="mr-1 rounded bg-stone-100 px-1 text-xs">
                      {a}
                    </code>
                  ))}
            </Row>
            <Row label="Limit">
              {"stop_after_steps" in training
                ? `${training.stop_after_steps ?? "no"} optimizer steps`
                : `${training.max_model_calls ?? "no"} model calls`}
            </Row>
          </>
        ) : null}
        <Row label="Python">
          <code className="text-xs">{d.config.interpreter}</code>
        </Row>
        <Row label="Folder">
          <code className="text-xs">{d.config.working_dir}</code>
        </Row>
        <Row label="Network">{d.network}</Row>
        <Row label="Limits">
          {Object.entries(d.limits)
            .map(([k, v]) => `${k}: ${v}`)
            .join(" · ")}
        </Row>
        <Row label="Files">{d.files_accessed}</Row>
        <Row label="Recorded">{d.telemetry_collected}</Row>
      </dl>
      <details className="mt-2 text-xs">
        <summary className="cursor-pointer">Full command and environment</summary>
        <code className="mt-1 block break-all">{d.command_line}</code>
        <p className="mt-1">Environment variables: {d.environment_variables.join(", ")}</p>
        <p className="mt-1 break-all">Configuration hash: {d.config_hash}</p>
      </details>
      <div className="mt-4 flex gap-3">
        <button type="button" className={PRIMARY} disabled={busy} onClick={onApprove}>
          {busy ? "Starting…" : "Approve and run this code"}
        </button>
        <button type="button" className={SECONDARY} disabled={busy} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </section>
  );
}
