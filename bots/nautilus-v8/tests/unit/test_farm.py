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


def test_does_not_mutate_cached_spawn_tiles() -> None:
    world = farm_world(me_at=(5, 1))
    a = world.add_camp_group([(3, 1)])
    world.add_camp_group([(12, 1)])
    a.set_respawning(timer=20)
    before = [g.spawn_tiles().copy() for g in game_map.camp_groups()]
    b = Bot()
    b.farm_camps()
    assert [g.spawn_tiles() for g in game_map.camp_groups()] == before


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


def test_does_not_wait_for_an_ally_blocking_a_respawn() -> None:
    world = farm_world(me_at=(1, 1))
    blocked = world.add_camp_group([(4, 1)])
    blocked.set_respawning(timer=0)
    world.add_ally((4, 1))  # teammate standing on the tile, blocking it
    world.add_camp_group([(1, 5)])
    assert Bot().farm_camps() is True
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


def walk(world: World, b: Bot, turns: int) -> list[Vec2]:
    """Run ``turns`` farm turns; return where we stood after each."""
    me = world.me_champion()
    trail = []
    for _ in range(turns):
        world.round += 1
        world.act_as(me)
        b.farm_camps()
        trail.append(me.pos)
    return trail


def test_paths_around_a_respawning_tile_on_the_way_to_the_next_camp() -> None:
    """00corners round 1309: the route to the next camp crossed the just-captured camp's tile,
    and the champion shuffled on/off it until it respawned."""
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


# ============================================== fuel shortcuts (same answers, fewer engine calls)


def test_camps_out_of_attack_range_are_not_read() -> None:
    """Reading every visible camp costs ~70k fuel plus ~40k per camp: skip it when none could be hit."""
    world = farm_world()
    world.add_camp_group([(6, 1)])
    b = Bot()
    with mock.patch("cambc.vision.camps", side_effect=AssertionError("read camps with nothing in range")):
        assert b.farm_camps() is True
    assert world.me_champion().pos.x == 2  # still walked towards it


def test_walk_to_a_group_is_to_its_nearest_tile() -> None:
    world = farm_world(me_at=(1, 1))
    world.add_camp_group([(6, 1), (7, 1), (8, 1), (9, 1)])  # a line of camps
    world.add_camp_group([(1, 6)])
    b = Bot()
    b.farm_camps()
    assert b.walks == [5, 5]


def test_ward_goes_on_the_tile_in_reach_closest_to_our_camp() -> None:
    world = farm_world(me_at=(1, 1))
    world.add_camp_group([(12, 6), (13, 6)])
    b = Bot()
    b.farm_camps()
    assert b.target == 0
    b.ward_ready_since = world.round - bot.WARD_BUSH_WAIT  # waited long enough for a bush
    b.place_ward()
    me = world.me_champion()
    placed = world.ward_placements()[-1][1]
    best = min(
        Vec2(x, y).chebyshev_distance(Vec2(12, 6))
        for x in range(me.pos.x - 2, me.pos.x + 3)
        for y in range(max(0, me.pos.y - 2), me.pos.y + 3)
    )
    assert placed.chebyshev_distance(Vec2(12, 6)) == best


# ======================================================================= stalls seen on the platform (v5)


def test_steps_out_of_the_middle_of_a_respawning_group() -> None:
    """04standing-stones: every tile around us belongs to the group we stand in, so stepping off it needs to cross
    its own tiles (a group can't respawn while we stand on it)."""
    world = farm_world(me_at=(3, 3))
    group = world.add_camp_group([(x, y) for x in (2, 3, 4) for y in (2, 3, 4)])
    group.set_respawning(timer=0)
    trail = walk(world, Bot(), 3)
    assert not group.spawn_tiles().is_set(trail[-1])


def test_leaves_a_capture_that_never_ends() -> None:
    """01yellow-brick-road: an enemy on the same group keeps the capture contested; don't wait all game."""
    world = farm_world(me_at=(3, 1))
    world.add_camp_group([(3, 1)]).set_reward_available()
    b = Bot()
    trail = walk(world, b, bot.CAPTURE_GIVE_UP + 3)
    assert b.avoid_until.get(0, 0) > world.round
    assert trail[-1] != Vec2(3, 1)


