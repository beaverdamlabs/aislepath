from pathlib import Path

import pytest
import yaml

from aislepath.sources import CategoryLocator, YamlItemLocator, YamlStoreMapSource, default_locator, stem

DATA = Path(__file__).resolve().parents[1] / "src" / "aislepath" / "data"


@pytest.fixture(scope="module")
def cats():
    return CategoryLocator()


@pytest.mark.parametrize("plural,singular", [
    ("bananas", "banana"), ("berries", "berry"), ("cookies", "cookie"), ("brownies", "brownie"),
    ("tomatoes", "tomato"), ("chips", "chip"), ("boxes", "box"), ("eggs", "egg"), ("pies", "pie"),
])
def test_plural_and_singular_share_a_stem(plural, singular):
    assert stem(plural) == stem(singular)


@pytest.mark.parametrize("word", ["glass", "hummus", "gas", "swiss", "asparagus"])
def test_words_ending_in_s_that_are_not_plurals(word):
    assert stem(word) == word


@pytest.mark.parametrize("name,category", [
    ("cheddar", "cheese"),
    ("Organic Bananas", "produce_fruit"),
    ("Cheerios", "breakfast"),
    ("peanut butter", "spreads"),  # not butter
    ("butter", "dairy"),
    ("ice cream", "frozen"),  # not cream
    ("apple juice", "juice"),  # the noun wins over the fruit
    ("hot dog buns", "bread"),  # not meat, not dog
    ("mac and cheese", "pasta"),
    ("chicken noodle soup", "soup"),
    ("black pepper", "spices_oil"),
    ("green peppers", "produce_veg"),
    ("banannas", "produce_fruit"),  # typo
    ("strawberies", "produce_fruit"),
    ("AA batteries", "batteries"),
    ("2% milk", "dairy"),
    ("peanut butter cookies", "cookies_crackers"),  # the last word says what it is
    ("Tide pods", "laundry"),  # "pods" alone means nothing; fall back to "tide"
    ("strawberry yogurt", "dairy"),
])
def test_category_matching(cats, name, category):
    assert cats.category(name) == category


def test_unknown_items_have_no_category(cats):
    assert cats.category("flux capacitor") is None
    assert cats.category("") is None


def test_each_term_belongs_to_one_category():
    data = yaml.safe_load((DATA / "categories.yaml").read_text())
    seen = {}
    for cid, cat in data["categories"].items():
        for term in cat["terms"]:
            key = " ".join(stem(w) for w in term.lower().split())
            assert key not in seen or seen[key] == cid, f"{term!r} in {seen.get(key)} and {cid}"
            seen[key] = cid


def test_every_category_has_a_place_in_supercenter_and_it_is_on_the_map():
    data = yaml.safe_load((DATA / "categories.yaml").read_text())
    places = yaml.safe_load((DATA / "stores" / "supercenter" / "categories.yaml").read_text())["locations"]
    assert set(places) == set(data["categories"])
    store = YamlStoreMapSource().load("supercenter")
    cats = CategoryLocator()
    for cid in data["categories"]:
        loc = cats._store("supercenter")[cid]
        assert store.node_for(loc) is not None, cid


def test_item_table_overrides_category():
    loc = default_locator().locate("supercenter", "tortilla chips")
    assert (loc.aisle, loc.section, loc.side) == ("SNACKS1", 2, "L")
    assert YamlItemLocator().locate("supercenter", "peanut butter cookies") is None
    assert default_locator().locate("supercenter", "peanut butter cookies").category == "Cookies & crackers"
