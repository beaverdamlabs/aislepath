from aislepath.aisles import AisleCode, parse_aisle, serpentine


def test_parse_aisle_codes():
    assert parse_aisle("A12") == AisleCode("A", 12)
    assert parse_aisle("a-12") == AisleCode("A", 12)
    assert parse_aisle("Aisle E5") == AisleCode("E", 5)
    assert parse_aisle("Grocery 7") == AisleCode("GROCERY", 7)
    assert parse_aisle("12") == AisleCode("", 12)
    assert parse_aisle("front") is None
    assert parse_aisle("") is None
    assert parse_aisle(None) is None


def test_serpentine_order():
    codes = ["A12", "A3", None, "a-12", "Produce 1", "12", "A7"]
    stops = serpentine(codes)
    assert [s.index for s in stops] == [5, 1, 6, 0, 3, 4, 2]
    assert [s.direction for s in stops] == ["up", "down", "up", "down", "down", "up", None]
