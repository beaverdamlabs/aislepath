"""The store as a graph of walkable points, and shortest paths over it."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Node:
    id: str
    x: float
    y: float
    kind: str = "walkway"  # walkway, aisle_end, section, entrance, checkout, department
    label: str | None = None


@dataclass
class Graph:
    nodes: dict[str, Node] = field(default_factory=dict)
    adj: dict[str, dict[str, float]] = field(default_factory=dict)

    def add_node(self, node: Node) -> Node:
        existing = self.nodes.get(node.id)
        if existing is not None:
            return existing
        self.nodes[node.id] = node
        self.adj[node.id] = {}
        return node

    def add_edge(self, a: str, b: str, length: float | None = None) -> None:
        if a == b:
            return
        if length is None:
            na, nb = self.nodes[a], self.nodes[b]
            length = math.hypot(na.x - nb.x, na.y - nb.y)
        if length < 0:
            raise ValueError(f"negative edge length {a}-{b}")
        # Keep the shorter of parallel edges.
        if b not in self.adj[a] or length < self.adj[a][b]:
            self.adj[a][b] = length
            self.adj[b][a] = length

    def edges(self):
        for a, nbrs in self.adj.items():
            for b, w in nbrs.items():
                if a < b:
                    yield a, b, w

    def dijkstra(self, source: str) -> tuple[dict[str, float], dict[str, str]]:
        """Distances from source to every reachable node, and each node's predecessor."""
        if source not in self.adj:
            raise KeyError(source)
        dist = {source: 0.0}
        prev: dict[str, str] = {}
        heap = [(0.0, source)]
        while heap:
            d, u = heapq.heappop(heap)
            if d > dist[u]:
                continue
            for v, w in self.adj[u].items():
                nd = d + w
                if nd < dist.get(v, math.inf):
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(heap, (nd, v))
        return dist, prev


def path_to(prev: dict[str, str], source: str, target: str) -> list[str]:
    """Rebuild the node path source..target from Dijkstra's predecessors."""
    path = [target]
    while path[-1] != source:
        try:
            path.append(prev[path[-1]])
        except KeyError:
            raise ValueError(f"{target} is not reachable from {source}") from None
    path.reverse()
    return path


@dataclass
class DistanceTable:
    """Shortest distances (and paths) between a set of terminal nodes."""

    terminals: list[str]
    dist: list[list[float]]
    _prev: dict[str, dict[str, str]]

    @classmethod
    def build(cls, graph: Graph, terminals: list[str]) -> "DistanceTable":
        prevs: dict[str, dict[str, str]] = {}
        rows: list[list[float]] = []
        for t in terminals:
            d, p = graph.dijkstra(t)
            prevs[t] = p
            row = []
            for u in terminals:
                if u not in d:
                    raise ValueError(f"{u} is not reachable from {t}")
                row.append(d[u])
            rows.append(row)
        return cls(list(terminals), rows, prevs)

    def path(self, i: int, j: int) -> list[str]:
        a, b = self.terminals[i], self.terminals[j]
        return path_to(self._prev[a], a, b)
