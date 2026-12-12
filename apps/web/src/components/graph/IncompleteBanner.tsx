import { graphLimitations, type Graph } from "@/lib/graph";

/** Shown unless the producer explicitly asserted `is_complete: true`. */
export function IncompleteBanner({ graph }: { graph: Graph }) {
  if (graph.is_complete) return null;
  const general = graphLimitations(graph);
  const nodeCount = graph.limitations.filter((l) => l.target_kind === "node").length;
  const edgeCount = graph.limitations.filter((l) => l.target_kind === "edge").length;
  return (
    <section
      role="status"
      aria-labelledby="incomplete-capture-title"
      data-testid="incomplete-banner"
      className="border-b-2 border-amber-600 bg-amber-50 px-4 py-2 text-sm text-amber-950"
    >
      <h2 id="incomplete-capture-title" className="font-semibold">
        <span aria-hidden="true">⚠ </span>Incomplete capture
      </h2>
      <p>This graph does not claim to be complete. Parts of the model may be missing or unverified.</p>
      {general.length > 0 ? (
        <ul className="mt-1 list-disc pl-5">
          {general.map((l, i) => (
            <li key={i}>
              <span className="font-mono text-xs font-semibold">{l.code}</span>: {l.message}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-1 italic">No graph-level limitation was recorded.</p>
      )}
      {nodeCount + edgeCount > 0 ? (
        <p className="mt-1">
          {nodeCount} node-level and {edgeCount} edge-level limitation{nodeCount + edgeCount === 1 ? "" : "s"}{" "}
          are marked <span aria-hidden="true">⚠</span> on the elements and listed in the inspector.
        </p>
      ) : null}
    </section>
  );
}
