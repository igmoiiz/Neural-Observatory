import type { Limitation, ParameterSpec, Provenance, TensorSpec } from "@neural-observatory/frontend-types";
import type { ReactNode } from "react";
import { EDGE_STYLE } from "@/lib/evidence";
import { formatDim, limitationsFor, type Edge, type Graph, type Node } from "@/lib/graph";
import type { ActivationPayload } from "@/lib/api-types";
import { displayName, type VisibleEdge } from "@/lib/collapse";
import { formatNumber } from "@/lib/training";
import { EvidenceBadge } from "./EvidenceBadge";
import { SourceLink } from "./SourcePanel";

export type Selection = { kind: "node" | "edge"; id: string } | null;

const NOT_RECORDED = "not recorded";

function Missing({ children = NOT_RECORDED }: { children?: ReactNode }) {
  return <span className="italic text-stone-600">{children}</span>;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-stone-200 py-3">
      <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-stone-700">{title}</h3>
      {children}
    </section>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[7.5rem_1fr] gap-2 py-0.5 text-sm">
      <dt className="text-stone-600">{label}</dt>
      <dd className="min-w-0 break-words text-stone-900">{children}</dd>
    </div>
  );
}

export function ShapeView({ shape }: { shape: (number | string | null)[] | null | undefined }) {
  if (shape === null || shape === undefined) return <Missing>rank unknown</Missing>;
  return (
    <span className="font-mono">
      [
      {shape.map((d, i) => (
        <span key={i}>
          {i > 0 ? ", " : ""}
          {d === null ? (
            <abbr title="unknown dimension" className="text-amber-800">
              {formatDim(d)}
            </abbr>
          ) : (
            d
          )}
        </span>
      ))}
      ]
    </span>
  );
}

