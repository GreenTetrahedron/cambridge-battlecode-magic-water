"""Bot.place_ward: on cooldown, next to the camp we farm, in a bush if there is one (mite-analysis.md section 8)."""

from __future__ import annotations

from bot import WARD_BUSH_WAIT, Bot
from cambc import Vec2, World


def ward_world(me_at=(5, 5), **kw: object) -> tuple[World, Bot]:
    world = World(width=14, height=12, vision_radius=6)
    world.act_as(world.add_ally(me_at, **kw))
    world.add_camp_group([(7, 5)])  # group 0, two tiles east of us
    b = Bot()
    b.farm_camps()  # builds the camp layout and picks group 0
    world.actions.clear()
    assert b.target == 0
    b.ward_ready_since = world.round - WARD_BUSH_WAIT  # waited long enough for a bush: open ground is fine
    return world, b


def test_places_a_ward_next_to_our_camp_when_ready() -> None:
    world, b = ward_world()
    b.place_ward()
    [(_, spot)] = world.ward_placements()
    assert spot.chebyshev_distance(Vec2(7, 5)) <= 2
    assert spot.chebyshev_distance(world.me_champion().pos) <= 2


def test_prefers_a_bush_next_to_the_camp() -> None:
    world, b = ward_world()
    world.bushes.set(Vec2(6, 6))  # within 2 of us (we stepped to (6, 4)) and of the camp
    b.place_ward()
    assert world.ward_placements() == [(0, Vec2(6, 6))]


def test_waits_for_the_cooldown() -> None:
    world, b = ward_world(ward_cooldown=3)
    b.place_ward()
    assert world.ward_placements() == []


def test_re_wards_on_cooldown_even_if_a_ward_already_watches_the_camp() -> None:
    """Mite re-wards every ~14 rounds, i.e. as soon as the charge is back."""
    world, b = ward_world()
    world.me_champion().wards = [Vec2(8, 6)]
    b.place_ward()
    assert len(world.ward_placements()) == 1


def test_any_bush_in_reach_beats_open_ground() -> None:
    world, b = ward_world(me_at=(1, 5))
    me = world.me_champion().pos
    bush = Vec2(me.x - 1, me.y + 2)  # in reach, but further from the camp than open ground
    world.bushes.set(bush)
    b.place_ward()
    assert world.ward_placements() == [(0, bush)]


def test_far_from_the_camp_wards_the_tile_closest_to_it() -> None:
    world, b = ward_world(me_at=(1, 5))
    me = world.me_champion().pos
    b.place_ward()
    [(_, spot)] = world.ward_placements()
    assert spot.chebyshev_distance(Vec2(7, 5)) == me.chebyshev_distance(Vec2(7, 5)) - 2


def test_no_target_wards_away_from_our_spawn() -> None:
    world, b = ward_world()
    for y in range(12):
        world.spawns[0].set(Vec2(0, y))
    b.target = None
    b.spawn_fields = None
    b.place_ward()
    [(_, spot)] = world.ward_placements()
    assert spot.x == world.me_champion().pos.x + 2


def test_not_while_recalling() -> None:
    world, b = ward_world()
    world.me_champion().recalling = True
    b.place_ward()
    assert world.ward_placements() == []


def test_without_a_bush_waits_a_little_before_warding_open_ground() -> None:
    world, b = ward_world()
    b.ward_ready_since = None  # charge just came back
    b.place_ward()
    assert world.ward_placements() == []
    world.round += WARD_BUSH_WAIT
    world.act_as(world.me_champion())
    b.place_ward()
    assert len(world.ward_placements()) == 1


def test_a_bush_in_reach_is_warded_at_once() -> None:
    world, b = ward_world()
    b.ward_ready_since = None
    world.bushes.set(Vec2(6, 6))
    b.place_ward()
    assert world.ward_placements() == [(0, Vec2(6, 6))]
