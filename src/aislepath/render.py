"""Drawing a plan: an SVG map, a plain-text pick list, and an ASCII map as a fallback."""

from __future__ import annotations

from html import escape

from aislepath.planner import Plan

ROUTE = "#1f6f5c"
STOP = "#f2a93b"


def _feet(d: float) -> str:
    return f"{d:,.0f} ft"


def pick_list(plan: Plan) -> str:
    s = plan.store
    lines = [f"{s.name}", f"Start: {s.points[plan.start].label}  ->  End: {s.points[plan.end].label}"]
    if s.approximate:
        lines.append("(approximate store layout)")
    lines.append("")
    for stop in plan.stops:
        head = f"{stop.number:>2}. {stop.where}"
        if stop.enter:
            head += f"  (enter from the {stop.enter})"
        lines.append(f"{head:<54} {_feet(stop.distance):>9}")
        for item in stop.items:
            side = stop.sides.get(item.name)
            lines.append(f"      [ ] {item.name}" + (f"  ({'left' if side == 'L' else 'right'})" if side else ""))
    if plan.unplaced:
        lines.append("")
        lines.append("    Not on the map (find these on the way):")
        for item in plan.unplaced:
            lines.append(f"      [ ] {item.name}" + (f"  ({item.aisle})" if item.aisle else ""))
    lines.append("")
    lines.append(f"    -> {s.points[plan.end].label}")
    lines.append(f"Total walk: {_feet(plan.distance)}  ({len(plan.stops)} stops, {plan.method})")
    return "\n".join(lines)


def svg(plan: Plan, width_px: int | None = 900) -> str:
    """The store from above, front wall at the bottom, with the route and numbered stops."""
    s = plan.store
    g = s.graph
    w, h = s.size
    pad = 45  # room for labels on points at the walls
    vb_w, vb_h = w + 2 * pad, h + 2 * pad

    def X(x: float) -> float:
        return x + pad

    def Y(y: float) -> float:
        return h - y + pad  # flip so the front of the store is at the bottom

    size = f' width="{width_px}" height="{width_px * vb_h / vb_w:.0f}"' if width_px else ""
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vb_w:g} {vb_h:g}"{size} '
        'font-family="sans-serif">',
        f'<rect x="{X(0)}" y="{Y(h)}" width="{w}" height="{h}" fill="#f7f8fa" stroke="#9aa5b1" stroke-width="2" rx="4"/>',
    ]
    for a, b in s.walkways:
        out.append(f'<line x1="{X(a[0]):g}" y1="{Y(a[1]):g}" x2="{X(b[0]):g}" y2="{Y(b[1]):g}" '
                   'stroke="#e3e7eb" stroke-width="8" stroke-linecap="round"/>')
    for aisle in s.aisles.values():
        a, b = g.nodes[aisle.nodes[0]], g.nodes[aisle.nodes[-1]]
        out.append(f'<line x1="{X(a.x):g}" y1="{Y(a.y):g}" x2="{X(b.x):g}" y2="{Y(b.y):g}" '
                   f'stroke="#cfd6dd" stroke-width="4.5"><title>{escape(aisle.display)}</title></line>')
    for label, (x0, y0, x1, y1) in s.banks:
        cx, cy = X((x0 + x1) / 2), Y((y0 + y1) / 2)
        # Narrow areas get their label turned on its side, as the app's map does.
        turn = f' transform="rotate(-90 {cx:g} {cy:g})"' if (x1 - x0) < len(label) * 3.6 < (y1 - y0) * 1.5 else ""
        out.append(f'<text x="{cx:g}" y="{cy + 3:g}" font-size="7.5" fill="#3e4c59" text-anchor="middle"{turn} '
                   f'paint-order="stroke" stroke="#f7f8fa" stroke-width="3">{escape(label)}</text>')
    for p in s.points.values():
        color = {"entrance": "#2e7d32", "checkout": "#2e7d32"}.get(p.kind, "#7b8794")
        out.append(f'<circle cx="{X(p.x):g}" cy="{Y(p.y):g}" r="3.5" fill="{color}"/>')
        out.append(f'<text x="{X(p.x):g}" y="{Y(p.y) + (11 if p.y < 40 else -6):g}" font-size="7.5" fill="#3e4c59" '
                   f'text-anchor="middle" paint-order="stroke" stroke="#f7f8fa" stroke-width="2.5">'
                   f'{escape(p.label or p.id)}</text>')

    pts = " ".join(f"{X(g.nodes[n].x):g},{Y(g.nodes[n].y):g}" for n in plan.path)
    out.append(f'<polyline points="{pts}" fill="none" stroke="{ROUTE}" stroke-width="3" stroke-opacity="0.85" '
               'stroke-linejoin="round" stroke-linecap="round"/>')
    for stop in plan.stops:
        n = g.nodes[stop.node]
        names = ", ".join(i.name for i in stop.items)
        out.append(f'<g><title>{stop.number}. {escape(stop.where)}: {escape(names)}</title>'
                   f'<circle cx="{X(n.x):g}" cy="{Y(n.y):g}" r="7" fill="{STOP}" stroke="#1d2329" stroke-width="1"/>'
                   f'<text x="{X(n.x):g}" y="{Y(n.y) + 3:g}" font-size="8" font-weight="700" text-anchor="middle">'
                   f'{stop.number}</text></g>')
    for pid, tag in ((plan.start, "Start"), (plan.end, "End")):
        p = s.points[pid]
        out.append(f'<circle cx="{X(p.x):g}" cy="{Y(p.y):g}" r="6" fill="none" stroke="#2e7d32" stroke-width="2.5">'
                   f'<title>{tag}: {escape(p.label or pid)}</title></circle>')
    if s.approximate:
        out.append(f'<text x="{X(w) - 4:g}" y="{Y(h) + 12:g}" font-size="9" fill="#9aa5b1" text-anchor="end">'
                   'approximate layout</text>')
    out.append("</svg>")
    return "\n".join(out)


