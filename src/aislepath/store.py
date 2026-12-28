"""Store layouts: building the walkable graph from a layout description.

A layout is plain data (see data/stores/*/layout.yaml):

- walkways: straight corridors (the front "action alley", the back aisle, side aisles).
  Where two walkways cross they share a node.
- aisle_banks: runs of numbered aisles, vertical or horizontal. Each aisle is a 1-D
  corridor split into sections. Its ends join walkways, so it's entered from either end,
  unless one end is closed (a wall), and then it's a dead end.
- points: entrances, checkouts and departments, each joined to its nearest point on a
  named walkway.

Coordinates are feet, x left to right and y from the front wall back. With a `frame`
(height and feet per unit), they are read as image pixels instead (y down), so a layout
can be traced straight off a screenshot of the store map.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from aislepath.aisles import parse_aisle
from aislepath.graph import Graph, Node


@dataclass(frozen=True)
class Location:
    """Where an item sits, independent of how the store is drawn."""

    department: str | None = None
    aisle: str | None = None  # as the app shows it: "A12"
    section: int | None = None  # 1 = nearest the front end of the aisle
    side: str | None = None  # "L" / "R", facing the back of the store
    category: str | None = None  # what kind of product, when it was placed by category

    @property
    def label(self) -> str:
        if self.aisle:
            code = parse_aisle(self.aisle)
            text = code.label if code else self.aisle
            if self.section:
                text += f" · sec {self.section}"
            return text
        return self.department or "?"


@dataclass(frozen=True)
class Aisle:
    id: str  # "A12", or "SNACKS3" for an aisle named by its area
    zone: str
    number: int
    label: str | None  # what the bank holds, e.g. "Grocery"
    nodes: tuple[str, ...]  # end a, s1..sN, end b (section 1 is nearest end a)
    end_labels: tuple[str, str] = ("front", "back")
    open_ends: tuple[bool, bool] = (True, True)

    @property
    def sections(self) -> int:
        return len(self.nodes) - 2

    @property
    def display(self) -> str:
        """How to show it: the app's code ("A12"), or the area and number ("Snacks & Bev 3")."""
        if len(self.zone) <= 2 or not self.label:
            return self.id
        return f"{self.label} {self.number}"

    def position(self, section: int) -> str:
        """Where a section is along the aisle, in words: "near the main-aisle end", "middle"."""
        n = self.sections
        if n < 3:
            return f"section {section}"
        third = (section - 0.5) / n
        if third < 1 / 3:
            return f"near the {self.end_labels[0]}"
        if third > 2 / 3:
            return f"near the {self.end_labels[1]}"
        return "middle"

    def section_node(self, section: int | None) -> str:
        n = self.sections
        k = (n + 1) // 2 if section is None else min(max(section, 1), n)
        return self.nodes[k]


