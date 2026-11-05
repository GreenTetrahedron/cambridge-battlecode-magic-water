"""Bot.buy_items: power shards of the chosen stat, as many as gold allows.

Shard cost (30 gold) is [measured] for strength; the fake assumes the same for the others.
The fake's ``can_buy`` needs us on an ally spawn tile, or dead.
"""

from __future__ import annotations

import pytest

from bot import Bot
from cambc import ItemType, World

SHARDS = (ItemType.POWER_SHARD_OF_STRENGTH, ItemType.POWER_SHARD_OF_FOCUS, ItemType.POWER_SHARD_OF_HEALTH)


def shop_world(gold: int, on_spawn: bool = True, alive: bool = True) -> World:
    world = World.from_ascii(
        """
        S S . .
        S S . .
        . . . .
        """
    )
    pos = (0, 0) if on_spawn else (3, 2)
    world.act_as(world.add_ally(pos, gold=gold, alive=alive))
    return world


def buys(world: World) -> list[tuple[int, int]]:
    return [(a[2], a[3]) for a in world.actions if a[0] == "buy"]


def make_bot(stat: int) -> Bot:
    b = Bot()
    b.chosen_stat = stat
    return b


def test_shard_cost_is_30() -> None:
    assert ItemType.POWER_SHARD_OF_STRENGTH.cost() == 30


@pytest.mark.parametrize("stat", [0, 1, 2])
def test_chosen_stat_selects_the_shard(stat: int) -> None:
    world = shop_world(gold=30)
    make_bot(stat).buy_items()
    assert buys(world) == [(int(SHARDS[stat]), 1)]


@pytest.mark.parametrize(("gold", "count", "left"), [(30, 1, 0), (59, 1, 29), (60, 2, 0), (95, 3, 5), (300, 10, 0)])
def test_spends_gold_on_as_many_shards_as_possible(gold: int, count: int, left: int) -> None:
    world = shop_world(gold=gold)
    make_bot(0).buy_items()
    assert buys(world) == [(int(ItemType.POWER_SHARD_OF_STRENGTH), count)]
    assert world.me_champion().gold == left
    assert world.me_champion().item_count()[0] == count


@pytest.mark.parametrize("gold", [0, 1, 29])
def test_no_purchase_below_one_shard(gold: int) -> None:
    world = shop_world(gold=gold)
    make_bot(2).buy_items()
    assert world.actions == []


def test_no_purchase_when_the_shop_is_unavailable() -> None:
    world = shop_world(gold=200, on_spawn=False)
    make_bot(0).buy_items()  # can_buy is False away from spawn, so buy() must not be called (it would raise)
    assert world.actions == []
    assert world.me_champion().gold == 200


def test_dead_champions_can_shop_anywhere() -> None:
    world = shop_world(gold=60, on_spawn=False, alive=False)
    make_bot(1).buy_items()
    assert buys(world) == [(int(ItemType.POWER_SHARD_OF_FOCUS), 2)]


def test_buying_twice_does_not_overspend() -> None:
    world = shop_world(gold=70)
    b = make_bot(0)
    b.buy_items()
    b.buy_items()
    assert buys(world) == [(int(ItemType.POWER_SHARD_OF_STRENGTH), 2)]
    assert world.me_champion().gold == 10


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason="NOT WIRED YET: chosen_stat starts as None and nothing assigns it, so "
                          "buy_items() would index the shard tuple with None. Pick a stat before "
                          "calling buy_items() from play_turn.")
def test_fresh_bot_can_buy_without_crashing() -> None:
    world = shop_world(gold=30)
    Bot().buy_items()
    assert buys(world)
