"""Graph-level integrity checks for NO-IR.

Field-level rules live on the models. This module checks relationships across
nodes, edges and limitations, and reports every problem at once.
"""

from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from no_ir.models import ArchitectureGraph


@dataclass(frozen=True)
class GraphIssue:
    code: str
    message: str

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


def find_graph_issues(graph: "ArchitectureGraph") -> list[GraphIssue]:
    """Return every integrity problem in ``graph``; an empty list means valid."""
    from no_ir.models import LimitationTarget

    issues: list[GraphIssue] = []

    node_counts = Counter(node.id for node in graph.nodes)
    for node_id, count in node_counts.items():
        if count > 1:
            issues.append(GraphIssue("duplicate_node_id", f"node id {node_id!r} appears {count}x"))
    edge_counts = Counter(edge.id for edge in graph.edges)
    for edge_id, count in edge_counts.items():
        if count > 1:
            issues.append(GraphIssue("duplicate_edge_id", f"edge id {edge_id!r} appears {count}x"))

    nodes = {node.id: node for node in graph.nodes}
    edge_ids = set(edge_counts)

    for edge in graph.edges:
        for end, ref, slot, attr in (
            ("source", edge.source, edge.source_slot, "outputs"),
            ("target", edge.target, edge.target_slot, "inputs"),
        ):
            node = nodes.get(ref)
            if node is None:
                issues.append(
                    GraphIssue("dangling_edge", f"edge {edge.id!r} {end} {ref!r} does not exist")
                )
                continue
            declared = getattr(node, attr)
            if slot is not None and declared and slot >= len(declared):
                issues.append(
                    GraphIssue(
                        "slot_out_of_range",
                        f"edge {edge.id!r} {end}_slot {slot} but node {ref!r} "
                        f"declares {len(declared)} {attr}",
                    )
                )

    for node in graph.nodes:
        if node.parent_id is not None and node.parent_id not in nodes:
            issues.append(
                GraphIssue(
                    "dangling_parent", f"node {node.id!r} parent {node.parent_id!r} does not exist"
                )
            )
    issues.extend(_parent_cycles(graph))

    for limitation in graph.limitations:
        if limitation.target_kind is LimitationTarget.NODE and limitation.target_id not in nodes:
            issues.append(
                GraphIssue(
                    "dangling_limitation",
                    f"limitation targets missing node {limitation.target_id!r}",
                )
            )
        if limitation.target_kind is LimitationTarget.EDGE and limitation.target_id not in edge_ids:
            issues.append(
                GraphIssue(
                    "dangling_limitation",
                    f"limitation targets missing edge {limitation.target_id!r}",
                )
            )

    if graph.is_complete and graph.limitations:
        issues.append(
            GraphIssue(
                "complete_with_limitations",
                "is_complete is true but the graph records limitations",
            )
        )

    return issues


def _parent_cycles(graph: "ArchitectureGraph") -> list[GraphIssue]:
    parent = {node.id: node.parent_id for node in graph.nodes}
    reported: set[str] = set()
    issues: list[GraphIssue] = []
    for start in parent:
        seen: list[str] = []
        current: str | None = start
        while current is not None and current in parent and current not in seen:
            seen.append(current)
            current = parent[current]
        if current is not None and current in seen:
            cycle = seen[seen.index(current) :]
            key = min(cycle)
            if key not in reported:
                reported.add(key)
                issues.append(
                    GraphIssue("parent_cycle", "parent cycle: " + " -> ".join([*cycle, current]))
                )
    return issues
