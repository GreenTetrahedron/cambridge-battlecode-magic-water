"""Bot.farm_camps: attack, walk to camps, respawn bookkeeping, capture holding."""

from __future__ import annotations

from unittest import mock

import bot
from bot import Bot
from cambc import Vec2, World, game_map


def farm_world(me_at=(1, 1), width=16, height=8) -> World:
    world = World(width=width, height=height)
    world.act_as(world.add_ally(me_at))
    return world


def test_attacks_a_camp_in_range_without_moving() -> None:
    world = farm_world()
    group = world.add_camp_group([(2, 2)])
    assert Bot().farm_camps() is True
    assert world.moves() == []
    assert world.attacks() == [(0, int(group.camps()[0]))]


def test_walks_towards_camps_out_of_range() -> None:
    world = farm_world()
    world.add_camp_group([(4, 1)])
    assert Bot().farm_camps() is True
    assert world.me_champion().pos == Vec2(2, 1) or world.me_champion().pos.x == 2


def test_walks_towards_camps_it_has_never_seen() -> None:
    world = farm_world()
    world.add_camp_group([(14, 1)])  # outside vision: still a goal to explore
    assert Bot().farm_camps() is True
    assert world.me_champion().pos.x == 2


def test_nothing_to_farm_returns_false() -> None:
    world = farm_world()
    assert Bot().farm_camps() is False
    assert world.actions == []


def test_camp_layout_is_scanned_only_once() -> None:
    world = farm_world()
    world.add_camp_group([(10, 1)])
    b = Bot()
    with mock.patch.object(game_map, "camp_groups", wraps=game_map.camp_groups) as spy:
        b.farm_camps()
        world.act_as(world.me_champion())
        b.farm_camps()
    assert spy.call_count == 1


def test_skips_a_respawning_group_and_remembers_it_out_of_sight() -> None:
    world = farm_world(me_at=(5, 1))
    respawning = world.add_camp_group([(3, 1)])
    world.add_camp_group([(12, 1)])
    respawning.set_respawning(timer=20)
    b = Bot()

    b.farm_camps()
    assert world.me_champion().pos.x == 6  # heads for the live group, away from the respawning one
    assert b.respawn_at == {0: world.round + 20}

    # Later the respawning group is out of sight but its timer has not run out: still skipped.
    world.vision_radius = 0
    world.round += 5
    world.act_as(world.me_champion())
    b.farm_camps()
    assert world.me_champion().pos.x == 7


def test_respawned_group_becomes_a_goal_again() -> None:
    world = farm_world(me_at=(5, 1))
    group = world.add_camp_group([(3, 1)])
    group.set_respawning(timer=2)
    b = Bot()
    b.farm_camps()
    world.vision_radius = 0
    world.round += 3  # timer expired
    world.act_as(world.me_champion())
    b.farm_camps()
    assert world.me_champion().pos.x == 4


def test_holds_position_while_standing_on_a_camp_spawn_tile() -> None:
    world = farm_world(me_at=(3, 1))
    group = world.add_camp_group([(3, 1), (8, 1)])
    for camp in group.camps():
        camp.alive = False  # cleared; standing on the spawn tile captures the reward
    assert Bot().farm_camps() is True
    assert world.moves() == []


def test_leader_waits_while_a_teammate_is_capturing() -> None:
    world = farm_world(me_at=(1, 1))
    group = world.add_camp_group([(4, 1)])
    group.camps()[0].alive = False
    world.add_ally((4, 1))  # teammate on the spawn tile
    assert Bot().farm_camps(anchor=None) is True
    assert world.moves() == []


def test_follower_only_farms_camps_near_the_leader() -> None:
    world = farm_world(me_at=(1, 1))
    world.add_camp_group([(12, 1)])
    leader_at = Vec2(2, 2)
    assert Bot().farm_camps(anchor=leader_at) is False
    assert world.actions == []


def test_follower_farms_camps_within_the_leash() -> None:
    world = farm_world(me_at=(1, 1))
    world.add_camp_group([(4, 1)])
    assert Bot().farm_camps(anchor=Vec2(2, 1)) is True
    assert len(world.moves()) == 1


def test_does_not_mutate_cached_spawn_tiles() -> None:
    world = farm_world(me_at=(5, 1))
    a = world.add_camp_group([(3, 1)])
    world.add_camp_group([(12, 1)])
    a.set_respawning(timer=20)
    before = [g.spawn_tiles().copy() for g in game_map.camp_groups()]
    b = Bot()
    b.farm_camps()
    b.farm_camps(anchor=Vec2(5, 1))
    assert [g.spawn_tiles() for g in game_map.camp_groups()] == before


def test_leash_constant_leaves_room_to_stand_next_to_a_camp() -> None:
    assert bot.LEASH_RADIUS - 1 >= 1
