"""Where store maps and item locations come from.

Both sit behind small interfaces so the data can come from hand-authored files today and
from somewhere else later, and so the layout and the item table can change independently.
"""

from __future__ import annotations

import difflib
import re
from importlib import resources
from pathlib import Path
from typing import Protocol

import yaml

from aislepath.store import Location, StoreLayout, build_layout


class StoreMapSource(Protocol):
    def stores(self) -> list[str]: ...

    def load(self, store_id: str) -> StoreLayout: ...


class ItemLocator(Protocol):
    def locate(self, store_id: str, name: str) -> Location | None: ...


def _data_root() -> Path:
    return Path(str(resources.files("aislepath") / "data" / "stores"))


class YamlStoreMapSource:
    """Layouts in <root>/<store>/layout.yaml (the package's own data by default)."""

    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else _data_root()
        self._cache: dict[str, StoreLayout] = {}

    def stores(self) -> list[str]:
        return sorted(p.parent.name for p in self.root.glob("*/layout.yaml"))

    def load(self, store_id: str) -> StoreLayout:
        if store_id not in self._cache:
            path = self.root / store_id / "layout.yaml"
            if not path.exists():
                raise KeyError(f"no layout for store {store_id!r} (have: {', '.join(self.stores())})")
            self._cache[store_id] = build_layout(yaml.safe_load(path.read_text(encoding="utf-8")))
        return self._cache[store_id]


def normalize(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w%&' ]+", " ", name.lower())).strip()


class YamlItemLocator:
    """Exact item names (and aliases) in <root>/<store>/items.yaml: per-store overrides.

    Plurals are folded, so "bagels" finds "bagel". Anything looser is the category
    locator's job.
    """

    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else _data_root()
        self._tables: dict[str, dict[tuple[str, ...], Location]] = {}

    def _table(self, store_id: str) -> dict[tuple[str, ...], Location]:
        if store_id not in self._tables:
            table: dict[tuple[str, ...], Location] = {}
            path = self.root / store_id / "items.yaml"
            if path.exists():
                data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                for item in data.get("items", []):
                    loc = Location(
                        department=item.get("department"),
                        aisle=item.get("aisle"),
                        section=item.get("section"),
                        side=item.get("side"),
                    )
                    for name in [item["name"], *item.get("aliases", [])]:
                        table[_terms(name)] = loc
            self._tables[store_id] = table
        return self._tables[store_id]

    def locate(self, store_id: str, name: str) -> Location | None:
        return self._table(store_id).get(_terms(name))


_IRREGULAR = {"loaves": "loaf", "knives": "knife", "leaves": "leaf", "mice": "mouse"}


def stem(word: str) -> str:
    """A lookup key that a word's singular and plural share: berries/berry -> berry,
    cookies/cookie -> cooky, tomatoes -> tomato, chips -> chip. Not always a real word."""
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    if len(word) > 3 and word.endswith("ie"):
        return word[:-2] + "y"
    if len(word) <= 3 or not word.endswith("s") or word.endswith(("ss", "us", "is")):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("oes", "ches", "shes", "xes", "sses")):
        return word[:-2]
    return word[:-1]


def _terms(text: str) -> tuple[str, ...]:
    return tuple(stem(w) for w in normalize(text).split())


class CategoryLocator:
    """Places an item by what kind of product it is.

    data/categories.yaml (the same for every store) maps words to a category; the store's
    categories.yaml maps each category to a place. The longest matching phrase wins, so
    "peanut butter" isn't filed under butter. A word one typo away from a known one
    ("banannas") still matches, as a last resort.
    """

    def __init__(self, root: Path | None = None, categories: Path | None = None):
        self.root = Path(root) if root else _data_root()
        cat_path = Path(categories) if categories else self.root.parent / "categories.yaml"
        data = yaml.safe_load(cat_path.read_text(encoding="utf-8")) if cat_path.exists() else {}
        self.labels: dict[str, str] = {}
        self.phrases: dict[tuple[str, ...], str] = {}
        for cid, cat in (data or {}).get("categories", {}).items():
            self.labels[cid] = cat.get("label", cid)
            for term in [cid.replace("_", " "), *cat.get("terms", [])]:
                self.phrases.setdefault(_terms(term), cid)
        self._vocab = sorted({w for phrase in self.phrases for w in phrase if len(w) >= 4})
        self._places: dict[str, dict[str, Location]] = {}

    def _store(self, store_id: str) -> dict[str, Location]:
        if store_id not in self._places:
            places: dict[str, Location] = {}
            path = self.root / store_id / "categories.yaml"
            if path.exists():
                data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                for cid, loc in data.get("locations", {}).items():
                    places[cid] = Location(
                        department=loc.get("department"), aisle=loc.get("aisle"),
                        section=loc.get("section"), side=loc.get("side"),
                        category=self.labels.get(cid, cid),
                    )
            self._places[store_id] = places
        return self._places[store_id]

    def category(self, name: str) -> str | None:
        """The category id for an item name, or None."""
        words = _terms(name)
        found = self._match(words)
        if found is None:
            fixed = tuple(self._closest(w) for w in words)
            if fixed != words:
                found = self._match(fixed)
        return found

    def _match(self, words: tuple[str, ...]) -> str | None:
        # The last word is usually what the thing is ("peanut butter cookies" are cookies,
        # "apple juice" is juice), so first the longest phrase ending there...
        for n in range(len(words), 0, -1):
            cid = self.phrases.get(words[len(words) - n:])
            if cid:
                return cid
        # ...then the longest anywhere, the later one among equals ("tide pods").
        for n in range(len(words) - 1, 0, -1):
            for i in range(len(words) - n - 1, -1, -1):
                cid = self.phrases.get(words[i:i + n])
                if cid:
                    return cid
        return None

    def _closest(self, word: str) -> str:
        if len(word) < 4 or word in self._vocab:
            return word
        match = difflib.get_close_matches(word, self._vocab, n=1, cutoff=0.8)
        return match[0] if match else word

    def locate(self, store_id: str, name: str) -> Location | None:
        cid = self.category(name)
        return self._store(store_id).get(cid) if cid else None


class ChainLocator:
    """Asks each locator in turn; the first answer wins."""

    def __init__(self, *locators: ItemLocator):
        self.locators = locators

    def locate(self, store_id: str, name: str) -> Location | None:
        for loc in self.locators:
            found = loc.locate(store_id, name)
            if found is not None:
                return found
        return None


def default_locator(root: Path | None = None) -> ChainLocator:
    """The store's own item table first, then placement by category."""
    return ChainLocator(YamlItemLocator(root), CategoryLocator(root))
