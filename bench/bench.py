"""Benchmark: plan routes for random lists of 10, 25 and 50 items in the included store layout.

Two kinds of list:
- products: random product names from the category taxonomy. Items in the same place
  share a stop, so there are fewer stops than items.
- spots: random distinct aisle sections and departments, one stop per item (the worst case).

For each, it reports the median time to plan (locating, distance table, ordering, path)
and the walk compared with visiting the stops in list order.

    python bench/bench.py [--trials 5]
"""

from __future__ import annotations

import argparse
import random
import statistics
import time

import yaml

from aislepath.graph import DistanceTable
from aislepath.ordering import path_length
from aislepath.planner import ListItem, plan_route
from aislepath.sources import YamlStoreMapSource, _data_root, default_locator
from aislepath.store import Location

SIZES = (10, 25, 50)


def product_names() -> list[str]:
    data = yaml.safe_load((_data_root().parent / "categories.yaml").read_text())
    return sorted({t for c in data["categories"].values() for t in c["terms"]})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=5)
    args = ap.parse_args()

    store = YamlStoreMapSource().load("supercenter")
    locator = default_locator()
    names = product_names()
    spots = sorted(n for n in store.graph.nodes if ":s" in n) + sorted(store.departments.values())
    pinned = _Pinned(store)

    print(f"{'list':<9}{'items':>6}{'stops':>7}  {'method':<24}{'plan ms':>9}{'walk ft':>9}{'in order ft':>13}{'saved':>7}")
    for kind in ("products", "spots"):
        for size in SIZES:
            times, walks, naive, stops, methods = [], [], [], [], set()
            for trial in range(args.trials):
                rng = random.Random(size * 1000 + trial)
                pool = names if kind == "products" else spots
                items = [ListItem(n) for n in rng.sample(pool, size)]
                t0 = time.perf_counter()
                plan = plan_route(store, items, locator if kind == "products" else pinned)
                times.append((time.perf_counter() - t0) * 1000)
                walks.append(plan.distance)
                stops.append(len(plan.stops))
                methods.add(plan.method)
                # Same stops, visited in the order they were first listed.
                order_nodes = [store.default_start, *[s.node for s in sorted(plan.stops, key=_first_index(items))], store.default_end]
                table = DistanceTable.build(store.graph, order_nodes)
                naive.append(path_length(table.dist, list(range(len(order_nodes)))))
            walk, base = statistics.median(walks), statistics.median(naive)
            print(f"{kind:<9}{size:>6}{statistics.median(stops):>7.0f}  {'/'.join(sorted(methods)):<24}"
                  f"{statistics.median(times):>9.1f}{walk:>9,.0f}{base:>13,.0f}{1 - walk / base:>7.0%}")


def _first_index(items):
    pos = {it.name: i for i, it in reversed(list(enumerate(items)))}
    return lambda stop: min(pos.get(i.name, 0) for i in stop.items)


class _Pinned:
    """A locator for the "spots" lists, whose item names are graph node ids."""

    def __init__(self, store):
        self.store = store

    def locate(self, store_id, name):
        aisle, _, sec = name.partition(":")
        if sec:
            return Location(aisle=aisle, section=int(sec[1:]))
        return Location(department=self.store.graph.nodes[name].label)


if __name__ == "__main__":
    main()