@dataclass
class StoreLayout:
    id: str
    name: str
    graph: Graph
    aisles: dict[str, Aisle]
    points: dict[str, Node]
    departments: dict[str, str]  # lower-case name -> node id
    walkways: list[tuple[tuple[float, float], tuple[float, float]]]
    size: tuple[float, float]
    default_start: str
    default_end: str
    approximate: bool = True
    notes: str = ""
    zone_labels: dict[str, str] = field(default_factory=dict)
    zones: dict[str, list[str]] = field(default_factory=dict)  # zone -> aisle ids in order
    banks: list[tuple[str, tuple[float, float, float, float]]] = field(default_factory=list)

    def areas(self) -> list[tuple[str, str]]:
        """Places a shopper can pick for an item: (id, label), aisle areas then departments."""
        out = [(zone, self.zone_labels.get(zone, zone)) for zone in self.zones]
        out += [(p.id, p.label or p.id) for p in self.points.values() if p.kind == "department"]
        return out

    def starts(self) -> list[Node]:
        return [p for p in self.points.values() if p.kind == "entrance"]

    def ends(self) -> list[Node]:
        return [p for p in self.points.values() if p.kind == "checkout"]

    def node_for(self, loc: Location) -> str | None:
        """The graph node to stop at for an item location, or None if this store can't place it."""
        if loc.aisle:
            zone = self.zones.get(loc.aisle.strip().upper())
            if zone:  # an area without an aisle number: its middle aisle
                return self.aisles[zone[(len(zone) - 1) // 2]].section_node(loc.section)
            code = parse_aisle(loc.aisle)
            if code is not None:
                aisle = self.aisles.get(f"{code.zone}{code.number}")
                if aisle is not None:
                    return aisle.section_node(loc.section)
                # "Produce 1": a department the store draws as an area, not as aisles.
                dept = self.departments.get(code.zone.lower())
                if dept:
                    return dept
            dept = self.departments.get(loc.aisle.strip().lower())
            if dept:
                return dept
        if loc.department:
            key = loc.department.strip()
            if key in self.points and self.points[key].kind == "department":
                return key
            return self.departments.get(key.lower())
        return None

    def describe(self, node_id: str) -> str:
        node = self.graph.nodes[node_id]
        if node.label:
            return node.label
        aisle, _, part = node_id.partition(":")
        if aisle in self.aisles and part.startswith("s"):
            a = self.aisles[aisle]
            return f"{a.display} · {a.position(int(part[1:]))}"
        return node_id


def _project(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    """Parameter t in [0, 1] of the point on segment ab nearest p."""
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    length2 = dx * dx + dy * dy
    if length2 == 0:
        return 0.0
    t = ((p[0] - ax) * dx + (p[1] - ay) * dy) / length2
    return min(max(t, 0.0), 1.0)


def _intersect(a, b, c, d) -> tuple[float, float] | None:
    """Parameters (t, u) where segments ab and cd cross, or None."""
    r = (b[0] - a[0], b[1] - a[1])
    s = (d[0] - c[0], d[1] - c[1])
    denom = r[0] * s[1] - r[1] * s[0]
    if abs(denom) < 1e-9:
        return None
    qp = (c[0] - a[0], c[1] - a[1])
    t = (qp[0] * s[1] - qp[1] * s[0]) / denom
    u = (qp[0] * r[1] - qp[1] * r[0]) / denom
    eps = 1e-9
    if -eps <= t <= 1 + eps and -eps <= u <= 1 + eps:
        return min(max(t, 0.0), 1.0), min(max(u, 0.0), 1.0)
    return None


class _Walkway:
    def __init__(self, wid: str, a, b):
        self.id, self.a, self.b = wid, tuple(a), tuple(b)
        self.stops: list[tuple[float, str]] = []  # (t, node id) along the walkway

    def at(self, t: float) -> tuple[float, float]:
        return (self.a[0] + t * (self.b[0] - self.a[0]), self.a[1] + t * (self.b[1] - self.a[1]))

    @property
    def length(self) -> float:
        return math.dist(self.a, self.b)


# A walkway that dead-ends this close to another one (in feet) without touching it is
# almost certainly a tracing slip: the gap disconnects them, and routes detour around it.
NEAR_MISS_FT = 8.0


def _check_gaps(walkways: list["_Walkway"]) -> None:
    def gap(end, other) -> float:
        return math.dist(end, other.at(_project(end, other.a, other.b)))

    problems = []
    for w in walkways:
        for end in (w.a, w.b):
            others = [o for o in walkways if o is not w]
            if any(gap(end, o) <= 1e-6 for o in others):
                continue  # this end joins a walkway: connected
            for other in others:
                if _intersect(w.a, w.b, other.a, other.b):
                    continue  # they cross elsewhere: an overshoot, not a gap
                d = gap(end, other)
                if d <= NEAR_MISS_FT:
                    problems.append(f"walkway {w.id} ends {d:.1f} ft from {other.id} without joining it")
    if problems:
        raise ValueError("; ".join(problems) + ". Extend the walkway so they meet, or move it clear.")


def build_layout(data: dict) -> StoreLayout:
    frame = data.get("frame")
    if frame:
        scale, height = float(frame["scale"]), float(frame["height"])

        def T(xy) -> tuple[float, float]:
            return (xy[0] * scale, (height - xy[1]) * scale)

        size = (float(frame["width"]) * scale, height * scale)
    else:
        def T(xy) -> tuple[float, float]:
            return (float(xy[0]), float(xy[1]))

        size = tuple(data.get("size", (0, 0)))

    g = Graph()
    walkways: dict[str, _Walkway] = {}
    for w in data.get("walkways", []):
        if w["id"] in walkways:
            raise ValueError(f"duplicate walkway {w['id']}")
        walkways[w["id"]] = _Walkway(w["id"], T(w["from"]), T(w["to"]))

    def attach(wid: str, node_id: str, xy: tuple[float, float]) -> None:
        """Join node to its nearest point on walkway wid."""
        try:
            w = walkways[wid]
        except KeyError:
            raise ValueError(f"{node_id}: unknown walkway {wid!r}") from None
        t = _project(xy, w.a, w.b)
        px, py = w.at(t)
        if math.dist((px, py), xy) < 1e-6:
            w.stops.append((t, node_id))
            return
        jid = f"{wid}@{px:g},{py:g}"
        g.add_node(Node(jid, px, py, "walkway"))
        g.add_edge(node_id, jid)
        w.stops.append((t, jid))

    # Walkway ends and crossings.
    items = list(walkways.values())
    for w in items:
        for t, xy in ((0.0, w.a), (1.0, w.b)):
            nid = f"{w.id}@{xy[0]:g},{xy[1]:g}"
            g.add_node(Node(nid, xy[0], xy[1], "walkway"))
            w.stops.append((t, nid))
    for i, w1 in enumerate(items):
        for w2 in items[i + 1:]:
            hit = _intersect(w1.a, w1.b, w2.a, w2.b)
            if hit is None:
                continue
            x, y = w1.at(hit[0])
            nid = f"x@{x:g},{y:g}"
            g.add_node(Node(nid, x, y, "walkway"))
            w1.stops.append((hit[0], nid))
            w2.stops.append((hit[1], nid))

    aisles: dict[str, Aisle] = {}
    zones: dict[str, list[str]] = {}
    zone_labels: dict[str, str] = {}
    banks: list[tuple[str, tuple[float, float, float, float]]] = []
    for bank in data.get("aisle_banks", []):
        zone = str(bank["zone"]).upper()
        label = bank.get("label")
        if label:
            zone_labels.setdefault(zone, label)
        horizontal = bank.get("axis", "vertical") == "horizontal"
        if "span" in bank:
            end_a, end_b = bank["span"]
            joins = list(bank.get("attach", [None, None]))
            default_labels = ("left", "right") if horizontal else ("front", "back")
            first = bank["y"] if horizontal else bank["x"]
        else:  # the original form: vertical aisles, y: [front, back], front/back walkways
            end_a, end_b = bank["y"]
            joins = [bank["front"], bank["back"]]
            default_labels = ("front", "back")
            first = bank["x"]
        labels = tuple(bank.get("end_labels", default_labels))
        n_sec = int(bank.get("sections", 6))
        ends_xy = []
        for k in range(int(bank["count"])):
            number = int(bank.get("first", 1)) + k
            pos = first + k * bank["spacing"]
            a_img, b_img = ((end_a, pos), (end_b, pos)) if horizontal else ((pos, end_a), (pos, end_b))
            a, b = T(a_img), T(b_img)
            ends_xy += [a, b]
            aid = f"{zone}{number}"
            if aid in aisles:
                raise ValueError(f"duplicate aisle {aid}")
            ids = [f"{aid}:a"]
            g.add_node(Node(ids[0], a[0], a[1], "aisle_end"))
            for s in range(1, n_sec + 1):
                f = (s - 0.5) / n_sec
                sid = f"{aid}:s{s}"
                g.add_node(Node(sid, a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]), "section"))
                g.add_edge(ids[-1], sid)
                ids.append(sid)
            ids.append(f"{aid}:b")
            g.add_node(Node(ids[-1], b[0], b[1], "aisle_end"))
            g.add_edge(ids[-2], ids[-1])
            for node_id, xy, wid in ((ids[0], a, joins[0]), (ids[-1], b, joins[1])):
                if wid:
                    attach(wid, node_id, xy)
            if not (joins[0] or joins[1]):
                raise ValueError(f"aisle {aid} joins no walkway")
            aisles[aid] = Aisle(aid, zone, number, label, tuple(ids), labels,
                                (bool(joins[0]), bool(joins[1])))
            zones.setdefault(zone, []).append(aid)
        xs, ys = [p[0] for p in ends_xy], [p[1] for p in ends_xy]
        banks.append((label or zone, (min(xs), min(ys), max(xs), max(ys))))

    points: dict[str, Node] = {}
    departments: dict[str, str] = {}
    for p in data.get("points", []):
        x, y = T((p["x"], p["y"]))
        node = g.add_node(Node(p["id"], x, y, p.get("kind", "department"), p.get("label", p["id"])))
        points[node.id] = node
        attach(p["walkway"], node.id, (x, y))
        if node.kind == "department":
            for name in [node.label, *p.get("aliases", [])]:
                departments.setdefault(name.lower(), node.id)

    _check_gaps(items)

    # Chain each walkway's nodes in order.
    for w in items:
        stops = sorted(w.stops)
        for (t1, n1), (t2, n2) in zip(stops, stops[1:]):
            g.add_edge(n1, n2, (t2 - t1) * w.length)

    defaults = data.get("defaults", {})
    layout = StoreLayout(
        id=data["id"],
        name=data.get("name", data["id"]),
        graph=g,
        aisles=aisles,
        points=points,
        departments=departments,
        walkways=[(w.a, w.b) for w in items],
        size=size,
        default_start=defaults.get("start") or next(p.id for p in points.values() if p.kind == "entrance"),
        default_end=defaults.get("end") or next(p.id for p in points.values() if p.kind == "checkout"),
        approximate=bool(data.get("approximate", True)),
        notes=data.get("notes", ""),
        zone_labels=zone_labels,
        zones=zones,
        banks=banks,
    )
    for pid in (layout.default_start, layout.default_end):
        if pid not in points:
            raise ValueError(f"default point {pid!r} is not defined")
    return layout