def test_clears_a_camp_that_walls_off_our_target() -> None:
    """03fan: holes cut the map, and a camp stands in the only gap."""
    world = World.from_ascii("""
        . . o . .
        . M . . .
        . . o . .
    """)
    world.vision_radius = 8
    wall = world.add_camp_group([(2, 1)], hp=1350, kind=bot.farming.C.WOLF)
    world.add_camp_group([(4, 1)])  # a gem cluster behind it
    b = Bot()
    assert b.farm_camps() is True
    assert b.target == 1  # the cluster scores best: its walk is measured over terrain only
    assert world.attacks() == [(0, int(wall.camps()[0]))]


# ---- prizes (draft.prize_groups): held like Mite holds 00anvil's gem groups


def test_waits_next_to_a_respawning_prize() -> None:
    """After taking a prize, stand next to it (not on it: that blocks the respawn) instead of walking off and
    leaving it to the enemy, when nothing quick enough fits in the wait."""
    world = farm_world(me_at=(4, 1), width=30)
    prize = world.add_camp_group([(3, 1)])
    world.add_camp_group([(20, 1)])
    prize.set_respawning(timer=20)
    b = Bot()
    b.prizes = {0}
    trail = walk(world, b, bot.STUCK_TURNS + 3)
    assert set(trail) == {Vec2(4, 1)}
    assert b.target == 0
    assert b.avoid_until.get(0, 0) <= world.round


def test_a_plain_group_is_not_waited_for() -> None:
    world = farm_world(me_at=(4, 1), width=30)
    world.add_camp_group([(3, 1)]).set_respawning(timer=20)
    world.add_camp_group([(20, 1)])
    trail = walk(world, Bot(), 3)
    assert trail[-1].x > 4


def test_takes_a_quick_side_trip_while_the_prize_respawns() -> None:
    """Mite on 00anvil: the gold clusters near the gem groups between their respawns."""
    world = farm_world(me_at=(4, 1), width=30)
    prize = world.add_camp_group([(3, 1)])
    world.add_camp_group([(7, 1)])  # a quick group three steps away
    prize.set_respawning(timer=40)
    b = Bot()
    b.prizes = {0}
    b.farm_camps()
    assert b.target == 1


# ---- groups no party can clear (the monoliths walling in our altar): go in together


def monolith_lane() -> tuple[World, Bot]:
    """Me at (0, 1), a teammate far off at (0, 2); a monolith (range 5) at (10, 1) that no party of ours could
    clear."""
    world = farm_world(me_at=(0, 1), width=20, height=3)
    world.vision_radius = 12
    world.add_ally((0, 2))
    world.add_camp_group([(10, 1)], hp=20000, kind=bot.farming.C.MONOLITH)
    b = Bot()
    b.farm_camps()  # builds the layout (nothing it may farm yet)
    b.parties, b.lone_risk, b.altar_gates = [None], [True], {0}
    return world, b


def test_alone_waits_out_of_reach_of_a_group_no_party_can_clear() -> None:
    world, b = monolith_lane()
    me = world.me_champion()
    for _ in range(4):
        world.round += 1
        world.act_as(me)
        assert b.wait_for_squad(me, 0, world.round) is True
    assert me.pos.x == 4  # just out of the monolith's reach (5), and no further
    assert world.attacks() == []


def test_gives_the_group_up_when_the_squad_never_comes() -> None:
    world, b = monolith_lane()
    me = world.me_champion()
    for _ in range(bot.RALLY_WAIT + 1):
        world.round += 1
        world.act_as(me)
        b.wait_for_squad(me, 0, world.round)
    assert b.avoid_until.get(0, 0) > world.round
    assert world.attacks() == []


def test_goes_in_once_the_whole_team_is_near() -> None:
    world, b = monolith_lane()
    me = world.me_champion()
    mate = next(c for c in world.champions if c is not me)
    mate.pos = Vec2(3, 1)
    bot.farming.write_claim(b.roster().index(mate), 0)  # the mate claims the monolith too
    assert b.party_for(0) == 2  # a gate no party can clear takes the whole team
    world.act_as(me)
    assert b.wait_for_squad(me, 0, world.round) is False


def test_an_awake_group_is_fought_without_waiting() -> None:
    world, b = monolith_lane()
    world.groups[0].camps()[0].awake = True
    me = world.me_champion()
    assert b.wait_for_squad(me, 0, world.round) is False


