"""Shopping (mite-analysis.md section 5): one emblem family at a time, spend everything, never Greed or Power.

The fake's ``can_buy`` needs us on an ally spawn tile, or dead; five matching shards combine into the emblem.
"""

from __future__ import annotations

from unittest import mock

import map_plan
import shopping
from bot import Bot
from cambc import ChampionDraft, ChampionType, ItemType, World
from map_plan import BRUISER, DURABILITY, JUNGLE, MONSTER, PROSPECTOR


def shop_world(gold: int, on_spawn: bool = True, alive: bool = True, kind=ChampionType.VENDETTA) -> World:
    world = World.from_ascii(
        """
        S S . .
        S S . .
        . . . .
        """
    )
    pos = (0, 0) if on_spawn else (3, 2)
    world.act_as(world.add_ally(pos, gold=gold, alive=alive, kind=kind))
    return world


def buys(world: World) -> list[tuple[str, int]]:
    return [(ItemType(a[2]).name, a[3]) for a in world.actions if a[0] == "buy"]


# ======================================================================= build order (pure)


def test_build_order_follows_mite() -> None:
    order = shopping.build_order(JUNGLE, "STRENGTH")
    assert order[:4] == [(JUNGLE, "STRENGTH"), (BRUISER, "HEALTH"), (MONSTER, "STRENGTH"), (DURABILITY, "HEALTH")]
    families = {family for family, _ in order}
    assert map_plan.GREED not in families and map_plan.POWER not in families


def test_monster_first_takes_prospector_third() -> None:
    order = shopping.build_order(MONSTER, "FOCUS")
    assert order[2] == (PROSPECTOR, "FOCUS")


def test_build_order_has_no_duplicates() -> None:
    order = shopping.build_order(map_plan.TREASURE, "STRENGTH")
    assert len(order) == len(set(order))


def test_no_plan_opens_jungle() -> None:
    assert shopping.build_order(None, "HEALTH")[0] == (JUNGLE, "HEALTH")


def test_shopping_list_finishes_one_emblem_before_the_next() -> None:
    order = shopping.build_order(JUNGLE, "STRENGTH")
    owned = {"JUNGLE_SHARD_OF_STRENGTH": 3}
    assert shopping.shopping_list(order, owned, gold=150, cost=30) == [
        ("JUNGLE_SHARD_OF_STRENGTH", 2),
        ("BRUISER_SHARD_OF_HEALTH", 3),
    ]


def test_completed_emblem_is_skipped() -> None:
    order = shopping.build_order(JUNGLE, "STRENGTH")
    assert shopping.shopping_list(order, {"JUNGLE_EMBLEM_OF_STRENGTH": 1}, gold=60, cost=30) == [
        ("BRUISER_SHARD_OF_HEALTH", 2)
    ]


def test_everything_done_buys_more_health() -> None:
    order = shopping.build_order(JUNGLE, "STRENGTH")
    owned = {shopping.emblem_name(family, stat): 1 for family, stat in order}
    assert shopping.shopping_list(order, owned, gold=95, cost=30) == [("DURABILITY_SHARD_OF_HEALTH", 3)]


def test_not_enough_gold_buys_nothing() -> None:
    assert shopping.shopping_list(shopping.build_order(None, "FOCUS"), {}, gold=29, cost=30) == []


# ======================================================================= Bot.buy_items


def test_spends_everything_on_the_first_emblem_then_the_next() -> None:
    world = shop_world(gold=200)
    Bot().buy_items()
    assert buys(world) == [("JUNGLE_SHARD_OF_STRENGTH", 5), ("BRUISER_SHARD_OF_HEALTH", 1)]
    me = world.me_champion()
    assert me.gold == 20
    assert me.item_count()[int(ItemType.JUNGLE_EMBLEM_OF_STRENGTH)] == 1  # five shards combined


def test_main_stat_comes_from_the_champion() -> None:
    world = shop_world(gold=30, kind=ChampionType.HEART_OF_RUIN)
    Bot().buy_items()
    assert buys(world) == [("JUNGLE_SHARD_OF_FOCUS", 1)]


def test_first_emblem_comes_from_the_draft_plan() -> None:
    world = shop_world(gold=60, kind=ChampionType.ISSAC)
    world.draft_memory = map_plan.encode(
        5, map_plan.MAP_CLUSTER_RICH, None, None, [], [PROSPECTOR] * 5, [int(ChampionDraft.CASSI_AND_ISSAC)], []
    )
    Bot().buy_items()
    assert buys(world) == [("PROSPECTOR_SHARD_OF_HEALTH", 2)]


def test_off_spawn_buys_nothing() -> None:
    world = shop_world(gold=300, on_spawn=False)
    Bot().buy_items()
    assert buys(world) == []
    assert world.me_champion().gold == 300


def test_dead_champions_can_shop_anywhere() -> None:
    world = shop_world(gold=90, on_spawn=False, alive=False)
    Bot().play_turn()
    assert buys(world) == [("JUNGLE_SHARD_OF_STRENGTH", 3)]


def test_play_turn_shops_on_spawn() -> None:
    world = shop_world(gold=30)
    with mock.patch.object(Bot, "take_turn", autospec=True):
        Bot().play_turn()
    assert buys(world) == [("JUNGLE_SHARD_OF_STRENGTH", 1)]


def test_play_turn_does_not_shop_off_spawn() -> None:
    world = shop_world(gold=300, on_spawn=False)
    with mock.patch.object(Bot, "take_turn", autospec=True):
        Bot().play_turn()
    assert buys(world) == []


def test_buying_over_several_visits_never_overspends() -> None:
    world = shop_world(gold=100)
    b = Bot()
    b.buy_items()
    b.buy_items()
    assert world.me_champion().gold == 10
    assert buys(world) == [("JUNGLE_SHARD_OF_STRENGTH", 3)]
