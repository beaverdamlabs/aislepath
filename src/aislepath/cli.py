"""router: plan a walk through a store from the command line."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from aislepath.ordering import EXACT_LIMIT
from aislepath.planner import parse_list, plan_route
from aislepath.render import ascii_map, pick_list, svg
from aislepath.sources import YamlStoreMapSource, default_locator


def plan_json(plan) -> dict:
    return {
        "store": plan.store.id,
        "start": plan.start,
        "end": plan.end,
        "method": plan.method,
        "distance_ft": round(plan.distance, 1),
        "stops": [
            {
                "number": s.number,
                "where": s.where,
                "enter": s.enter,
                "distance_ft": round(s.distance, 1),
                "items": [i.name for i in s.items],
            }
            for s in plan.stops
        ],
        "unplaced": [{"name": i.name, "aisle": i.aisle} for i in plan.unplaced],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="router", description=__doc__)
    ap.add_argument("--data", type=Path, help="folder of store data (default: the bundled stores)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("plan", help="plan a route for a shopping list")
    p.add_argument("list", help='list file, one item per line ("milk, A12"), or - for stdin')
    p.add_argument("--store", default="supercenter")
    p.add_argument("--start", help="entrance id (see `router points`)")
    p.add_argument("--end", help="checkout id (see `router points`)")
    p.add_argument("--svg", type=Path, help="write the route map to this SVG file")
    p.add_argument("--ascii", action="store_true", help="print an ASCII map too")
    p.add_argument("--json", action="store_true", help="print the plan as JSON")
    p.add_argument("--exact-limit", type=int, default=EXACT_LIMIT,
                   help=f"most stops to order exactly with Held-Karp (default {EXACT_LIMIT})")

    sub.add_parser("stores", help="list the stores with a layout")
    pts = sub.add_parser("points", help="list a store's entrances and checkouts")
    pts.add_argument("--store", default="supercenter")

    args = ap.parse_args(argv)
    maps = YamlStoreMapSource(args.data)

    if args.cmd == "stores":
        for sid in maps.stores():
            print(f"{sid}\t{maps.load(sid).name}")
        return 0

    try:
        store = maps.load(args.store)
    except KeyError as e:
        print(f"router: {e.args[0]}", file=sys.stderr)
        return 2

    if args.cmd == "points":
        for p_ in store.starts() + store.ends():
            mark = " (default)" if p_.id in (store.default_start, store.default_end) else ""
            print(f"{p_.kind:<9}{p_.id:<20}{p_.label}{mark}")
        return 0

    text = sys.stdin.read() if args.list == "-" else Path(args.list).read_text(encoding="utf-8")
    try:
        plan = plan_route(store, parse_list(text), default_locator(args.data),
                          args.start, args.end, args.exact_limit)
    except ValueError as e:
        print(f"router: {e}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(plan_json(plan), indent=2))
    else:
        print(pick_list(plan))
    if args.ascii:
        print()
        print(ascii_map(plan))
    if args.svg:
        args.svg.write_text(svg(plan), encoding="utf-8")
        print(f"\nmap: {args.svg}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
