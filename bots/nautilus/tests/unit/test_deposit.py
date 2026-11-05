"""Bot.deposit: when to head for an altar, which one, and starting the tribute."""

from __future__ import annotations

import bot
from bot import DEPOSIT_THRESHOLD, VISIBLE_ALTAR_THRESHOLD, Bot
from cambc import Vec2, World, game_map

# 16 wide: altar at (14, 2) is 10 tiles from M at (4, 2) -> outside the 4-tile vision.
FAR_ALTAR = """
    . . . . . . . . . . . . . . . .
    . . . . . . . . . . . . . . . .
    . . . . M . . . . . . . . . A .
    . . . . . . . . . . . . . . . .
"""
NEAR_ALTAR = """
    . . . . . . . .
    . . . . . . . .
    . M . . . A . .
    . . . . . . . .
"""


def setup(art: str, gems: int) -> tuple[World, Bot]:
    world = World.from_ascii(art)
    world.me_champion().gems = gems
    return world, Bot()


def test_empty_bag_leaves_the_deposit_state() -> None:
    _, b = setup(NEAR_ALTAR, gems=0)
    b.focused_altar = Vec2(5, 2)
    assert b.deposit() is False
    assert b.focused_altar is None


def test_few_gems_and_visible_altar_does_not_deposit() -> None:
    world, b = setup(NEAR_ALTAR, gems=VISIBLE_ALTAR_THRESHOLD - 1)
    assert b.deposit() is False
    assert world.actions == []


def test_enough_gems_and_visible_altar_heads_there() -> None:
    world, b = setup(NEAR_ALTAR, gems=VISIBLE_ALTAR_THRESHOLD)
    assert b.deposit() is True
    assert b.focused_altar == Vec2(5, 2)
    assert world.me_champion().pos.chebyshev_distance(Vec2(5, 2)) == 3


def test_medium_bag_ignores_altars_out_of_sight() -> None:
    world, b = setup(FAR_ALTAR, gems=DEPOSIT_THRESHOLD - 1)
    assert b.deposit() is False
    assert world.actions == []


def test_full_bag_walks_to_an_altar_out_of_sight() -> None:
    world, b = setup(FAR_ALTAR, gems=DEPOSIT_THRESHOLD)
    assert b.deposit() is True
    assert b.focused_altar == Vec2(14, 2)
    assert world.me_champion().pos == Vec2(5, 2) or world.me_champion().pos.x == 5


def test_adjacent_to_altar_submits_without_moving() -> None:
    world, b = setup(". . M A .", gems=10)
    assert b.deposit() is True
    assert world.moves() == []
    assert world.submits() == [(0, Vec2(3, 0))]


def test_moves_next_to_altar_and_submits_in_the_same_turn() -> None:
    world, b = setup(". M . A .", gems=10)
    assert b.deposit() is True
    assert world.me_champion().pos == Vec2(2, 0)
    assert world.submits() == [(0, Vec2(3, 0))]


def test_keeps_its_chosen_altar_across_turns() -> None:
    world, b = setup(FAR_ALTAR, gems=DEPOSIT_THRESHOLD)
    b.deposit()
    chosen = b.focused_altar
    world.act_as(world.me_champion())
    world.altars.set(Vec2(0, 0))  # a new, closer altar appears; we stay committed
    b.deposit()
    assert b.focused_altar == chosen


def test_follower_only_uses_altars_near_the_leader() -> None:
    world, b = setup(FAR_ALTAR, gems=DEPOSIT_THRESHOLD)
    leader_far_from_altar = Vec2(2, 2)
    assert b.deposit(anchor=leader_far_from_altar) is False
    assert world.actions == []


def test_follower_drops_its_altar_when_the_leader_walks_away() -> None:
    _, b = setup(NEAR_ALTAR, gems=VISIBLE_ALTAR_THRESHOLD)
    b.focused_altar = Vec2(5, 2)
    anchor_far_away = Vec2(0, 0)  # altar is 5 > LEASH_RADIUS - 1 from here
    assert b.deposit(anchor=anchor_far_away) is False
    assert b.focused_altar is None


def test_follower_near_leader_uses_the_altar() -> None:
    _, b = setup(NEAR_ALTAR, gems=VISIBLE_ALTAR_THRESHOLD)
    assert b.deposit(anchor=Vec2(4, 2)) is True
    assert b.focused_altar == Vec2(5, 2)


def test_does_not_mutate_the_cached_altar_board() -> None:
    _, b = setup(NEAR_ALTAR, gems=DEPOSIT_THRESHOLD)
    before = game_map.altars().copy()
    b.deposit(anchor=Vec2(0, 0))
    b.deposit()
    assert game_map.altars() == before


def test_thresholds_are_ordered() -> None:
    assert 0 < bot.VISIBLE_ALTAR_THRESHOLD <= bot.DEPOSIT_THRESHOLD