def herd_lane(mates_near: int, herd: bool = True) -> tuple[World, Bot]:
    """Me at (0, 1) and five teammates (six bodies, as with Cassi and Issac); an elk (reach 4) at (11, 1), in our
    sight, that no party of ours can clear: a herd, or (``herd`` False) an altar gate. ``mates_near`` teammates claim
    it and stand within RALLY_RANGE of it, in our sight; the others are 11 tiles off."""
    world = farm_world(me_at=(0, 1), width=20, height=3)
    world.vision_radius = 12
    near = [world.add_ally(spot) for spot in ((6, 0), (6, 1), (6, 2))]
    for spot in ((0, 0), (0, 2)):
        world.add_ally(spot)
    world.add_camp_group([(11, 1)], hp=2400, kind=bot.farming.C.ELK)
    b = Bot()
    b.farm_camps()  # builds the layout
    b.parties, b.lone_risk = [None], [True]
    b.altar_gates, b.herd_groups = (set(), {0}) if herd else ({0}, set())
    for mate in near[:mates_near]:
        bot.farming.write_claim(b.roster().index(mate), 0)
    return world, b


def test_a_herd_goes_in_with_four_bodies_of_six() -> None:
    """[00stampede, platform 01a1d718] Waiting for all six bodies never ended (994 turns by the herd, no hit); the
    opponent took the herd with 2-4 champions."""
    world, b = herd_lane(mates_near=3)
    assert b.party_for(0) == 6  # still the whole team's target: the others join as they come
    me = world.me_champion()
    assert b.wait_for_squad(me, 0, world.round) is False


def test_a_herd_waits_for_four_bodies() -> None:
    world, b = herd_lane(mates_near=2)
    me = world.me_champion()
    assert b.wait_for_squad(me, 0, world.round) is True
    assert world.attacks() == []


def test_an_altar_gate_still_waits_for_the_whole_team() -> None:
    world, b = herd_lane(mates_near=3, herd=False)
    me = world.me_champion()
    assert b.wait_for_squad(me, 0, world.round) is True


# ----------------------------------------------------------------- monsters before clusters (v7)


def mixed_group(world: World, wolf: tuple[int, int], cluster: tuple[int, int]):
    """One group: a wolf (hits back) and a gem cluster (never does). Returns (wolf camp, cluster camp)."""
    me = world.me_champion()
    me.hp = me.max_hp = 1000  # strong enough to take a wolf alone
    me.strength_value = 60.0
    group = world.add_camp_group([wolf, cluster], hp=1350, kind=bot.farming.C.WOLF)
    gem = group.camps()[1]
    gem.kind_value, gem.strength_value, gem.hp = bot.farming.C.GEM_CLUSTER, 0.0, 120
    return group.camps()[0], gem


def test_hits_the_monster_before_the_weaker_cluster() -> None:
    """Both in reach: the wolf first, though the cluster has far less health (it never hits back)."""
    world = farm_world(me_at=(2, 2))
    wolf, _ = mixed_group(world, wolf=(3, 2), cluster=(2, 3))
    assert Bot().farm_camps() is True
    assert world.attacks() == [(0, int(wolf))]


def test_walks_past_a_sleeping_cluster_to_the_monster() -> None:
    """Only the group's cluster is in reach: hitting it would wake the wolf, so walk on to the wolf first."""
    world = farm_world(me_at=(2, 2))
    mixed_group(world, wolf=(6, 2), cluster=(2, 3))
    b = Bot()
    b.farm_camps()  # first turn: the group mix is not known yet (no scoring in this bare world)
    b.group_mix = [(int(bot.farming.C.WOLF), int(bot.farming.C.GEM_CLUSTER))]
    world.actions.clear()
    world.act_as(world.me_champion())
    assert b.farm_camps() is True
    assert world.attacks() == []
    assert world.me_champion().pos.x > 2


def test_clusters_are_cleared_once_the_monsters_are_dead() -> None:
    world = farm_world(me_at=(2, 2))
    wolf, gem = mixed_group(world, wolf=(6, 2), cluster=(2, 3))
    wolf.alive = False
    b = Bot()
    b.group_mix = [(int(bot.farming.C.WOLF), int(bot.farming.C.GEM_CLUSTER))]
    assert b.farm_camps() is True
    assert world.attacks() == [(0, int(gem))]
