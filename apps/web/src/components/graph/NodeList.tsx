import { EVIDENCE } from "@/lib/evidence";
import { childrenByParent, evidenceKinds, limitationsFor, type Graph, type Node } from "@/lib/graph";
import type { Selection } from "./Inspector";

/** Keyboard- and screen-reader-friendly list of every node, mirroring the hierarchy. */
export function NodeList({ graph, selection, onSelect }: { graph: Graph; selection: Selection; onSelect: (s: Selection) => void }) {
  const byParent = childrenByParent(graph.nodes);
  const render = (parent: string | null, depth: number) => {
    const nodes = byParent.get(parent) ?? [];
    if (nodes.length === 0) return null;
    return (
      <ul className={depth > 0 ? "ml-3 border-l border-stone-300 pl-2" : ""}>
        {nodes.map((node: Node) => {
          const selected = selection?.kind === "node" && selection.id === node.id;
          const limits = limitationsFor(graph, "node", node.id).length;
          return (
            <li key={node.id}>
              <button
                type="button"
                aria-pressed={selected}
                onClick={() => onSelect({ kind: "node", id: node.id })}
                className={`my-0.5 w-full rounded px-2 py-1 text-left text-sm hover:bg-stone-200 ${
                  selected ? "bg-blue-100 font-semibold ring-2 ring-blue-700" : ""
                }`}
              >
                <span className="block truncate">{node.name}</span>
                <span className="block truncate text-[11px] text-stone-700">
                  {node.category} · {evidenceKinds(node).map((k) => EVIDENCE[k].short).join(", ")}
                  {limits > 0 ? ` · ⚠ ${limits}` : ""}
                </span>
              </button>
              {render(node.id, depth + 1)}
            </li>
          );
        })}
      </ul>
    );
  };
  return (
    <nav aria-label="Nodes" className="h-full overflow-y-auto p-2">
      <h2 className="px-2 pb-1 text-xs font-bold uppercase tracking-wide text-stone-700">
        Nodes ({graph.nodes.length})
      </h2>
      {render(null, 0)}
    </nav>
  );
}
