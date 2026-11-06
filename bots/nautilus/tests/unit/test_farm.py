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


# ======================================================================= blocked respawns (00corners freeze)


def test_steps_off_a_respawn_it_is_blocking() -> None:
    """Timer 0 = 'blocked by an occupied spawn tile'. We must move off, not hold forever."""
    world = farm_world(me_at=(3, 1))
    group = world.add_camp_group([(3, 1)])
    group.set_respawning(timer=0)
    b = Bot()
    assert b.farm_camps() is True
    [(_, start, end)] = world.moves()
    assert start == Vec2(3, 1) and end != Vec2(3, 1)
    assert not group.spawn_tiles().is_set(end)
    assert b.respawn_at[0] > world.round  # still counted as respawning


def test_does_not_walk_onto_a_respawning_tile() -> None:
    world = farm_world(me_at=(2, 1))
    group = world.add_camp_group([(3, 1)])
    group.set_respawning(timer=1)
    Bot().farm_camps()
    assert world.me_champion().pos != Vec2(3, 1)


def test_leader_does_not_wait_for_an_ally_blocking_a_respawn() -> None:
    world = farm_world(me_at=(1, 1))
    blocked = world.add_camp_group([(4, 1)])
    blocked.set_respawning(timer=0)
    world.add_ally((4, 1))  # teammate standing on the tile, blocking it
    world.add_camp_group([(1, 5)])
    assert Bot().farm_camps(anchor=None) is True
    assert len(world.moves()) == 1


def test_holds_on_a_reward_available_tile() -> None:
    world = farm_world(me_at=(3, 1))
    world.add_camp_group([(3, 1)]).set_reward_available()
    assert Bot().farm_camps() is True
    assert world.moves() == []


def test_approaches_a_live_camp_without_standing_on_empty_spawn_tiles() -> None:
    world = farm_world(me_at=(1, 1))
    group = world.add_camp_group([(3, 1), (4, 1)])
    group.camps()[0].alive = False  # (3, 1) empty, (4, 1) still has a camp
    Bot().farm_camps()
    assert world.me_champion().pos != Vec2(3, 1)


def test_follower_does_not_settle_on_a_blocked_respawn_tile() -> None:
    world = farm_world(me_at=(6, 1))
    world.add_camp_group([(4, 1)]).set_respawning(timer=0)
    b = Bot()
    b.take_turn(Vec2(3, 1))  # leader just past the camp; idle follower tightens up
    assert world.me_champion().pos != Vec2(4, 1)


def walk(world: World, b: Bot, turns: int) -> list[Vec2]:
    """Run ``turns`` leader farm turns; return where we stood after each."""
    me = world.me_champion()
    trail = []
    for _ in range(turns):
        world.round += 1
        world.act_as(me)
        b.farm_camps(anchor=None)
        trail.append(me.pos)
    return trail


def test_paths_around_a_respawning_tile_on_the_way_to_the_next_camp() -> None:
    """00corners round 1309: the route to the next camp crossed the just-captured camp's tile,
    and the leader shuffled on/off it until it respawned."""
    world = World(width=13, height=13)
    world.vision_radius = 8
    world.act_as(world.add_ally((3, 3)))
    world.add_camp_group([(6, 6)]).set_respawning(timer=50)
    world.add_camp_group([(9, 9)])
    trail = walk(world, Bot(), 12)
    assert Vec2(6, 6) not in trail
    assert max(trail[-1].x, trail[-1].y) >= 8  # reached the live camp


def test_steps_off_a_blocked_tile_towards_the_goal() -> None:
    world = World(width=13, height=13)
    world.vision_radius = 8
    world.act_as(world.add_ally((6, 6)))
    world.add_camp_group([(6, 6)]).set_respawning(timer=0)
    world.add_camp_group([(10, 6)])
    trail = walk(world, Bot(), 6)
    assert trail[0].x == 7  # off the tile and closer to the live camp
    assert Vec2(6, 6) not in trail
