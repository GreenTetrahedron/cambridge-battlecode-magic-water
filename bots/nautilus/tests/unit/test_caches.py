"""Boards cached for fuel: reused, never mutated by their readers, rebuilt for a new map."""

from __future__ import annotations

import bot
from bot import DEPOSIT_THRESHOLD, Bot
from cambc import Vec2, World

ART = """
    S . . . . . . .
    . . # . . . . .
    . M # . . . A .
    . . . . . . . .
"""


def test_static_blocked_tiles_is_built_once_and_survives_pathing() -> None:
    world = World.from_ascii(ART)
    first = bot.static_blocked_tiles()
    before = first.copy()
    bot.move_towards_closest(bot.tiles_around(Vec2(6, 2), 1))
    bot.nearest_altar(world.altars.copy())
    assert bot.static_blocked_tiles() is first
    assert first == before
    assert first.is_set(Vec2(2, 1)) and first.is_set(Vec2(6, 2))  # a wall and the altar


def test_static_blocked_tiles_follows_a_new_map() -> None:
    World.from_ascii(ART)
    old = bot.static_blocked_tiles()
    World.from_ascii(ART.replace("#", "."))
    new = bot.static_blocked_tiles()
    assert new is not old
    assert not new.is_set(Vec2(2, 1))


def test_home_altars_are_built_once_and_banking_leaves_them_alone() -> None:
    world = World.from_ascii(ART)
    world.me_champion().gems = DEPOSIT_THRESHOLD
    b = Bot()
    altars = b.home_altars()
    before = altars.copy()
    b.deposit()
    assert b.focused_altar == Vec2(6, 2)
    assert b.home_altars() is altars
    assert altars == before
