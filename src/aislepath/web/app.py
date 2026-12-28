"""The phone page and its JSON API, on top of the router."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel

from aislepath.planner import ListItem, plan_route
from aislepath.render import svg
from aislepath.sources import YamlStoreMapSource, default_locator

INDEX_HTML = Path(__file__).with_name("index.html")
STORE = os.environ.get("AISLEPATH_STORE", "supercenter")

app = FastAPI(title="Aislepath")
maps = YamlStoreMapSource()
locator = default_locator()


class Item(BaseModel):
    id: str
    name: str
    aisle: str | None = None
    place: str | None = None  # an area or department id from /api/store, chosen on the phone


class RouteRequest(BaseModel):
    items: list[Item]
    start: str | None = None
    end: str | None = None


class StopItem(BaseModel):
    id: str
    name: str
    side: str | None = None
    moved: bool = False  # placed where the shopper chose


class Stop(BaseModel):
    number: int
    where: str
    category: str | None
    enter: str | None
    distance_ft: float
    items: list[StopItem]


class Unplaced(BaseModel):
    id: str
    name: str
    aisle: str | None


class RouteResponse(BaseModel):
    store: str
    start: str
    end: str
    method: str
    distance_ft: float
    stops: list[Stop]
    unplaced: list[Unplaced]
    svg: str


class Point(BaseModel):
    id: str
    label: str


class StoreInfo(BaseModel):
    id: str
    name: str
    approximate: bool
    starts: list[Point]
    ends: list[Point]
    default_start: str
    default_end: str
    areas: list[Point]


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX_HTML.read_text(encoding="utf-8")


ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="14" fill="#1f6f5c"/>'
    '<path d="M14 46 L14 30 L30 30 L30 18 L50 18" fill="none" stroke="#f2a93b" stroke-width="6" '
    'stroke-linecap="round" stroke-linejoin="round"/>'
    '<circle cx="50" cy="18" r="5" fill="#fff"/><circle cx="14" cy="46" r="5" fill="#fff"/></svg>'
)


@app.get("/icon.svg")
def icon() -> Response:
    return Response(ICON, media_type="image/svg+xml", headers={"Cache-Control": "max-age=86400"})


@app.get("/manifest.webmanifest")
def manifest() -> JSONResponse:
    """Lets the page be added to a phone's home screen and open like an app."""
    return JSONResponse({
        "name": "Aislepath",
        "short_name": "Aislepath",
        "start_url": ".",
        "display": "standalone",
        "background_color": "#f4f6f8",
        "theme_color": "#1f6f5c",
        "icons": [{"src": "icon.svg", "sizes": "any", "type": "image/svg+xml"}],
    }, media_type="application/manifest+json")


@app.get("/api/store")
def api_store() -> StoreInfo:
    s = maps.load(STORE)
    return StoreInfo(
        id=s.id, name=s.name, approximate=s.approximate,
        starts=[Point(id=p.id, label=p.label or p.id) for p in s.starts()],
        ends=[Point(id=p.id, label=p.label or p.id) for p in s.ends()],
        default_start=s.default_start, default_end=s.default_end,
        areas=sorted((Point(id=i, label=label) for i, label in s.areas()), key=lambda p: p.label),
    )


@app.post("/api/route")
def api_route(req: RouteRequest) -> RouteResponse:
    store = maps.load(STORE)
    places = {pid for pid, _ in store.areas()}
    items = [ListItem(i.name, i.aisle or None, i.id, i.place if i.place in places else None)
             for i in req.items]
    start = req.start if req.start in store.points else None
    end = req.end if req.end in store.points else None
    try:
        plan = plan_route(store, items, locator, start, end)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None

    stops = []
    for s in plan.stops:
        cats: list[str] = []
        for i in s.items:
            loc = None if (i.aisle or i.place) else locator.locate(store.id, i.name)
            if loc and loc.category and loc.category not in cats:
                cats.append(loc.category)
        category = ", ".join(cats) or None
        stops.append(Stop(
            number=s.number, where=s.where, category=category, enter=s.enter,
            distance_ft=round(s.distance), items=[
                StopItem(id=i.id or "", name=i.name, side=s.sides.get(i.name), moved=bool(i.place))
                for i in s.items
            ],
        ))
    return RouteResponse(
        store=store.id, start=plan.start, end=plan.end, method=plan.method,
        distance_ft=round(plan.distance), stops=stops,
        unplaced=[Unplaced(id=i.id or "", name=i.name, aisle=i.aisle) for i in plan.unplaced],
        svg=svg(plan, width_px=None),
    )


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}
