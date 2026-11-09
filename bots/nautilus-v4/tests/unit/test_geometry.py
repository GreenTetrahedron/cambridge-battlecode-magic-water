"""distance, tiles_around, static_blocked_tiles, blocked_tiles."""

from __future__ import annotations

import pytest

import bot
from cambc import Bitboard, Team, Vec2, World, game_map
from helpers import tiles


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [((0, 0), (0, 0), 0), ((0, 0), (3, -5), 5), ((2, 2), (3, 3), 1), ((7, 1), (1, 7), 6)],
)
def test_distance_is_chebyshev(world: World, a, b, expected: int) -> None:
    assert bot.distance(Vec2(*a), Vec2(*b)) == expected
    assert bot.distance(Vec2(*b), Vec2(*a)) == expected  # symmetric


@pytest.mark.parametrize(
    ("center", "radius", "count"),
    [
        ((5, 5), 0, 1),
        ((5, 5), 1, 9),
        ((5, 5), 2, 25),
        ((5, 5), 1.5, 9),  # fractional radius rounds down
        ((0, 0), 1, 4),  # clipped at the corner
        ((19, 10), 1, 6),  # clipped at an edge
    ],
)
def test_tiles_around_is_a_clipped_square(world: World, center, radius, count: int) -> None:
    board = bot.tiles_around(Vec2(*center), radius)
    assert board.count() == count
    assert all(max(abs(x - center[0]), abs(y - center[1])) <= radius for x, y in tiles(board))


def test_tiles_around_returns_a_new_board_each_time(world: World) -> None:
    a = bot.tiles_around(Vec2(5, 5), 1)
    b = bot.tiles_around(Vec2(5, 5), 1)
    assert a is not b
    a.clear()
    assert b.count() == 9


def test_static_blocked_tiles_is_walls_holes_altars_and_enemy_spawn() -> None:
    World.from_ascii("S . # o A E .")
    assert tiles(bot.static_blocked_tiles()) == {(2, 0), (3, 0), (4, 0), (5, 0)}


def test_static_blocked_tiles_leaves_cached_terrain_untouched() -> None:
    World.from_ascii("S . # o A E .")
    before = [b.copy() for b in (game_map.walls(), game_map.holes(), game_map.altars())]
    result = bot.static_blocked_tiles()
    result.fill()  # mutating the result must not leak into the engine's cached boards
    after = [game_map.walls(), game_map.holes(), game_map.altars()]
    assert before == after


def test_blocked_tiles_adds_visible_units_but_frees_own_tile() -> None:
    world = World.from_ascii(
        """
        . . . . . . . . . . . .
        . M . . . . . . . . . .
        . . . . . . . . . . . .
        """
    )
    world.vision_radius = 3
    ally = world.add_ally((2, 2))
    enemy = world.add_enemy((3, 0))
    far_enemy = world.add_enemy((11, 1))  # out of vision -> engine does not know it is there
    world.add_camp_group([(0, 0)])
    world.teleports.set(Vec2(4, 1))

    blocked = tiles(bot.blocked_tiles())

    assert {(ally.pos.x, ally.pos.y), (enemy.pos.x, enemy.pos.y), (0, 0), (4, 1)} <= blocked
    assert (1, 1) not in blocked  # our own tile
    assert (far_enemy.pos.x, far_enemy.pos.y) not in blocked


def test_blocked_tiles_does_not_mutate_cached_walls() -> None:
    World.from_ascii("# M . .")
    walls_before = game_map.walls().copy()
    bot.blocked_tiles().fill()
    assert game_map.walls() == walls_before


def test_enemy_spawn_blocks_but_ally_spawn_does_not() -> None:
    World.from_ascii("S S M E E")
    blocked = bot.blocked_tiles()
    assert not blocked.is_set(Vec2(0, 0))
    assert blocked.is_set(Vec2(3, 0))
    assert game_map.spawn_region(Team.ENEMY).count() == 2
    assert isinstance(blocked, Bitboard)
