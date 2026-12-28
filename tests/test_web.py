from fastapi.testclient import TestClient

from aislepath.web.app import app

client = TestClient(app)


def test_page_and_health():
    assert client.get("/").status_code == 200
    assert client.get("/healthz").json() == {"status": "ok"}


def test_page_fetches_its_manifest_with_credentials():
    # Browsers fetch a manifest without cookies unless told to; behind a login proxy that
    # gets the login page instead, and "Add to Home Screen" loses the app's name and icon.
    assert 'rel="manifest" href="manifest.webmanifest" crossorigin="use-credentials"' in client.get("/").text


def test_manifest_and_icon():
    m = client.get("/manifest.webmanifest")
    assert m.headers["content-type"].startswith("application/manifest+json")
    assert m.json()["display"] == "standalone"
    assert client.get("/icon.svg").text.startswith("<svg")


def test_store_info_has_defaults():
    info = client.get("/api/store").json()
    assert info["default_start"] == "entrance_grocery"
    assert info["default_end"] == "self_checkout"
    assert {p["id"] for p in info["starts"]} == {"entrance_grocery", "entrance_gm"}


def test_route_places_items_without_aisles():
    body = {"items": [
        {"id": "1", "name": "cheddar"},
        {"id": "2", "name": "Cheerios"},
        {"id": "3", "name": "batteries", "aisle": "E5"},
        {"id": "4", "name": "flux capacitor"},
        {"id": "5", "name": "milk"},
    ]}
    r = client.post("/api/route", json=body).json()
    placed = {i["id"]: s for s in r["stops"] for i in s["items"]}
    assert placed["1"]["where"] == "Dairy" and placed["1"]["category"] == "Cheese, Dairy"
    assert placed["2"]["where"].startswith("Grocery 3")
    assert placed["3"]["where"].startswith("Electronics")  # E5 isn't on the map: by category
    assert [u["id"] for u in r["unplaced"]] == ["4"]
    assert r["svg"].startswith("<svg") and r["distance_ft"] > 0


def test_store_lists_areas_to_move_items_to():
    areas = {a["id"]: a["label"] for a in client.get("/api/store").json()["areas"]}
    assert areas["SNACKS"] == "Snacks & Bev"
    assert areas["bakery"] == "Bakery"


def test_route_honours_a_chosen_place():
    r = client.post("/api/route", json={"items": [{"id": "1", "name": "milk", "place": "SNACKS"}]}).json()
    stop = r["stops"][0]
    assert stop["where"].startswith("Snacks & Bev")
    assert stop["items"][0]["moved"] is True


def test_route_start_and_end_options():
    r = client.post("/api/route", json={"items": [], "start": "entrance_gm", "end": "lanes"}).json()
    assert (r["start"], r["end"]) == ("entrance_gm", "lanes")
    # An unknown choice (say, from an old saved setting) falls back to the default.
    r = client.post("/api/route", json={"items": [], "start": "gone"}).json()
    assert r["start"] == "entrance_grocery"
