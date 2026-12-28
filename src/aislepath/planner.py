"""From a shopping list to a walking route: locate, order, expand."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from aislepath.aisles import parse_aisle, serpentine
from aislepath.graph import DistanceTable
from aislepath.ordering import EXACT_LIMIT, solve
from aislepath.sources import ItemLocator
from aislepath.store import Location, StoreLayout


@dataclass(frozen=True)
class ListItem:
    name: str
    aisle: str | None = None  # as typed, e.g. "A12"; overrides the item table
    id: str | None = None
    place: str | None = None  # an area or department id the shopper chose; overrides all


@dataclass
class PlanStop:
    number: int  # 1-based position in the walk
    node: str
    where: str  # "A3 · sec 2" or "Produce"
    items: list[ListItem]
    distance: float  # feet walked from the start to here
    enter: str | None = None  # which end of the aisle you come in by, e.g. "main aisle"
    sides: dict[str, str] = field(default_factory=dict)  # item name -> "L" / "R"


@dataclass
class Plan:
    store: StoreLayout
    start: str
    end: str
    method: str
    distance: float  # feet, start to end
    stops: list[PlanStop]
    unplaced: list[ListItem]  # items this store can't place, in serpentine order
    path: list[str]  # every node walked, start to end


_SEPARATOR = re.compile(r"^(.*?)\s*(?:\t|,|\s-\s|\|)\s*([^,\t|]*)$")
_TRAILING_CODE = re.compile(r"^(.*?)\s+(?:aisle\s*)?([A-Za-z]{1,2}-?\d+)$", re.IGNORECASE)


def parse_line(line: str) -> ListItem | None:
    """One list line: "milk, A12", "milk - A12", "milk A12" or just "milk"."""
    line = re.sub(r"^\s*[-*•]\s*", "", line).strip()
    if not line or line.startswith("#"):
        return None
    m = _SEPARATOR.match(line) or _TRAILING_CODE.match(line)
    if m:
        return ListItem(m.group(1).strip(), m.group(2).strip() or None)
    return ListItem(line)


def parse_list(text: str) -> list[ListItem]:
    return [item for line in text.splitlines() if (item := parse_line(line))]


def locate(store: StoreLayout, locator: ItemLocator | None, item: ListItem) -> Location | None:
    """Where an item is: the shopper's chosen place, else a typed aisle the store knows,
    else the item table and categories (also when a typed code isn't on this store's map)."""
    if item.place:
        loc = (Location(department=item.place) if item.place in store.points
               else Location(aisle=item.place))
        if store.node_for(loc):
            return loc
    known = locator.locate(store.id, item.name) if locator else None
    if item.aisle and store.node_for(Location(aisle=item.aisle)) is None:
        return known
    if item.aisle:
        code = parse_aisle(item.aisle)
        # Keep the table's section and side when it agrees on the aisle.
        if known and known.aisle and code and parse_aisle(known.aisle) == code:
            return known
        return Location(aisle=item.aisle)
    return known


def _entry_end(store: StoreLayout, walked: list[str], node: str) -> str | None:
    aisle_id, _, part = node.partition(":")
    aisle = store.aisles.get(aisle_id)
    if aisle is None or not part.startswith("s") or not all(aisle.open_ends):
        return None  # not an aisle, or a dead end: there's only one way in
    end_a, end_b = aisle.nodes[0], aisle.nodes[-1]
    for n in reversed(walked):
        if n == end_a:
            return aisle.end_labels[0]
        if n == end_b:
            return aisle.end_labels[1]
    return None


def plan_route(
    store: StoreLayout,
    items: list[ListItem],
    locator: ItemLocator | None = None,
    start: str | None = None,
    end: str | None = None,
    exact_limit: int = EXACT_LIMIT,
) -> Plan:
    start = start or store.default_start
    end = end or store.default_end
    for pid, kind in ((start, "entrance"), (end, "checkout")):
        if pid not in store.points:
            raise ValueError(f"unknown {kind} {pid!r}; have: {', '.join(store.points)}")
    if start == end:
        raise ValueError("start and end must differ")

    by_node: dict[str, list[tuple[ListItem, Location]]] = {}
    unplaced: list[ListItem] = []
    for item in items:
        loc = locate(store, locator, item)
        node = store.node_for(loc) if loc else None
        if node is None:
            unplaced.append(item)
        else:
            by_node.setdefault(node, []).append((item, loc))

    stop_nodes = list(by_node)
    terminals = [start, *stop_nodes, end]
    table = DistanceTable.build(store.graph, terminals)
    order, method = solve(table.dist, 0, len(terminals) - 1, exact_limit)

    path = [start]
    stops: list[PlanStop] = []
    walked = 0.0
    for a, b in zip(order, order[1:]):
        leg = table.path(a, b)
        walked += table.dist[a][b]
        path.extend(leg[1:])
        if b == len(terminals) - 1:
            break
        node = terminals[b]
        entries = by_node[node]
        stops.append(PlanStop(
            number=len(stops) + 1,
            node=node,
            where=_where(store, node, entries),
            items=[i for i, _ in entries],
            distance=walked,
            enter=_entry_end(store, path, node),
            sides={i.name: loc.side for i, loc in entries if loc and loc.side},
        ))

    ordered_unplaced = [unplaced[s.index] for s in serpentine([i.aisle for i in unplaced])]
    return Plan(store, start, end, method if stop_nodes else "none", walked, stops,
                ordered_unplaced, path)


def _where(store: StoreLayout, node: str, entries) -> str:
    n = store.graph.nodes[node]
    if n.kind == "department":
        return n.label or node
    return store.describe(node)
