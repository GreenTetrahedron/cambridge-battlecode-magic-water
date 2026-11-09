"""What to buy on each spawn visit (mite-analysis.md section 5).

Mite shops on every visit and spends nearly everything, completing one emblem family at a time:
the first emblem on the main stat (Jungle, or Prospector on cluster-rich maps), then Bruiser of
Health, then Monster or Prospector, then Durability of Health, then late families. Never Greed or Power.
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
    PROSPECTOR,
    TREASURE,
    TRIBUTE,
)

SHARDS_PER_EMBLEM = 5  # every family we buy combines at 5 (only Greed needs 25, and we never buy it)
LATE_FAMILIES = (CAPTURE, TREASURE, TRIBUTE, HOME, COLLECTORS)
FILLER = (DURABILITY, "HEALTH")  # once every emblem is done: more Health, which still stacks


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


def shopping_list(order: list[tuple[int, str]], owned: dict[str, int], gold: int, cost: int) -> list[tuple[str, int]]:
    """Shard purchases (item name, count) for this visit.

    ``owned`` maps item names to how many we carry (missing names count as 0). Finishes the first
    unfinished emblem in ``order`` before starting the next; spends everything it can.
    """
    purchases: list[tuple[str, int]] = []
    if cost <= 0:
        return purchases
    for family, stat in order:
        shard, emblem = shard_name(family, stat), emblem_name(family, stat)
        have = owned.get(shard, 0) + SHARDS_PER_EMBLEM * owned.get(emblem, 0)
        need = SHARDS_PER_EMBLEM - have
        if need <= 0:
            continue
        count = min(need, gold // cost)
        if count <= 0:
            return purchases
        purchases.append((shard, count))
        gold -= count * cost
        if count < need:
            return purchases  # out of gold mid-emblem: finish it next visit
    filler = gold // cost
    if filler > 0:
        purchases.append((shard_name(*FILLER), filler))
    return purchases


def main_stat_for(champion_type: int) -> str:
    return map_plan.main_stat(map_plan.draft_pick_for(champion_type))
