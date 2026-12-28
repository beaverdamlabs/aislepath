"""Ordering stops as a path with a fixed start and a fixed end.

All functions take a square distance matrix and the indices of the start and end; every
other index is a stop to visit. They return the full visiting order, start and end
included.
"""

from __future__ import annotations

import math
from itertools import permutations

Matrix = list[list[float]]

# Held-Karp's work grows as 2^n * n^2: 13 stops take about 0.1 s in CPython, 15 about 0.3 s.
EXACT_LIMIT = 13
# The heuristic restarts from this many different first stops and keeps the best result.
RESTARTS = 8


def path_length(dist: Matrix, order: list[int]) -> float:
    return sum(dist[a][b] for a, b in zip(order, order[1:]))


def _middle(n: int, start: int, end: int) -> list[int]:
    if start == end:
        raise ValueError("start and end must differ")
    return [i for i in range(n) if i not in (start, end)]


def brute_force(dist: Matrix, start: int, end: int) -> list[int]:
    """Exact by trying every order. For tests; only usable up to ~8 stops."""
    mid = _middle(len(dist), start, end)
    best = min(permutations(mid), key=lambda p: path_length(dist, [start, *p, end]), default=())
    return [start, *best, end]


def held_karp(dist: Matrix, start: int, end: int) -> list[int]:
    """Exact shortest start..end path through every other index (dynamic programming)."""
    mid = _middle(len(dist), start, end)
    m = len(mid)
    if m == 0:
        return [start, end]
    full = (1 << m) - 1
    inf = math.inf
    # cost[mask][j]: shortest path from start through exactly the stops in mask, ending at
    # stop j (which is in mask). parent holds the stop before j on that path.
    cost = [[inf] * m for _ in range(1 << m)]
    parent = [[-1] * m for _ in range(1 << m)]
    for j in range(m):
        cost[1 << j][j] = dist[start][mid[j]]
    for mask in range(1, full + 1):
        row = cost[mask]
        for j in range(m):
            cj = row[j]
            if cj == inf or not (mask >> j) & 1:
                continue
            dj = dist[mid[j]]
            for k in range(m):
                if (mask >> k) & 1:
                    continue
                nmask = mask | (1 << k)
                c = cj + dj[mid[k]]
                if c < cost[nmask][k]:
                    cost[nmask][k] = c
                    parent[nmask][k] = j
    last = min(range(m), key=lambda j: cost[full][j] + dist[mid[j]][end])
    order = []
    mask, j = full, last
    while j != -1:
        order.append(mid[j])
        mask, j = mask ^ (1 << j), parent[mask][j]
    order.reverse()
    return [start, *order, end]


def nearest_neighbor(dist: Matrix, start: int, end: int, first: int | None = None) -> list[int]:
    """Greedy order: always walk to the closest stop not yet visited (optionally from `first`)."""
    left = set(_middle(len(dist), start, end))
    order = [start]
    if first is not None:
        left.remove(first)
        order.append(first)
    while left:
        here = order[-1]
        nxt = min(left, key=lambda k: (dist[here][k], k))
        order.append(nxt)
        left.remove(nxt)
    order.append(end)
    return order


def two_opt(dist: Matrix, order: list[int]) -> list[int]:
    """Reverse sub-paths while that shortens the path; the two ends stay put."""
    order = list(order)
    n = len(order)
    improved = True
    while improved:
        improved = False
        for i in range(1, n - 2):
            a, b = order[i - 1], order[i]
            for k in range(i + 1, n - 1):
                c, d = order[k], order[k + 1]
                delta = dist[a][c] + dist[b][d] - dist[a][b] - dist[c][d]
                if delta < -1e-9:
                    order[i:k + 1] = reversed(order[i:k + 1])
                    improved = True
                    a, b = order[i - 1], order[i]
    return order


def or_opt(dist: Matrix, order: list[int]) -> list[int]:
    """Move runs of 1-3 stops (either way round) to a better place; ends stay put."""
    order = list(order)
    improved = True
    while improved:
        improved = False
        for size in (1, 2, 3):
            for i in range(1, len(order) - size):
                seg = order[i:i + size]
                p, q = order[i - 1], order[i + size]
                saved = dist[p][seg[0]] + dist[seg[-1]][q] - dist[p][q]
                rest = order[:i] + order[i + size:]
                best = None
                for j in range(1, len(rest)):
                    if j == i:
                        continue  # where it came from
                    u, v = rest[j - 1], rest[j]
                    for piece in (seg, seg[::-1]):
                        delta = dist[u][piece[0]] + dist[piece[-1]][v] - dist[u][v] - saved
                        if delta < -1e-9 and (best is None or delta < best[0]):
                            best = (delta, j, piece)
                if best:
                    _, j, piece = best
                    order = rest[:j] + piece + rest[j:]
                    improved = True
                    break
            if improved:
                break
    return order


def _improve(dist: Matrix, order: list[int]) -> list[int]:
    while True:
        before = path_length(dist, order)
        order = or_opt(dist, two_opt(dist, order))
        if path_length(dist, order) >= before - 1e-9:
            return order


def heuristic(dist: Matrix, start: int, end: int, restarts: int = RESTARTS) -> list[int]:
    """Nearest neighbor improved by 2-opt and or-opt, from several starting points.

    It restarts from the `restarts` stops nearest the start, and once more greedily
    backwards from the end, and keeps the shortest result.
    """
    mid = _middle(len(dist), start, end)
    if not mid:
        return [start, end]
    firsts = sorted(mid, key=lambda k: (dist[start][k], k))[:max(restarts, 1)]
    candidates = [_improve(dist, nearest_neighbor(dist, start, end, f)) for f in firsts]
    backwards = nearest_neighbor(dist, end, start)[::-1]
    candidates.append(_improve(dist, backwards))
    return min(candidates, key=lambda o: path_length(dist, o))


def solve(dist: Matrix, start: int, end: int, exact_limit: int = EXACT_LIMIT) -> tuple[list[int], str]:
    """Best order and the method used: exact up to exact_limit stops, heuristic above."""
    stops = len(dist) - 2
    if stops <= exact_limit:
        return held_karp(dist, start, end), "held-karp"
    return heuristic(dist, start, end), "nearest-neighbor+2-opt"
