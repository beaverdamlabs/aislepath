import math
import random

import pytest

from aislepath import ordering as O
from aislepath.graph import DistanceTable
from aislepath.sources import YamlStoreMapSource


def euclid(points):
    return [[math.dist(a, b) for b in points] for a in points]


def store_cases(count, max_stops, seed=0):
    store = YamlStoreMapSource().load("supercenter")
    places = sorted(n for n in store.graph.nodes if ":s" in n) + sorted(store.departments.values())
    rng = random.Random(seed)
    for _ in range(count):
        k = rng.randint(1, max_stops)
        terms = [store.default_start, *rng.sample(places, k), store.default_end]
        yield DistanceTable.build(store.graph, terms).dist


def is_valid(order, n, start, end):
    return order[0] == start and order[-1] == end and sorted(order) == list(range(n))


def test_trivial_paths():
    d = euclid([(0, 0), (5, 0)])
    assert O.held_karp(d, 0, 1) == [0, 1]
    assert O.heuristic(d, 0, 1) == [0, 1]
    with pytest.raises(ValueError):
        O.held_karp(d, 0, 0)


def test_points_on_a_line_are_visited_in_order():
    pts = [(0, 0), (30, 0), (10, 0), (40, 0), (20, 0)]  # start 0, end 3
    d = euclid(pts)
    assert O.held_karp(d, 0, 3) == [0, 2, 4, 1, 3]
    assert O.heuristic(d, 0, 3) == [0, 2, 4, 1, 3]


def test_fixed_end_is_respected_even_when_it_is_closest():
    # The end is right next to the start; the path must still finish there.
    d = euclid([(0, 0), (1, 0), (10, 0), (10, 10)])
    order = O.held_karp(d, 0, 1)
    assert order[0] == 0 and order[-1] == 1
    # Out to the far corner first, then back along the line: 14.1 + 10 + 9.
    assert order == [0, 3, 2, 1]
    assert O.path_length(d, order) == pytest.approx(math.hypot(10, 10) + 10 + 9)


@pytest.mark.parametrize("seed", range(40))
def test_held_karp_matches_brute_force(seed):
    rng = random.Random(seed)
    n = rng.randint(3, 8)
    d = euclid([(rng.random() * 100, rng.random() * 100) for _ in range(n)])
    s, e = 0, n - 1
    hk = O.held_karp(d, s, e)
    assert is_valid(hk, n, s, e)
    assert O.path_length(d, hk) == pytest.approx(O.path_length(d, O.brute_force(d, s, e)))


def test_heuristic_agrees_with_held_karp_on_small_store_cases():
    """The heuristic is never better than exact, rarely worse, and never by much."""
    exact_matches = 0
    cases = list(store_cases(100, 8))
    for d in cases:
        n = len(d)
        exact = O.path_length(d, O.held_karp(d, 0, n - 1))
        h = O.heuristic(d, 0, n - 1)
        assert is_valid(h, n, 0, n - 1)
        got = O.path_length(d, h)
        assert got >= exact - 1e-6
        assert got <= exact * 1.05
        exact_matches += got <= exact + 1e-6
    assert exact_matches >= 97


def test_two_opt_and_or_opt_never_lengthen():
    rng = random.Random(7)
    pts = [(rng.random() * 100, rng.random() * 100) for _ in range(30)]
    d = euclid(pts)
    order = list(range(30))
    rng.shuffle(order[1:-1])
    base = O.path_length(d, order)
    after = O.two_opt(d, order)
    assert O.path_length(d, after) <= base
    assert O.path_length(d, O.or_opt(d, after)) <= O.path_length(d, after)
    assert after[0] == order[0] and after[-1] == order[-1]


def test_solve_switches_method_at_the_limit():
    d = next(store_cases(1, 1))
    assert O.solve(d, 0, len(d) - 1)[1] == "held-karp"
    rng = random.Random(1)
    big = euclid([(rng.random() * 100, rng.random() * 100) for _ in range(O.EXACT_LIMIT + 3)])
    order, method = O.solve(big, 0, len(big) - 1)
    assert method == "nearest-neighbor+2-opt"
    assert is_valid(order, len(big), 0, len(big) - 1)
