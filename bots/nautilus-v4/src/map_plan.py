"""The map plan the draft writes to draft memory, and the reader champions use (mite-analysis.md section 11).

Layout (version 1). All values are single bytes; 255 means "none".

    0        format version
    1        team size (bits 0-2) | map type (bits 3-5)
    2-3      home altar x, y
    4-5      backup altar x, y
    6-10     opening camp group index per pick slot
    11-15    first emblem family per pick slot
    16-20    drafted ChampionDraft id per pick slot
    21       number of camp groups N
    22..     per group: zone (bits 0-1) | priority tier (bits 2-4) | late only (bit 5)

Group indices are positions in ``game_map.camp_groups()``, which lists groups in the same order for the
draft bot and every champion.
"""

from typing import Optional

import cambc

VERSION = 1
NONE = 255
SLOTS = 5
MAX_GROUPS = 255

OFF_VERSION = 0
OFF_SIZE_TYPE = 1
OFF_HOME = 2
OFF_BACKUP = 4
OFF_OPENING = 6
OFF_EMBLEM = OFF_OPENING + SLOTS
OFF_PICKS = OFF_EMBLEM + SLOTS
OFF_COUNT = OFF_PICKS + SLOTS
OFF_GROUPS = OFF_COUNT + 1

# Zones, by walking distance from the two spawns (section 3.2).
ZONE_OWN, ZONE_MIDDLE, ZONE_ENEMY, ZONE_UNREACHABLE = 0, 1, 2, 3

# Map types (sections 1 and 9).
MAP_NORMAL, MAP_CLUSTER_RICH, MAP_SMALL_ARENA, MAP_MONOLITH_ONLY, MAP_STARVED = 0, 1, 2, 3, 4

# Emblem families, in the order of the cambc.ItemType names (six items per family).
FAMILIES = (
    "MONSTER", "POWER", "DURABILITY", "TREASURE", "JUNGLE", "HOME", "BRUISER",
    "TRIBUTE", "CAPTURE", "PROSPECTOR", "HUNTER", "SKIRMISH", "GREED", "COLLECTORS",
)  # fmt: skip
MONSTER, POWER, DURABILITY, TREASURE, JUNGLE, HOME, BRUISER = 0, 1, 2, 3, 4, 5, 6
TRIBUTE, CAPTURE, PROSPECTOR, HUNTER, SKIRMISH, GREED, COLLECTORS = 7, 8, 9, 10, 11, 12, 13

# Main stat per ChampionDraft id (section 5). Anything not listed uses Strength.
_FOCUS_PICKS = (4, 5, 6, 11)  # Stellar, Prism, Marcella, Heart of Ruin
_HEALTH_PICKS = (3,)  # Cassi & Issac


def pack_group(zone: int, tier: int, late_only: bool) -> int:
    return (zone & 3) | (tier & 7) << 2 | int(late_only) << 5


def encode(
    team_size: int,
    map_type: int,
    home: Optional[tuple[int, int]],
    backup: Optional[tuple[int, int]],
    openings: list[int],
    emblems: list[int],
    picks: list[int],
    groups: list[int],
) -> bytes:
    """Pack a plan. ``groups`` holds packed group bytes (see ``pack_group``); lists shorter than 5 are padded."""

    def slots(values: list[int]) -> list[int]:
        return [int(v) for v in values[:SLOTS]] + [NONE] * (SLOTS - len(values[:SLOTS]))

    groups = groups[:MAX_GROUPS]
    data = [VERSION, (team_size & 7) | (map_type & 7) << 3]
    data += list(home) if home is not None else [NONE, NONE]
    data += list(backup) if backup is not None else [NONE, NONE]
    data += slots(openings) + slots(emblems) + slots(picks)
    data.append(len(groups))
    data += groups
    return bytes(data)


def draft_pick_for(champion_type: int) -> int:
    """The ChampionDraft id for a ChampionType: Cassi and Issac share one pick."""
    champion_type = int(champion_type)
    return champion_type - 1 if champion_type >= 4 else champion_type


def main_stat(draft_pick: int) -> str:
    if draft_pick in _FOCUS_PICKS:
        return "FOCUS"
    if draft_pick in _HEALTH_PICKS:
        return "HEALTH"
    return "STRENGTH"


class MapPlan:
    """A decoded plan. Construct with ``decode``."""

    def __init__(self, data: bytes) -> None:
        self.data = data
        packed = data[OFF_SIZE_TYPE]
        self.team_size: int = packed & 7
        self.map_type: int = packed >> 3 & 7
        self.home_altar: Optional[cambc.Vec2] = self._position(OFF_HOME)
        self.backup_altar: Optional[cambc.Vec2] = self._position(OFF_BACKUP)
        self.group_count: int = data[OFF_COUNT]
        self.picks: list[int] = [p for p in data[OFF_PICKS : OFF_PICKS + SLOTS] if p != NONE]

    def _position(self, offset: int) -> Optional[cambc.Vec2]:
        x, y = self.data[offset], self.data[offset + 1]
        return None if x == NONE else cambc.Vec2(x, y)

    def _group(self, index: int) -> int:
        if not 0 <= index < self.group_count:
            return ZONE_UNREACHABLE  # unknown group: unreachable, tier 0, not late only
        return self.data[OFF_GROUPS + index]

    def zone(self, index: int) -> int:
        return self._group(index) & 3

    def tier(self, index: int) -> int:
        return self._group(index) >> 2 & 7

    def late_only(self, index: int) -> bool:
        return bool(self._group(index) >> 5 & 1)

    def slot_for(self, champion_type: int) -> Optional[int]:
        """Our pick slot, from our ChampionType (Cassi and Issac share a slot)."""
        pick = draft_pick_for(champion_type)
        return self.picks.index(pick) if pick in self.picks else None

    def opening(self, slot: Optional[int]) -> Optional[int]:
        """Camp group index this slot should walk to first."""
        if slot is None or not 0 <= slot < SLOTS:
            return None
        value = self.data[OFF_OPENING + slot]
        return None if value == NONE else value

    def first_emblem(self, slot: Optional[int]) -> Optional[int]:
        """Emblem family (an index into FAMILIES) this slot completes first."""
        if slot is None or not 0 <= slot < SLOTS:
            return None
        value = self.data[OFF_EMBLEM + slot]
        return None if value == NONE or value >= len(FAMILIES) else value

    def first_shard_name(self, slot: Optional[int]) -> Optional[str]:
        """cambc.ItemType name of the shard to buy for the first emblem, on the slot's main stat."""
        family = self.first_emblem(slot)
        if family is None or slot is None or slot >= len(self.picks):
            return None
        return f"{FAMILIES[family]}_SHARD_OF_{main_stat(self.picks[slot])}"


def decode(data: bytes) -> Optional[MapPlan]:
    """The plan in ``data``, or None if it is empty, truncated or another version."""
    if len(data) < OFF_GROUPS or data[OFF_VERSION] != VERSION:
        return None
    if len(data) < OFF_GROUPS + data[OFF_COUNT]:
        return None
    return MapPlan(bytes(data))


_loaded: Optional[MapPlan] = None
_tried = False


def load() -> Optional[MapPlan]:
    """The plan from draft memory, read once per champion."""
    global _loaded, _tried
    if not _tried:
        _tried = True
        _loaded = decode(bytes(cambc.draft_memory))
    return _loaded
