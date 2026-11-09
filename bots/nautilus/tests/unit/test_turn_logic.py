"""Bot.play_turn and Bot.take_turn: priority order (channels, retreat, enemies in range, deposit, farm)."""

from __future__ import annotations

from unittest import mock

import pytest

from bot import Bot
from cambc import Vec2, World


def open_world(width: int = 14, height: int = 12) -> World:
    return World(width=width, height=height)


# ======================================================================= play_turn


def test_dead_champion_does_nothing_but_drop_its_claim(world: World) -> None:
    world.add_ally((1, 1))
    me = world.act_as(world.add_ally((2, 2), alive=False))
    world.shared[1] = 5  # an old claim of ours (rank 1)
    world.add_enemy((3, 3))
    with mock.patch.object(Bot, "take_turn", autospec=True) as spy:
        Bot().play_turn()
    spy.assert_not_called()
    assert world.actions == []
    assert list(world.shared) == [0] * 8
    assert not me.is_alive()


def test_living_champion_takes_a_turn(world: World) -> None:
    world.act_as(world.add_ally((2, 2)))
    with mock.patch.object(Bot, "take_turn", autospec=True) as spy:
        Bot().play_turn()
    spy.assert_called_once()


# ======================================================================= take_turn


@pytest.fixture
def spies():
    """Patch deposit/farm_camps with spies that fall through to the real code."""
    with (
        mock.patch.object(Bot, "deposit", autospec=True, side_effect=Bot.deposit) as dep,
        mock.patch.object(Bot, "farm_camps", autospec=True, side_effect=Bot.farm_camps) as farm,
    ):
        yield dep, farm


def test_channeling_blocks_every_action(spies) -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5), submitting=True, gems=40))
    world.add_enemy((6, 5))
    world.add_camp_group([(4, 4)])
    Bot().take_turn()
    assert world.actions == []
    assert spies[0].call_count == spies[1].call_count == 0


def test_stunned_champion_does_nothing(spies) -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5), stunned=True, gems=40))
    world.add_enemy((6, 5))
    world.add_camp_group([(4, 4)])
    Bot().take_turn()
    assert world.actions == []
    assert spies[0].call_count == spies[1].call_count == 0


def lane(enemy_at: tuple[int, int], allies: list[tuple[int, int]] | None = None, **me: object) -> World:
    """14x12, vision 8, our spawn on the left column and theirs on the right; me at (5, 5)."""
    world = World(width=14, height=12, vision_radius=8)
    for y in range(12):
        world.spawns[0].set(Vec2(0, y))
        world.spawns[1].set(Vec2(13, y))
    world.act_as(world.add_ally((5, 5), hp=900, max_hp=900, strength=40, **me))
    for ally in allies or []:
        world.add_ally(ally)
    world.add_enemy(enemy_at, hp=500)
    return world


def test_outnumbered_and_close_backs_off_towards_spawn_hitting_on_the_way(spies) -> None:
    world = lane(enemy_at=(6, 5))
    enemy = world.champions[-1]
    Bot().take_turn()
    assert world.me_champion().pos.x == 4  # stepped home
    assert world.attacks() == [(0, int(enemy))] or world.attacks() == []
    assert spies[0].call_count == spies[1].call_count == 0


def test_outnumbered_but_far_keeps_farming(spies) -> None:
    world = lane(enemy_at=(11, 5))  # 6 tiles away: outside DANGER_RADIUS
    camp = world.add_camp_group([(4, 4)]).camps()[0]
    Bot().take_turn()
    assert world.attacks() == [(0, int(camp))]
    assert world.moves() == []


def test_with_an_ally_near_we_engage_and_chase(spies) -> None:
    world = lane(enemy_at=(8, 5), allies=[(4, 4)])
    enemy = world.champions[-1]
    Bot().take_turn()
    assert world.me_champion().pos.chebyshev_distance(enemy.pos) == 2
    assert spies[0].call_count == spies[1].call_count == 0


def test_low_enemy_is_attacked_even_alone(spies) -> None:
    world = lane(enemy_at=(6, 5))
    enemy = world.champions[-1]
    enemy.hp = 60  # two of our 40-strength hits
    Bot().take_turn()
    assert world.attacks() == [(0, int(enemy))]
    assert world.moves() == []


def test_never_chases_into_the_enemy_third(spies) -> None:
    world = lane(enemy_at=(12, 5), allies=[(4, 4)])
    world.me_champion().pos = Vec2(9, 5)
    Bot().take_turn()
    assert world.moves() == []  # the enemy stands deep on their side: we keep farming instead


def test_deposit_beats_farming(spies) -> None:
    world = World.from_ascii(
        """
        . . . . . . .
        . . A M . . .
        . . . . . . .
        """
    )
    world.me_champion().gems = 15
    world.add_camp_group([(4, 2)])
    Bot().take_turn()
    assert world.submits() == [(0, Vec2(2, 1))]
    assert world.attacks() == []
    spies[1].assert_not_called()


def test_idle_champion_does_nothing() -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5)))
    Bot().take_turn()
    assert world.actions == []


def test_nothing_to_farm_with_gold_recalls_to_shop() -> None:
    world = lane(enemy_at=(13, 11))
    world.champions[-1].alive = False  # no enemy around
    world.me_champion().gold = 150
    Bot().take_turn()
    assert world.recalls() == [0]


def test_nothing_to_farm_and_little_gold_stays() -> None:
    world = lane(enemy_at=(13, 11))
    world.champions[-1].alive = False
    world.me_champion().gold = 50
    Bot().take_turn()
    assert world.recalls() == []
