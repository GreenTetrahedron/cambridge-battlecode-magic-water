"""Low-health retreat: recall when safe, walk home when threatened, heal on spawn."""

from __future__ import annotations

from unittest import mock

import bot
from bot import Bot
from cambc import Vec2, World


def hurt_world(hp: float, **kw: object) -> World:
    """Me at (8, 5) with ``hp`` of 100 health; our spawn is the left column."""
    world = World.from_ascii(
        """
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        """
    )
    world.champions.clear()
    world.act_as(world.add_ally((8, 5), hp=hp, max_hp=100, **kw))
    return world


def test_healthy_champion_does_not_recall() -> None:
    world = hurt_world(80)
    assert not Bot().retreat()
    assert world.recalls() == []


def test_low_health_and_safe_starts_a_recall() -> None:
    world = hurt_world(20)
    world.add_camp_group([(10, 5)])  # asleep: not a threat
    b = Bot()
    b.take_turn(None)
    assert world.recalls() == [0]
    assert world.moves() == [] and world.attacks() == []
    assert b.retreating


def test_recalling_blocks_every_action() -> None:
    world = hurt_world(20, recalling=True)
    world.add_enemy((9, 5))
    world.add_camp_group([(7, 5)])
    b = Bot()
    b.take_turn(None)
    assert world.actions == []
    assert b.retreating


def test_visible_enemy_means_walk_home_instead_of_recall() -> None:
    world = hurt_world(20)
    world.add_enemy((11, 5))
    Bot().take_turn(None)
    assert world.recalls() == []
    [(_, start, end)] = world.moves()
    assert end.x < start.x  # towards the spawn column


def test_awake_camp_nearby_means_walk_home_instead_of_recall() -> None:
    world = hurt_world(20)
    group = world.add_camp_group([(10, 5)])
    for camp in group:
        camp.awake = True
    Bot().take_turn(None)
    assert world.recalls() == []
    assert world.attacks() == []  # never poke the camp while fleeing
    [(_, start, end)] = world.moves()
    assert end.x < start.x


def test_hurt_on_spawn_waits_to_heal() -> None:
    world = hurt_world(20)
    world.me_champion().pos = Vec2(0, 3)
    world.add_camp_group([(3, 3)])
    b = Bot()
    b.take_turn(None)
    assert world.actions == []
    assert b.retreating


def test_full_health_on_spawn_leaves() -> None:
    world = hurt_world(100)
    world.me_champion().pos = Vec2(0, 3)
    world.add_camp_group([(3, 3)])
    Bot().take_turn(None)
    assert len(world.moves()) == 1


def test_retreating_leader_tells_followers() -> None:
    world = hurt_world(20)
    world.round = 40
    Bot().play_turn()
    assert world.shared[bot.SM_LEADER_AWAY] == bot.round_stamp(40)

    me = world.me_champion()
    me.hp, me.recalling = 100, False  # recall finished and we are healed
    world.actions.clear()
    world.round = 41
    world.add_camp_group([(11, 5)])
    Bot().play_turn()
    assert world.shared[bot.SM_LEADER_AWAY] == 0


def test_follower_ignores_a_retreating_leader() -> None:
    world = World(width=14, height=12)
    world.add_ally((7, 5))  # leader, visible
    world.act_as(world.add_ally((5, 5)))
    bot.write_leader_position(Vec2(7, 5))
    bot.write_leader_away(True)
    seen: list[Vec2 | None] = []

    def record(self: Bot, anchor: Vec2 | None) -> None:
        seen.append(anchor)

    with mock.patch.object(Bot, "take_turn", autospec=True, side_effect=record):
        Bot().play_turn()
    assert seen == [None]
