import type { ReactNode } from "react";
import { ApiRequestError } from "@/lib/api";

export function LoadingState({ label }: { label: string }) {
  return (
    <div role="status" aria-live="polite" className="flex items-center gap-2 p-6 text-sm text-stone-700">
      <span aria-hidden="true" className="inline-block h-3 w-3 animate-spin rounded-full border-2 border-stone-400 border-t-transparent motion-reduce:animate-none" />
      {label}
    </div>
  );
}

export function ErrorState({ title, error, onRetry }: { title: string; error: unknown; onRetry?: () => void }) {
  const apiError = error instanceof ApiRequestError ? error : undefined;
  const message = error instanceof Error ? error.message : "Unknown error.";
  return (
    <div role="alert" className="m-4 rounded-md border-2 border-red-700 bg-red-50 p-4 text-sm text-red-950">
      <p className="font-semibold">
        <span aria-hidden="true">✕ </span>
        {title}
      </p>
      <p className="mt-1">{message}</p>
      {apiError ? (
        <p className="mt-1 font-mono text-xs">
          HTTP {apiError.status || "—"} · {apiError.code}
          {apiError.requestId ? ` · request ${apiError.requestId}` : ""}
        </p>
      ) : null}
      {onRetry ? (
        <button type="button" onClick={onRetry} className="mt-3 rounded border border-red-800 bg-white px-3 py-1 font-medium hover:bg-red-100">
          Retry
        </button>
      ) : null}
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="m-4 rounded-md border-2 border-dashed border-stone-400 p-6 text-sm text-stone-800">
      <p className="font-semibold">{title}</p>
      {children ? <div className="mt-1">{children}</div> : null}
    </div>
  );
}
