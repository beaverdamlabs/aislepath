import math

import pytest

from aislepath.graph import DistanceTable, Graph, Node, path_to


def grid() -> Graph:
    # a - b - c
    # |       |
    # d ----- e     (a-b-c is the short way from a to c)
    g = Graph()
    for nid, x, y in [("a", 0, 0), ("b", 1, 0), ("c", 2, 0), ("d", 0, 3), ("e", 2, 3)]:
        g.add_node(Node(nid, x, y))
    for a, b in [("a", "b"), ("b", "c"), ("a", "d"), ("d", "e"), ("e", "c")]:
        g.add_edge(a, b)
    return g


def test_edges_default_to_euclidean_length_and_are_undirected():
    g = grid()
    assert g.adj["a"]["d"] == 3
    assert g.adj["d"]["a"] == 3
    assert len(list(g.edges())) == 5


def test_parallel_edge_keeps_the_shorter():
    g = grid()
    g.add_edge("a", "b", 5)
    assert g.adj["a"]["b"] == 1
    g.add_edge("a", "b", 0.5)
    assert g.adj["b"]["a"] == 0.5


def test_dijkstra_distances_and_path():
    g = grid()
    dist, prev = g.dijkstra("a")
    assert dist == {"a": 0, "b": 1, "c": 2, "d": 3, "e": 5}
    assert path_to(prev, "a", "c") == ["a", "b", "c"]
    assert path_to(prev, "a", "e") in (["a", "b", "c", "e"], ["a", "d", "e"])  # a tie


def test_unreachable_node_raises():
    g = grid()
    g.add_node(Node("island", 9, 9))
    dist, prev = g.dijkstra("a")
    assert "island" not in dist
    with pytest.raises(ValueError):
        path_to(prev, "a", "island")
    with pytest.raises(ValueError):
        DistanceTable.build(g, ["a", "island"])


def test_distance_table_is_symmetric_and_matches_dijkstra():
    g = grid()
    t = DistanceTable.build(g, ["a", "c", "d", "e"])
    for i in range(4):
        assert t.dist[i][i] == 0
        for j in range(4):
            assert math.isclose(t.dist[i][j], t.dist[j][i])
    assert t.dist[2][1] == 5  # d -> c: d-e-c or d-a-b-c, both 5
    assert t.path(0, 1) == ["a", "b", "c"]
