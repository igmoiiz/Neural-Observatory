"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { ErrorState } from "../states";
import { FIELD, PRIMARY } from "./ui";

export function AddProjectForm() {
  const [path, setPath] = useState("");
  const [name, setName] = useState("");
  const router = useRouter();
  const client = useQueryClient();
  const folder = path.trim().split(/[\\/]+/).filter(Boolean).at(-1) ?? "";
  const add = useMutation({
    mutationFn: () => api.createProject(name.trim() || folder, path.trim()),
    onSuccess: async (project) => {
      await client.invalidateQueries({ queryKey: ["projects"] });
      router.push(`/projects/${encodeURIComponent(project.id)}`);
    },
  });
  return (
    <form
      className="mb-6 rounded-md border border-stone-300 bg-white p-4"
      onSubmit={(e) => {
        e.preventDefault();
        add.mutate();
      }}
    >
      <h2 className="text-base font-semibold">Add a project</h2>
      <div className="mt-2 grid gap-3 sm:grid-cols-[2fr_1fr_auto] sm:items-end">
        <label className="text-sm">
          Folder (full path)
          <input
            className={`${FIELD} font-mono`}
            value={path}
            onChange={(e) => setPath(e.target.value)}
            required
            spellCheck={false}
          />
        </label>
        <label className="text-sm">
          Name
          <input className={FIELD} value={name} placeholder={folder} onChange={(e) => setName(e.target.value)} maxLength={200} />
        </label>
        <button type="submit" className={PRIMARY} disabled={!folder || add.isPending}>
          Add project
        </button>
      </div>
      {add.isError ? <ErrorState title="Could not add the project" error={add.error} /> : null}
    </form>
  );
}