function TensorTable({ specs, empty }: { specs: TensorSpec[]; empty: string }) {
  if (specs.length === 0) return <Missing>{empty}</Missing>;
  return (
    <table className="w-full text-left text-sm">
      <thead className="text-xs text-stone-600">
        <tr>
          <th className="font-medium">#</th>
          <th className="font-medium">Name</th>
          <th className="font-medium">Shape</th>
          <th className="font-medium">dtype</th>
        </tr>
      </thead>
      <tbody>
        {specs.map((s, i) => (
          <tr key={i} className="align-top">
            <td>{i}</td>
            <td>{s.name ?? <Missing>—</Missing>}</td>
            <td>
              <ShapeView shape={s.shape} />
            </td>
            <td className="font-mono">{s.dtype ?? <Missing />}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ParameterTable({ params }: { params: ParameterSpec[] }) {
  if (params.length === 0) return <Missing>none recorded</Missing>;
  return (
    <table className="w-full text-left text-sm">
      <thead className="text-xs text-stone-600">
        <tr>
          <th className="font-medium">Name</th>
          <th className="font-medium">Shape</th>
          <th className="font-medium">dtype</th>
          <th className="font-medium">Count</th>
          <th className="font-medium">Trainable</th>
        </tr>
      </thead>
      <tbody>
        {params.map((p) => (
          <tr key={p.name} className="align-top">
            <td className="font-mono">{p.name}</td>
            <td>
              <ShapeView shape={p.shape} />
            </td>
            <td className="font-mono">{p.dtype ?? <Missing />}</td>
            <td>{p.count != null ? p.count.toLocaleString("en-US") : <Missing />}</td>
            <td>{p.trainable == null ? <Missing /> : p.trainable ? "yes" : "no"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Attributes({ attributes }: { attributes: Record<string, unknown> }) {
  const entries = Object.entries(attributes);
  if (entries.length === 0) return <Missing>none recorded</Missing>;
  return (
    <dl>
      {entries.map(([k, v]) => (
        <Field key={k} label={k}>
          <code className="font-mono text-xs">{JSON.stringify(v)}</code>
        </Field>
      ))}
    </dl>
  );
}

function ProvenanceList({ records, recordId }: { records: Provenance[]; recordId?: string }) {
  return (
    <ol className="space-y-2" aria-label="Provenance records">
      {records.map((p, i) => (
        <li key={i} className="rounded border border-stone-200 p-2">
          <div className="mb-1 flex items-center gap-2">
            <EvidenceBadge kind={p.kind} size="md" />
            <span className="text-xs text-stone-600">record {i + 1}</span>
          </div>
          <dl>
            <Field label="Method">{p.method}</Field>
            <Field label="Adapter">
              {p.adapter} {p.adapter_version}
            </Field>
            <Field label="Captured at">
              <time dateTime={p.captured_at}>{p.captured_at}</time>
            </Field>
            {p.detail ? <Field label="Detail">{p.detail}</Field> : null}
            {p.source ? null : (
              <Field label="Source">
                <Missing />
              </Field>
            )}
          </dl>
          {p.source ? <SourceLink recordId={recordId} source={p.source} /> : null}
        </li>
      ))}
    </ol>
  );
}

function Limitations({ items }: { items: Limitation[] }) {
  if (items.length === 0) return <Missing>none recorded for this element</Missing>;
  return (
    <ul className="space-y-1" aria-label="Limitations">
      {items.map((l, i) => (
        <li key={i} className="rounded border border-amber-600 bg-amber-50 p-2 text-sm">
          <span className="font-mono text-xs font-semibold">⚠ {l.code}</span>
          <p>{l.message}</p>
        </li>
      ))}
    </ul>
  );
}

function NodeDetails({ graph, node, onSelect, recordId }: { graph: Graph; node: Node; onSelect: (s: Selection) => void; recordId?: string }) {
  const parent = node.parent_id ? graph.nodes.find((n) => n.id === node.parent_id) : undefined;
  return (
    <>
      <header className="pb-3">
        <p className="text-xs uppercase tracking-wide text-stone-600">Node</p>
        <h2 className="break-words text-lg font-semibold">{displayName(node)}</h2>
      </header>
      <dl className="pb-2">
        <Field label="Category">{node.category}</Field>
        <Field label="Operation">{node.operation}</Field>
        <Field label="Kind">{node.kind}</Field>
        <Field label="Qualified path">
          {node.qualified_path != null ? <code className="font-mono text-xs">{node.qualified_path || "(root)"}</code> : <Missing />}
        </Field>
        <Field label="Parent">
          {parent ? (
            <button type="button" className="text-blue-800 underline" onClick={() => onSelect({ kind: "node", id: parent.id })}>
              {parent.name}
            </button>
          ) : (
            <Missing>none (top level)</Missing>
          )}
        </Field>
        {node.subgraph_ref ? (
          <Field label="Subgraph">
            <code className="font-mono text-xs">{node.subgraph_ref}</code> <Missing>(not loaded in this view)</Missing>
          </Field>
        ) : null}
        <Field label="Confidence">{node.confidence != null ? node.confidence.toFixed(2) : <Missing />}</Field>
        <Field label="ID">
          <code className="font-mono text-xs">{node.id}</code> {node.id_stable ? "(stable)" : "(not stable across captures)"}
        </Field>
      </dl>
      <Section title="Inputs">
        <TensorTable specs={node.inputs} empty="no input specs recorded" />
      </Section>
      <Section title="Outputs">
        <TensorTable specs={node.outputs} empty="no output specs recorded" />
      </Section>
      <Section title="Parameters">
        <ParameterTable params={node.parameters} />
      </Section>
      <Section title="Attributes">
        <Attributes attributes={node.attributes} />
      </Section>
      <Section title={`Provenance (${node.provenance.length})`}>
        <ProvenanceList key={node.id} records={node.provenance} recordId={recordId} />
      </Section>
      <Section title="Limitations">
        <Limitations items={limitationsFor(graph, "node", node.id)} />
      </Section>
    </>
  );
}

function NodeLink({ id, label, onSelect }: { id: string; label: string; onSelect: (s: Selection) => void }) {
  return (
    <button type="button" className="text-blue-800 underline" onClick={() => onSelect({ kind: "node", id })}>
      {label}
    </button>
  );
}

function EdgeDetails({ graph, edge, onSelect, recordId }: { graph: Graph; edge: Edge; onSelect: (s: Selection) => void; recordId?: string }) {
  const name = (id: string) => graph.nodes.find((n) => n.id === id)?.name ?? id;
  return (
    <>
      <header className="pb-3">
        <p className="text-xs uppercase tracking-wide text-stone-600">Edge</p>
        <h2 className="break-words text-lg font-semibold">
          {name(edge.source)} → {name(edge.target)}
        </h2>
      </header>
      <dl className="pb-2">
        <Field label="Type">{EDGE_STYLE[edge.edge_type].label}</Field>
        <Field label="Source">
          <NodeLink id={edge.source} label={name(edge.source)} onSelect={onSelect} /> {edge.source_slot != null ? `slot ${edge.source_slot}` : null}
        </Field>
        <Field label="Target">
          <NodeLink id={edge.target} label={name(edge.target)} onSelect={onSelect} /> {edge.target_slot != null ? `slot ${edge.target_slot}` : null}
        </Field>
        <Field label="ID">
          <code className="font-mono text-xs">{edge.id}</code>
        </Field>
      </dl>
      <Section title="Tensor">
        <TensorTable specs={edge.tensor ? [edge.tensor] : []} empty="no tensor spec recorded" />
      </Section>
      <Section title="Attributes">
        <Attributes attributes={edge.attributes} />
      </Section>
      <Section title={`Provenance (${edge.provenance.length})`}>
        <ProvenanceList key={edge.id} records={edge.provenance} recordId={recordId} />
      </Section>
      <Section title="Limitations">
        <Limitations items={limitationsFor(graph, "edge", edge.id)} />
      </Section>
    </>
  );
}

function RuntimeSection({ activation: a }: { activation: ActivationPayload }) {
  const s = a.summary;
  return (
    <section className="mb-3 rounded border-2 border-emerald-600 bg-emerald-50 p-2 text-sm" aria-label="Runtime activation">
      <h3 className="text-xs font-bold uppercase tracking-wide">
        <span aria-hidden="true">▶ </span>Runtime: output at step {a.step}
      </h3>
      <dl className="mt-1 grid grid-cols-2 gap-x-3 font-mono text-xs">
        <dt>shape</dt>
        <dd>[{s.shape.join(", ")}] {s.dtype}</dd>
        <dt>mean / std</dt>
        <dd>
          {formatNumber(s.mean)} / {formatNumber(s.std)}
        </dd>
        <dt>min / max</dt>
        <dd>
          {formatNumber(s.min)} / {formatNumber(s.max)}
        </dd>
        <dt>NaN / Inf</dt>
        <dd className={s.nan_count || s.inf_count ? "font-bold text-red-900" : ""}>
          {s.nan_count} / {s.inf_count}
        </dd>
      </dl>
    </section>
  );
}

/** Several recorded edges drawn as one because a block is collapsed. */
function EdgeGroupDetails({ graph, group, onSelect }: { graph: Graph; group: VisibleEdge; onSelect: (s: Selection) => void }) {
  const label = (id: string) => {
    const node = graph.nodes.find((n) => n.id === id);
    return node ? displayName(node) : id;
  };
  return (
    <>
      <header className="pb-3">
        <p className="text-xs uppercase tracking-wide text-stone-600">Grouped connections</p>
        <h2 className="break-words text-lg font-semibold">
          {label(group.source)} → {label(group.target)}
        </h2>
      </header>
      <p className="pb-2 text-sm text-stone-700">
        {group.members.length} recorded {EDGE_STYLE[group.edge_type].label} edges, drawn as one line while a block is collapsed.
        Opening one expands the blocks that contain it.
      </p>
      <ul className="space-y-1 text-sm" aria-label="Grouped edges">
        {group.members.map((m) => (
          <li key={m.id}>
            <button type="button" className="text-left text-blue-800 underline" onClick={() => onSelect({ kind: "edge", id: m.id })}>
              {label(m.source)} → {label(m.target)}
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

export interface InspectorProps {
  graph: Graph;
  selection: Selection;
  onSelect: (s: Selection) => void;
  /** Storage record ID; without it source files cannot be opened. */
  recordId?: string;
  /** The grouped edge with this ID, if one is drawn. */
  findGroup?: (id: string) => VisibleEdge | undefined;
  /** Latest activation summary per node ID from a matching training run. */
  activations?: Record<string, ActivationPayload>;
}

export function Inspector({ graph, selection, onSelect, recordId, findGroup, activations }: InspectorProps) {
  const node = selection?.kind === "node" ? graph.nodes.find((n) => n.id === selection.id) : undefined;
  const edge = selection?.kind === "edge" ? graph.edges.find((e) => e.id === selection.id) : undefined;
  const group = selection?.kind === "edge" && !edge ? findGroup?.(selection.id) : undefined;
  return (
    <aside aria-label="Inspector" className="h-full overflow-y-auto p-4" data-testid="inspector">
      {node ? (
        <>
          {activations?.[node.id] ? <RuntimeSection activation={activations[node.id]!} /> : null}
          <NodeDetails graph={graph} node={node} onSelect={onSelect} recordId={recordId} />
        </>
      ) : edge ? (
        <EdgeDetails graph={graph} edge={edge} onSelect={onSelect} recordId={recordId} />
      ) : group ? (
        <EdgeGroupDetails graph={graph} group={group} onSelect={onSelect} />
      ) : (
        <p className="text-sm text-stone-700">
          Select a node or edge on the canvas, or a node in the list, to inspect its shapes, parameters,
          attributes, provenance and limitations.
        </p>
      )}
    </aside>
  );
}
