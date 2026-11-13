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
    22..     per group: zone (bits 0-1) | priority tier (bits 2-4) | late only (bit 5) | prize (bit 6)

Optional extras section, right after the groups (champions that don't find it, or find it damaged, read the
same facts from the engine instead; it only saves fuel on their first turn):

    +0       EXTRAS_TAG
    +1..2    length of what follows, big-endian (checked exactly)
    +3..     per group: walking distance from our spawn, 2 bytes little-endian (65535 = unreachable)
    then     per group: camp count c, then c camp types, sorted (CampType values; 255 = unreadable)

Decoding cost matters (it runs on the champions' first turn, which is short of fuel): plain Python loops cost
thousands of fuel per item in the sandbox, so the walks are read with one memoryview cast and each group's types
are one slice. The types come sorted, so a group's types double as its "camp mix" key (bot.group_mix).

Champions read the memory padded with zeros to DRAFT_MEMORY_SIZE [measured], so zeros after the extras are
expected; any other trailing byte makes the extras untrusted.

The extras are only written when the whole plan still fits in DRAFT_MEMORY_SIZE; otherwise they are dropped
and the core plan is written alone, so a big map can never push the plan over the limit.

Group indices are positions in ``game_map.camp_groups()``, which lists groups in the same order for the
draft bot and every champion.
"""

from typing import Optional

import cambc

VERSION = 1
NONE = 255
SLOTS = 5
MAX_GROUPS = 255
DRAFT_MEMORY_SIZE = 1024  # GameRules: the draft memory is 1,024 bytes
EXTRAS_TAG = 0xE7  # marks the optional extras section
UNREACHED = 65535  # walking distance for a group we can't reach
MAX_CAMP_TYPE = 5  # highest CampType value (Golem); anything else read back as unknown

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


def pack_group(zone: int, tier: int, late_only: bool, prize: bool = False) -> int:
    """One group's byte. ``prize``: a rich group both teams can reach (draft.prize_groups)."""
    return (zone & 3) | (tier & 7) << 2 | int(late_only) << 5 | int(prize) << 6


def encode(
    team_size: int,
    map_type: int,
    home: Optional[tuple[int, int]],
    backup: Optional[tuple[int, int]],
    openings: list[int],
    emblems: list[int],
    picks: list[int],
    groups: list[int],
    walks: Optional[list[int]] = None,
    kinds: Optional[list[list[Optional[int]]]] = None,
) -> bytes:
    """Pack a plan. ``groups`` holds packed group bytes (see ``pack_group``); lists shorter than 5 are padded.

    ``walks`` / ``kinds``: per group, the walking distance from our spawn and the camp types (None = unreadable).
    They go in the optional extras section, only when both are given for every group and everything fits in
    DRAFT_MEMORY_SIZE. The result is never longer than DRAFT_MEMORY_SIZE.
    """

    def slots(values: list[int]) -> list[int]:
        return [int(v) for v in values[:SLOTS]] + [NONE] * (SLOTS - len(values[:SLOTS]))

    groups = groups[:MAX_GROUPS]
    data = [VERSION, (team_size & 7) | (map_type & 7) << 3]
    data += list(home) if home is not None else [NONE, NONE]
    data += list(backup) if backup is not None else [NONE, NONE]
    data += slots(openings) + slots(emblems) + slots(picks)
    data.append(len(groups))
    data += groups
    core = bytes(data)
    extras = encode_extras(len(groups), walks, kinds)
    if extras is not None and len(core) + len(extras) <= DRAFT_MEMORY_SIZE:
        return core + extras
    return core


def encode_extras(
    count: int, walks: Optional[list[int]], kinds: Optional[list[list[Optional[int]]]]
) -> Optional[bytes]:
    """The extras section for ``count`` groups, or None if the data is missing or doesn't cover every group."""
    if walks is None or kinds is None or len(walks) < count or len(kinds) < count:
        return None
    body = bytearray()
    for walk in walks[:count]:
        walk = min(max(int(walk), 0), UNREACHED)
        body += bytes((walk & 0xFF, walk >> 8))
    for group in kinds[:count]:
        if len(group) > 255:
            return None
        body.append(len(group))
        body += bytes(
            sorted(NONE if kind is None or not 0 <= int(kind) <= MAX_CAMP_TYPE else int(kind) for kind in group)
        )
    if len(body) > 0xFFFF:
        return None
    return bytes((EXTRAS_TAG, len(body) >> 8, len(body) & 0xFF)) + bytes(body)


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
        # Optional extras (see the module docstring): None when absent or damaged. Camp types are sorted tuples
        # of CampType values, with NONE (255) for a camp the draft couldn't read.
        self.spawn_walks: Optional[list[int]] = None
        self.group_kinds: Optional[list[tuple[int, ...]]] = None
        self._read_extras()

    def _read_extras(self) -> None:
        """Fill spawn_walks / group_kinds from the extras section; leave them None unless it checks out exactly."""
        data, count = self.data, self.group_count
        start: int = OFF_GROUPS + count
        if len(data) < start + 3 or data[start] != EXTRAS_TAG:
            return
        end: int = start + 3 + (data[start + 1] << 8 | data[start + 2])
        # The engine pads draft memory with zeros to DRAFT_MEMORY_SIZE [measured]: allow that, nothing else.
        if end > len(data) or data.count(0, end) != len(data) - end:
            return  # truncated, or trailing bytes we don't understand: don't trust any of it
        at: int = start + 3
        if at + 2 * count > end:
            return
        walks: list[int] = memoryview(data[at : at + 2 * count]).cast("H").tolist()  # little-endian, one call
        at += 2 * count
        kinds: list[tuple[int, ...]] = []
        for _ in range(count):
            nxt: int = at + 1 + data[at] if at < end else end + 1
            if nxt > end:
                return
            kinds.append(tuple(data[at + 1 : nxt]))
            at = nxt
        if at != end:
            return
        self.spawn_walks, self.group_kinds = walks, kinds

    def _position(self, offset: int) -> Optional[cambc.Vec2]:
        x, y = self.data[offset], self.data[offset + 1]
        return None if x == NONE else cambc.Vec2(x, y)

    def _group(self, index: int) -> int:
        if not 0 <= index < self.group_count:
            return ZONE_UNREACHABLE  # unknown group: unreachable, tier 0, not late only
        return self.data[OFF_GROUPS + index]

    def zones_and_late(self, count: int) -> tuple[list[int], list[bool]]:
        """zone() and late_only() for groups 0..count-1 in one pass (cheaper than a method call per group)."""
        packed: bytes = self.data[OFF_GROUPS : OFF_GROUPS + min(count, self.group_count)]
        missing: int = count - len(packed)
        zones: list[int] = [value & 3 for value in packed] + [ZONE_UNREACHABLE] * missing
        late: list[bool] = [value & 32 != 0 for value in packed] + [False] * missing
        return zones, late

    def prizes(self, count: int) -> set[int]:
        """Groups among 0..count-1 the draft marked as prizes (see draft.prize_groups)."""
        packed: bytes = self.data[OFF_GROUPS : OFF_GROUPS + min(count, self.group_count)]
        return {i for i, value in enumerate(packed) if value & 64}

    def zone(self, index: int) -> int:
        return self._group(index) & 3

    def prize(self, index: int) -> bool:
        return bool(self._group(index) >> 6 & 1)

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
