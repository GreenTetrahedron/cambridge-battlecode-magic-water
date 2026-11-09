"""Low-health retreat: recall when safe, walk home when threatened, heal on spawn."""

from __future__ import annotations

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
    b.take_turn()
    assert world.recalls() == [0]
    assert world.moves() == [] and world.attacks() == []
    assert b.retreating


def test_recalling_blocks_every_action() -> None:
    world = hurt_world(20, recalling=True)
    world.add_enemy((9, 5))
    world.add_camp_group([(7, 5)])
    b = Bot()
    b.take_turn()
    assert world.actions == []
    assert b.retreating


def test_visible_enemy_means_walk_home_instead_of_recall() -> None:
    world = hurt_world(20)
    world.add_enemy((11, 5))
    Bot().take_turn()
    assert world.recalls() == []
    [(_, start, end)] = world.moves()
    assert end.x < start.x  # towards the spawn column


def test_awake_camp_nearby_means_walk_home_instead_of_recall() -> None:
    world = hurt_world(20)
    group = world.add_camp_group([(10, 5)])
    for camp in group:
        camp.awake = True
    Bot().take_turn()
    assert world.recalls() == []
    assert world.attacks() == []  # never poke the camp while fleeing
    [(_, start, end)] = world.moves()
    assert end.x < start.x


def test_hurt_on_spawn_waits_to_heal() -> None:
    world = hurt_world(20)
    world.me_champion().pos = Vec2(0, 3)
    world.add_camp_group([(3, 3)])
    b = Bot()
    b.take_turn()
    assert world.actions == []
    assert b.retreating


def test_full_health_on_spawn_leaves() -> None:
    world = hurt_world(100)
    world.me_champion().pos = Vec2(0, 3)
    world.add_camp_group([(3, 3)])
    Bot().take_turn()
    assert len(world.moves()) == 1


def test_retreating_releases_our_camp_claim() -> None:
    world = hurt_world(20)
    world.shared[0] = 3  # we (rank 0) had claimed group 2
    b = Bot()
    b.target = 2
    b.take_turn()
    assert world.me_champion().recalling
    assert b.target is None and world.shared[0] == 0


def test_recalls_below_45_percent_like_mite() -> None:
    world = hurt_world(44)
    assert Bot().retreat() is True
    assert world.recalls() == [0]


def test_stays_out_at_46_percent() -> None:
    hurt_world(46)
    assert Bot().retreat() is False
