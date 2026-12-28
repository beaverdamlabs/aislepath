"""Aisle codes as the Walmart app shows them, and the simple serpentine sort.

The serpentine sort is the fallback for stores (or items) the store graph can't place:
group by department/letter, aisles in numeric order, alternate direction, unknowns last.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_AISLE_WORD = re.compile(r"\baisle\b", re.IGNORECASE)
_CODE = re.compile(r"^([A-Za-z]+(?:\s+[A-Za-z]+)*)?[\s\-#]*(\d+)")


@dataclass(frozen=True)
class AisleCode:
    zone: str  # "A", "PRODUCE", or "" for a bare number
    number: int

    @property
    def label(self) -> str:
        if not self.zone:
            return str(self.number)
        if len(self.zone) <= 2:
            return f"{self.zone}{self.number}"
        return f"{self.zone.title()} {self.number}"


def parse_aisle(code: str | None) -> AisleCode | None:
    """Parse "A12", "a-12", "Aisle A12", "Grocery 7", "12". None if there's no aisle number."""
    if not code:
        return None
    text = _AISLE_WORD.sub(" ", code).strip()
    match = _CODE.match(text)
    if not match:
        return None
    return AisleCode((match.group(1) or "").strip().upper(), int(match.group(2)))


def _zone_key(zone: str) -> tuple[int, str]:
    # Bare numbers first, then letter zones (A, B, ...), then named departments.
    if zone == "":
        return (0, "")
    if len(zone) <= 2:
        return (1, zone)
    return (2, zone)


@dataclass(frozen=True)
class SerpentineStop:
    index: int  # position in the input list
    code: AisleCode | None
    direction: str | None  # "up" (front to back) / "down", None when the aisle is unknown


def serpentine(codes: list[str | None]) -> list[SerpentineStop]:
    """Order aisle codes into a serpentine walk. Returns stops pointing back at the input."""
    known = [(c, i) for i, raw in enumerate(codes) if (c := parse_aisle(raw)) is not None]
    unknown = [i for i, raw in enumerate(codes) if parse_aisle(raw) is None]
    known.sort(key=lambda pair: (_zone_key(pair[0].zone), pair[0].number, pair[1]))

    stops: list[SerpentineStop] = []
    directions: dict[AisleCode, str] = {}
    for code, i in known:
        if code not in directions:
            directions[code] = "up" if len(directions) % 2 == 0 else "down"
        stops.append(SerpentineStop(i, code, directions[code]))
    stops.extend(SerpentineStop(i, None, None) for i in unknown)
    return stops
