"""What to buy on each spawn visit (mite-analysis.md section 5).

Mite shops on every visit and spends nearly everything, completing one emblem family at a time:
the first emblem on the main stat (Jungle, or Prospector on cluster-rich maps), then Bruiser of
Health, then Monster or Prospector, then Durability of Health, then late families. Never Greed.

Once the build order is done, leftover gold stacks one emblem family: Bruiser for champions whose abilities
scale with Focus (Health, Health, Strength, Focus), Power for the rest (Health, Health, Strength).
"""

from typing import Optional

import map_plan
from map_plan import (
    BRUISER,
    CAPTURE,
    COLLECTORS,
    DURABILITY,
    FAMILIES,
    HOME,
    JUNGLE,
    MONSTER,
    POWER,
    PROSPECTOR,
    TREASURE,
    TRIBUTE,
)

SHARDS_PER_EMBLEM = 5  # every family we buy combines at 5 (only Greed needs 25, and we never buy it)
LATE_FAMILIES = (CAPTURE, TREASURE, TRIBUTE, HOME, COLLECTORS)
# Once every emblem is done: stack one family, one full emblem at a time, cycling through these stats.
STACK_CYCLES: dict[int, tuple[str, ...]] = {
    BRUISER: ("HEALTH", "HEALTH", "STRENGTH", "FOCUS"),
    POWER: ("HEALTH", "HEALTH", "STRENGTH"),
}
_NO_FOCUS_TYPES = (1, 2, 4)  # ChampionType: Vesper Vale, Vendetta, Issac (only attack resets and dashes)


def build_order(first_family: Optional[int], main_stat: str) -> list[tuple[int, str]]:
    """(family, stat) emblems to complete, in order."""
    first = JUNGLE if first_family is None else first_family
    third = PROSPECTOR if first == MONSTER else MONSTER
    order = [(first, main_stat), (BRUISER, "HEALTH"), (third, main_stat), (DURABILITY, "HEALTH")]
    order += [(family, main_stat) for family in LATE_FAMILIES]
    unique: list[tuple[int, str]] = []
    for step in order:
        if step not in unique:
            unique.append(step)
    return unique


def shard_name(family: int, stat: str) -> str:
    return f"{FAMILIES[family]}_SHARD_OF_{stat}"


def emblem_name(family: int, stat: str) -> str:
    return f"{FAMILIES[family]}_EMBLEM_OF_{stat}"


def stack_family(champion_type: int) -> int:
    """Family stacked after the build order: Bruiser if our abilities scale with Focus, else Power."""
    return POWER if int(champion_type) in _NO_FOCUS_TYPES else BRUISER


def stack_steps(family: int) -> list[tuple[int, str]]:
    """(family, stat) items the stack cycle can buy, once each."""
    return [(family, stat) for stat in dict.fromkeys(STACK_CYCLES[family])]


def _shards(owned: dict[str, int], family: int, stat: str) -> int:
    return owned.get(shard_name(family, stat), 0) + SHARDS_PER_EMBLEM * owned.get(emblem_name(family, stat), 0)


def shopping_list(
    order: list[tuple[int, str]], owned: dict[str, int], gold: int, cost: int, stack: int
) -> list[tuple[str, int]]:
    """Shard purchases (item name, count) for this visit.

    ``owned`` maps item names to how many we carry (missing names count as 0). Finishes the first
    unfinished emblem in ``order`` before starting the next; spends everything it can. With the order
    done, stacks ``stack`` emblems, cycling through ``STACK_CYCLES[stack]`` one full emblem at a time.
    """
    purchases: list[tuple[str, int]] = []
    if cost <= 0:
        return purchases
    for family, stat in order:
        need = SHARDS_PER_EMBLEM - _shards(owned, family, stat)
        if need <= 0:
            continue
        count = min(need, gold // cost)
        if count <= 0:
            return purchases
        purchases.append((shard_name(family, stat), count))
        gold -= count * cost
        if count < need:
            return purchases  # out of gold mid-emblem: finish it next visit
    # Shards already stacked, not counting the emblems the build order itself needs (its Bruiser of Health).
    cycle = STACK_CYCLES[stack]
    stacked = 0
    for family, stat in stack_steps(stack):
        stacked += _shards(owned, family, stat) - SHARDS_PER_EMBLEM * order.count((family, stat))
    stacked = max(stacked, 0)
    while gold >= cost:
        stat = cycle[(stacked // SHARDS_PER_EMBLEM) % len(cycle)]
        count = min(SHARDS_PER_EMBLEM - stacked % SHARDS_PER_EMBLEM, gold // cost)
        purchases.append((shard_name(stack, stat), count))
        gold -= count * cost
        stacked += count
    return purchases


def main_stat_for(champion_type: int) -> str:
    return map_plan.main_stat(map_plan.draft_pick_for(champion_type))
