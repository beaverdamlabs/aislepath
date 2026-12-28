import pytest

from aislepath.sources import YamlStoreMapSource, default_locator
from aislepath.store import Location, build_layout

SMALL = {
    "id": "tiny",
    "size": [100, 100],
    "walkways": [
        {"id": "front", "from": [0, 10], "to": [100, 10]},
        {"id": "back", "from": [0, 90], "to": [100, 90]},
        {"id": "side", "from": [0, 10], "to": [0, 90]},
    ],
    "aisle_banks": [
        {"zone": "A", "first": 1, "count": 3, "x": 20, "spacing": 20, "y": [20, 80],
         "sections": 3, "front": "front", "back": "back"},
    ],
    "points": [
        {"id": "in", "kind": "entrance", "x": 90, "y": 0, "walkway": "front"},
        {"id": "out", "kind": "checkout", "x": 10, "y": 0, "walkway": "front"},
        {"id": "dairy", "kind": "department", "label": "Dairy", "x": 50, "y": 100, "walkway": "back"},
    ],
}


def test_aisle_is_a_corridor_entered_from_either_end():
    s = build_layout(SMALL)
    g = s.graph
    a2 = s.aisles["A2"]
    assert a2.nodes == ("A2:a", "A2:s1", "A2:s2", "A2:s3", "A2:b")
    # The middle sections connect only along the aisle, so a section is reached from
    # one end or the other.
    assert set(g.adj["A2:s2"]) == {"A2:s1", "A2:s3"}
    d, _ = g.dijkstra("A2:s3")
    # s3 is 10 ft from the back end and 50 from the front one.
    assert d["A2:b"] == pytest.approx(10)
    assert d["A2:a"] == pytest.approx(50)


def test_walkway_crossings_share_a_node():
    s = build_layout(SMALL)
    d, _ = s.graph.dijkstra("A1:a")
    # A1 front (20,20) -> front walkway (20,10) -> corner (0,10) -> up the side -> back.
    assert d["A1:b"] == pytest.approx(60)
    assert d["dairy"] == pytest.approx(60 + 10 + 30 + 10)


def test_node_for_locations():
    s = build_layout(SMALL)
    assert s.node_for(Location(aisle="A2", section=3)) == "A2:s3"
    assert s.node_for(Location(aisle="a-2", section=9)) == "A2:s3"  # clamped
    assert s.node_for(Location(aisle="A2")) == "A2:s2"  # middle when unknown
    assert s.node_for(Location(department="dairy")) == "dairy"
    assert s.node_for(Location(aisle="Dairy 4")) == "dairy"
    assert s.node_for(Location(aisle="Z9")) is None
    assert s.node_for(Location()) is None


def test_defaults_fall_back_to_first_entrance_and_checkout():
    s = build_layout(SMALL)
    assert (s.default_start, s.default_end) == ("in", "out")


def test_unknown_walkway_is_an_error():
    bad = dict(SMALL, points=[{"id": "p", "x": 0, "y": 0, "walkway": "nope"}])
    with pytest.raises(ValueError, match="nope"):
        build_layout(bad)


def test_supercenter_layout_is_connected_and_items_resolve():
    s = YamlStoreMapSource().load("supercenter")
    dist, _ = s.graph.dijkstra(s.default_start)
    assert set(dist) == set(s.graph.nodes)
    assert s.default_start == "entrance_grocery"
    assert s.default_end == "self_checkout"
    loc = default_locator()
    for name in ["bananas", "organic bananas", "2% milk", "coffee", "dog food"]:
        found = loc.locate("supercenter", name)
        assert found is not None, name
        assert s.node_for(found) is not None, name
    assert loc.locate("supercenter", "unicorn") is None


def test_a_walkway_that_stops_just_short_of_another_is_rejected():
    # The side walkway stops 3 ft short of the back one: a tracing slip.
    bad = dict(SMALL, walkways=[
        {"id": "front", "from": [0, 10], "to": [100, 10]},
        {"id": "back", "from": [0, 90], "to": [100, 90]},
        {"id": "side", "from": [0, 10], "to": [0, 87]},
    ])
    with pytest.raises(ValueError, match="side ends 3.0 ft from back"):
        build_layout(bad)


def test_overshooting_a_crossing_walkway_is_fine():
    ok = dict(SMALL, walkways=[
        {"id": "front", "from": [0, 10], "to": [100, 10]},
        {"id": "back", "from": [0, 90], "to": [104, 90]},  # past the side by 4 ft
        {"id": "side", "from": [0, 10], "to": [0, 90]},
        {"id": "right", "from": [100, 10], "to": [100, 90]},
    ])
    build_layout(ok)


def test_supercenter_bakery_connects_up_the_meat_wall():
    """Regression: the meat-wall walkway stopped short of produce/bakery, so a route from
    the bakery to meat doubled back through produce to the main aisle."""
    from aislepath.graph import DistanceTable
    from aislepath.ordering import held_karp

    s = YamlStoreMapSource().load("supercenter")
    terms = [s.default_start, "produce", "bakery", "GROCERY4:s6", "meat", s.default_end]
    t = DistanceTable.build(s.graph, terms)
    order = [terms[i] for i in held_karp(t.dist, 0, len(terms) - 1)]
    assert order[1:5] == ["produce", "bakery", "meat", "GROCERY4:s6"]
    # Bakery to meat goes straight up the right wall: well under the old detour.
    assert t.dist[2][4] < 120
