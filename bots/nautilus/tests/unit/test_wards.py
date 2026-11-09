"""Bot.place_ward: on cooldown, next to the camp we farm, in a bush if there is one (mite-analysis.md section 8)."""

from __future__ import annotations

from bot import Bot
from cambc import Vec2, World


def ward_world(me_at=(5, 5), **kw: object) -> tuple[World, Bot]:
    world = World(width=14, height=12, vision_radius=6)
    world.act_as(world.add_ally(me_at, **kw))
    world.add_camp_group([(7, 5)])  # group 0, two tiles east of us
    b = Bot()
    b.farm_camps()  # builds the camp layout and picks group 0
    world.actions.clear()
    assert b.target == 0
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


def test_does_not_replace_a_ward_already_watching_the_camp() -> None:
    world, b = ward_world()
    world.me_champion().wards = [Vec2(8, 6)]
    b.place_ward()
    assert world.ward_placements() == []


def test_no_target_no_ward() -> None:
    world, b = ward_world()
    b.target = None
    b.place_ward()
    assert world.ward_placements() == []


def test_too_far_from_the_camp_no_ward() -> None:
    world, b = ward_world(me_at=(1, 5))
    b.place_ward()
    assert world.ward_placements() == []


def test_not_while_recalling() -> None:
    world, b = ward_world()
    world.me_champion().recalling = True
    b.place_ward()
    assert world.ward_placements() == []
