"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { api } from "./api";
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

export function useGraph(recordId: string) {
  return useQuery({
    queryKey: ["graph", recordId],
    queryFn: async () => normalizeGraph(await api.getGraph(recordId)),
    staleTime: Infinity,
  });
}