def ascii_map(plan: Plan, cell_ft: float = 10, row_ft: float = 15) -> str:
    """A character map: | and = aisles, . walkways, * route, 1-9 a-z stops, S start, E end."""
    s = plan.store
    g = s.graph
    w, h = s.size
    cols, rows = int(w / cell_ft) + 1, int(h / row_ft) + 1
    grid = [[" "] * cols for _ in range(rows)]

    def cell(x: float, y: float) -> tuple[int, int]:
        return rows - 1 - min(rows - 1, max(0, round(y / row_ft))), min(cols - 1, max(0, round(x / cell_ft)))

    def line(a, b, ch, over=" "):
        steps = int(max(abs(b[0] - a[0]) / cell_ft, abs(b[1] - a[1]) / row_ft)) + 1
        for i in range(steps + 1):
            t = i / steps
            r, c = cell(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            if grid[r][c] in over:
                grid[r][c] = ch

    for a, b in s.walkways:
        line(a, b, ".")
    for aisle in s.aisles.values():
        f, b = g.nodes[aisle.nodes[0]], g.nodes[aisle.nodes[-1]]
        line((f.x, f.y), (b.x, b.y), "|" if abs(f.x - b.x) < abs(f.y - b.y) else "=", " .")
    for n1, n2 in zip(plan.path, plan.path[1:]):
        a, b = g.nodes[n1], g.nodes[n2]
        line((a.x, a.y), (b.x, b.y), "*", " .|")
    marks = "123456789abcdefghijklmnopqrstuvwxyz"
    for stop in plan.stops:
        n = g.nodes[stop.node]
        r, c = cell(n.x, n.y)
        grid[r][c] = marks[stop.number - 1] if stop.number <= len(marks) else "#"
    for pid, ch in ((plan.start, "S"), (plan.end, "E")):
        p = s.points[pid]
        r, c = cell(p.x, p.y)
        grid[r][c] = ch
    border = "+" + "-" * cols + "+"
    body = [border, *("|" + "".join(row) + "|" for row in grid), border]
    body.append("front of store at the bottom · S start · E end · * route")
    return "\n".join(body)
