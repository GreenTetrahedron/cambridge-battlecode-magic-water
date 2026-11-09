"""move_towards_closest: one step towards the nearest goal tile."""

from __future__ import annotations

import pytest

import bot
from cambc import Bitboard, Vec2, World
from helpers import bfs_distances, tiles


def goals_at(*points: tuple[int, int]) -> Bitboard:
    return Bitboard.from_positions(Vec2(*p) for p in points)


def test_does_nothing_when_unable_to_move() -> None:
    world = World.from_ascii("M . . .")
    world.me_champion().stunned = True
    assert bot.move_towards_closest(goals_at((3, 0))) is False
    assert world.moves() == []


def test_does_nothing_when_already_on_a_goal() -> None:
    world = World.from_ascii("M . . .")
    assert bot.move_towards_closest(goals_at((0, 0), (3, 0))) is False
    assert world.moves() == []


def test_does_nothing_when_every_goal_is_blocked() -> None:
    world = World.from_ascii("M . # #")
    assert bot.move_towards_closest(goals_at((2, 0), (3, 0))) is False
    assert world.moves() == []


def test_empty_goals_returns_false(world: World) -> None:
    world.act_as(world.add_ally((3, 3)))
    assert bot.move_towards_closest(Bitboard()) is False


@pytest.mark.parametrize("extra_goal", [None, (6, 6)], ids=["single-goal", "several-goals"])
def test_takes_one_step_closer_in_open_ground(extra_goal) -> None:
    world = World.from_ascii(
        """
        M . . . . . .
        . . . . . . .
        . . . . . . .
        . . . . . . .
        . . . . . . .
        . . . . . . .
        . . . . . . .
        """
    )
    goals = [(3, 0)] + ([extra_goal] if extra_goal else [])
    assert bot.move_towards_closest(goals_at(*goals)) is True
    assert world.me_champion().pos == Vec2(1, 0) or world.me_champion().pos == Vec2(1, 1)
    assert len(world.moves()) == 1


@pytest.mark.parametrize("goals", [[(2, 0)], [(1, 0), (3, 0)]], ids=["single-goal", "several-goals"])
def test_routes_around_a_wall(goals) -> None:
    # The goal is straight north of us but the wall forces a detour round either end.
    world = World.from_ascii(
        """
        . . . . .
        . # # # .
        . . M . .
        . . . . .
        . . . . .
        """
    )
    assert bot.move_towards_closest(goals_at(*goals)) is True
    assert world.me_champion().pos in {Vec2(1, 2), Vec2(3, 2)}


def test_heads_for_the_goal_that_is_nearest_on_foot_not_as_the_crow_flies() -> None:
    world = World.from_ascii(
        """
        . . . # . . . .
        . . . # . . . .
        . . . # M . . .
        . . . # . . . .
        """
    )
    # (2, 2) is 2 tiles away as the crow flies but walled off; (7, 2) is 3 tiles away on foot.
    assert bot.move_towards_closest(goals_at((2, 2), (7, 2))) is True
    assert world.me_champion().pos.x == 5


def test_unreachable_goals_return_false_without_moving() -> None:
    world = World.from_ascii(
        """
        M . . . .
        . . # # #
        . . # . #
        . . # # #
        """
    )
    assert bot.move_towards_closest(goals_at((3, 2))) is False
    assert world.moves() == []


def test_never_steps_onto_a_camp_goal_and_stops_next_to_it() -> None:
    world = World.from_ascii(". M . . .")
    world.add_camp_group([(4, 0)])
    camp_goal = goals_at((4, 0))

    assert bot.move_towards_closest(camp_goal.copy()) is True  # the fake raises if we step onto the camp
    assert world.me_champion().pos == Vec2(2, 0)
    world.act_as(world.me_champion())  # next turn
    assert bot.move_towards_closest(camp_goal.copy()) is True
    assert world.me_champion().pos == Vec2(3, 0)
    world.act_as(world.me_champion())
    assert bot.move_towards_closest(camp_goal.copy()) is False  # adjacent: nowhere better to go
    assert world.me_champion().pos == Vec2(3, 0)


def test_never_paths_onto_a_tile_held_by_another_champion() -> None:
    world = World.from_ascii("M . .")
    world.add_ally((2, 0))
    assert bot.move_towards_closest(goals_at((2, 0))) is False
    assert world.moves() == []


def test_goals_are_masked_in_place() -> None:
    """Documented contract: callers must pass a board they own (e.g. a .copy())."""
    World.from_ascii("M . # .")
    goals = goals_at((2, 0), (3, 0))
    bot.move_towards_closest(goals)
    assert tiles(goals) == {(3, 0)}


def test_step_matches_reference_bfs_distance() -> None:
    world = World.from_ascii(
        """
        . . . . . . . .
        . # # # # # # .
        . # . . . . # .
        . # . # # . # .
        . . . # M . . .
        """
    )
    goal = (2, 3)
    blocked = tiles(bot.blocked_tiles())
    free = {(x, y) for x in range(world.width) for y in range(world.height)} - blocked
    dist = bfs_distances(free, [goal])
    before = dist[(4, 4)]

    assert bot.move_towards_closest(goals_at(goal)) is True
    after = world.me_champion().pos
    assert dist[(after.x, after.y)] == before - 1
