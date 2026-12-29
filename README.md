# aislepath

The shortest walk through a store for a shopping list.

Each item is placed by product type on a hand-traced map of the store, and the stops are
ordered from entrance to checkout: exactly up to 13 stops (Held-Karp), heuristically
beyond (nearest neighbor + 2-opt). You get a pick list, the distance and a map, from a
CLI or a phone web app.

```bash
pip install -e ".[web]"
router plan list.txt --svg route.svg    # one item per line
uvicorn aislepath.web.app:app           # the web app
```

Or `docker run -p 8000:8000 ghcr.io/beaverdamlabs/aislepath:0.2.4`.

Store maps and product placement live in `src/aislepath/data/`.

Not affiliated with Walmart. [MIT](LICENSE).
