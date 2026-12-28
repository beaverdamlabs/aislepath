import json
import xml.etree.ElementTree as ET

import pytest

from aislepath.cli import main
from aislepath.graph import Graph
from aislepath.planner import ListItem, parse_line, parse_list, plan_route
from aislepath.render import ascii_map, pick_list, svg
from aislepath.sources import YamlStoreMapSource, default_locator


@pytest.fixture(scope="module")
def store():
    return YamlStoreMapSource().load("supercenter")


def plan(store, names, **kw):
    return plan_route(store, [ListItem(*n) if isinstance(n, tuple) else ListItem(n) for n in names],
                      default_locator(), **kw)


@pytest.mark.parametrize("line,name,aisle", [
    ("milk, A12", "milk", "A12"),
    ("milk - A12", "milk", "A12"),
    ("milk\tA12", "milk", "A12"),
    ("milk A12", "milk", "A12"),
    ("bananas, Produce 1", "bananas", "Produce 1"),
    ("- paper towels", "paper towels", None),
    ("2% milk", "2% milk", None),
])
def test_parse_line(line, name, aisle):
    item = parse_line(line)
    assert (item.name, item.aisle) == (name, aisle)


def test_parse_list_skips_blanks_and_comments():
    assert [i.name for i in parse_list("milk\n\n# note\n  eggs  \n")] == ["milk", "eggs"]


def test_route_starts_and_ends_at_the_defaults(store):
    p = plan(store, ["bananas", "cheddar", "coffee"])
    assert p.path[0] == "entrance_grocery"
    assert p.path[-1] == "self_checkout"
    assert [s.number for s in p.stops] == [1, 2, 3]
    assert p.method == "held-karp"


def test_path_is_walkable_and_distance_adds_up(store):
    p = plan(store, ["bananas", "cheddar", "coffee", "shampoo", "dog food", "batteries"])
    g: Graph = store.graph
    total = 0.0
    for a, b in zip(p.path, p.path[1:]):
        assert b in g.adj[a], f"{a} -> {b} is not an edge"
        total += g.adj[a][b]
    assert total == pytest.approx(p.distance)
    distances = [s.distance for s in p.stops]
    assert distances == sorted(distances)
    for s in p.stops:
        assert s.node in p.path


def test_items_in_one_place_share_a_stop(store):
    p = plan(store, ["milk", "eggs", "butter"])
    assert len(p.stops) == 1
    assert [i.name for i in p.stops[0].items] == ["milk", "eggs", "butter"]


def test_typed_aisle_overrides_the_lookup(store):
    p = plan(store, [("coffee", "PETS3")])
    assert p.stops[0].node.startswith("PETS3:")


def test_typed_code_not_on_the_map_falls_back_to_the_category(store):
    # The app's own codes (A16...) aren't mapped for this store yet.
    p = plan(store, [("coffee", "A16"), ("thingamajig", "Q4"), ("doohickey", None)])
    assert [s.where.split(" ·")[0] for s in p.stops] == ["Grocery 3"]
    assert [i.name for i in p.unplaced] == ["thingamajig", "doohickey"]  # coded first


def test_chosen_place_overrides_everything(store):
    p = plan_route(store, [ListItem("coffee", "A16", place="PETS"), ListItem("milk", place="bakery"),
                           ListItem("eggs", place="nowhere")], default_locator())
    where = {i.name: s.node for s in p.stops for i in s.items}
    assert where["coffee"].startswith("PETS3:")  # the area's middle aisle
    assert where["milk"] == "bakery"
    assert where["eggs"] == "dairy"  # an unknown place is ignored


def test_start_and_end_can_be_changed(store):
    p = plan(store, ["toys"], start="entrance_gm", end="lanes")
    assert (p.path[0], p.path[-1]) == ("entrance_gm", "lanes")
    with pytest.raises(ValueError, match="unknown"):
        plan(store, ["toys"], start="roof")


def test_empty_list_walks_straight_to_checkout(store):
    p = plan(store, [])
    assert p.stops == [] and p.method == "none"
    assert p.distance > 0


def test_big_list_uses_the_heuristic(store):
    names = ["bananas", "bread", "chicken", "milk", "cheddar", "ice cream", "coffee", "cereal",
             "pasta", "rice", "soup", "chips", "candy", "soda", "shampoo", "toothpaste", "dog food",
             "batteries", "lego", "paper towels"]
    p = plan(store, names)
    assert p.method == "nearest-neighbor+2-opt"
    assert sum(len(s.items) for s in p.stops) == len(names)


def test_renderers(store):
    p = plan(store, ["bananas", "cheddar", "coffee", ("widget", None)])
    ET.fromstring(svg(p))  # well-formed
    text = pick_list(p)
    assert "Produce" in text and "widget" in text and "Total walk" in text
    art = ascii_map(p)
    assert "S" in art and "E" in art and "*" in art


def test_cli_plan_json(tmp_path, capsys):
    lst = tmp_path / "list.txt"
    lst.write_text("bananas\ncoffee\nwidget\n")
    out_svg = tmp_path / "route.svg"
    assert main(["plan", str(lst), "--json", "--svg", str(out_svg)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["start"] == "entrance_grocery" and data["end"] == "self_checkout"
    assert [s["items"] for s in data["stops"]] and data["unplaced"][0]["name"] == "widget"
    assert out_svg.read_text().startswith("<svg")


def test_cli_errors(tmp_path, capsys):
    lst = tmp_path / "l.txt"
    lst.write_text("milk\n")
    assert main(["plan", str(lst), "--store", "nowhere"]) == 2
    assert main(["plan", str(lst), "--end", "nope"]) == 2
