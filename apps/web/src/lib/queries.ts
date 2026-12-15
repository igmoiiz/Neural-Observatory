"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, ApiRequestError } from "./api";
import type { RunEvent, RunOut, ScanOut } from "./api-types";
import { normalizeGraph } from "./graph";

export function useProjects() {
  return useInfiniteQuery({
    queryKey: ["projects"],
    queryFn: ({ pageParam }) => api.listProjects(pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
  });
}

export function useProject(projectId: string) {
  return useQuery({ queryKey: ["project", projectId], queryFn: () => api.getProject(projectId) });
}

export function useProjectGraphs(projectId: string) {
  return useInfiniteQuery({
    queryKey: ["project-graphs", projectId],
    queryFn: ({ pageParam }) => api.listGraphs(projectId, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
  });
}

const POLL_MS = 700;

/** Latest scan, or null when the project was never scanned. Polls while one is active. */
export function useScan(projectId: string) {
  return useQuery({
    queryKey: ["scan", projectId],
    queryFn: async (): Promise<ScanOut | null> => {
      try {
        return await api.getScan(projectId);
      } catch (error) {
        if (error instanceof ApiRequestError && error.code === "scan_not_found") return null;
        throw error;
      }
    },
    refetchInterval: (q) => (["queued", "running"].includes(q.state.data?.job.status ?? "") ? POLL_MS : false),
  });
}

export function isActive(run: RunOut): boolean {
  return ["created", "starting", "running"].includes(run.status);
}

export function useRun(runId: string) {
  return useQuery({
    queryKey: ["run", runId],
    queryFn: () => api.getRun(runId),
    refetchInterval: (q) => (q.state.data && isActive(q.state.data) ? POLL_MS : false),
  });
}

export function useRuns(projectId: string) {
  return useQuery({
    queryKey: ["runs", projectId],
    queryFn: () => api.listRuns(projectId),
    refetchInterval: (q) => (q.state.data?.some(isActive) ? POLL_MS : false),
  });
}

export function useOverlay(runId: string | null, graphRecordId: string) {
  return useQuery({
    queryKey: ["overlay", runId, graphRecordId],
    queryFn: () => api.getOverlay(runId!, graphRecordId),
    enabled: runId !== null,
  });
}

/**
 * Every event of one type, fetched incrementally with the replay cursor while the
 * run is active, then once more after it ends so nothing written last is missed.
 */
export function useRunEvents(runId: string, type: string, active: boolean) {
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    let cancelled = false;
    let after = -1;
    let collected: RunEvent[] = [];
    let timer: ReturnType<typeof setTimeout> | undefined;
    const pull = async () => {
      try {
        for (;;) {
          const page = await api.getEvents(runId, after, type);
          if (cancelled) return;
          if (page.items.length > 0) {
            after = page.items[page.items.length - 1]!.sequence;
            collected = [...collected, ...page.items];
            setEvents(collected);
          }
          if (page.next_after === null) break;
        }
        setError(null);
      } catch (e) {
        if (!cancelled) setError(e);
      }
      if (!cancelled && active) timer = setTimeout(pull, POLL_MS);
    };
    void pull();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [runId, type, active]);
  return { events, error };
}

export function useInterpreters(projectId: string) {
  return useQuery({ queryKey: ["interpreters", projectId], queryFn: () => api.listInterpreters(projectId) });
}

export function useCapabilities() {
  return useQuery({ queryKey: ["capabilities"], queryFn: () => api.getCapabilities(), staleTime: Infinity });
}

export function useSource(recordId: string, path: string) {
  return useQuery({ queryKey: ["source", recordId, path], queryFn: () => api.getSource(recordId, path) });
}

export function useGraph(recordId: string) {
  return useQuery({
    queryKey: ["graph", recordId],
    queryFn: async () => normalizeGraph(await api.getGraph(recordId)),
    staleTime: Infinity,
  });
}
