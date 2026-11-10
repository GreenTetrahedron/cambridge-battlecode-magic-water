"""nearest_altar: choose the altar with the shortest walk to a tile beside it."""

from __future__ import annotations

import bot
from cambc import Bitboard, Vec2, World, game_map


def test_no_altars_returns_none(world: World) -> None:
    world.act_as(world.add_ally((1, 1)))
    assert bot.nearest_altar(Bitboard()) is None


def test_single_altar_is_returned_even_if_unreachable() -> None:
    World.from_ascii(
        """
        M . # . .
        . . # A .
        . . # . .
        """
    )
    assert bot.nearest_altar(game_map.altars()) == Vec2(3, 1)


DETOUR_MAP = """
    A . # . M . . . . A
    . . # . . . . . . .
    . . # . . . . . . .
    . . # . . . . . . .
    . . . . . . . . . .
"""


def test_prefers_walking_distance_over_straight_line_distance() -> None:
    # Left altar: 4 tiles away in a straight line, but the wall forces a 7-step walk.
    # Right altar: 5 tiles away in a straight line, 4 steps to stand beside it.
    World.from_ascii(DETOUR_MAP)
    assert bot.nearest_altar(game_map.altars()) == Vec2(9, 0)


def test_falls_back_to_straight_line_nearest_when_nothing_is_reachable() -> None:
    # Both altars are sealed in by walls, so neither has a reachable tile beside it.
    World.from_ascii(
        """
        A # . M . . . . # A
        # # . . . . . . # #
        """
    )
    assert bot.nearest_altar(game_map.altars()) == Vec2(0, 0)


def test_does_not_mutate_the_cached_altar_board() -> None:
    World.from_ascii(DETOUR_MAP)
    before = game_map.altars().copy()
    bot.nearest_altar(game_map.altars())
    assert game_map.altars() == before


def test_ignores_units_when_choosing() -> None:
    """Units move, so only terrain counts: a champion in the way changes nothing."""
    world = World.from_ascii(DETOUR_MAP)
    world.add_enemy((8, 0))
    assert bot.nearest_altar(game_map.altars()) == Vec2(9, 0)
