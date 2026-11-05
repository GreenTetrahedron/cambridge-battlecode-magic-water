"""get_visible_enemies, attack_first_in_range, attack_enemies."""

from __future__ import annotations

import bot
import cambc
from cambc import World


def open_world(width: int = 12, height: int = 12, me_at: tuple[int, int] = (5, 5), **me_kw) -> World:
    world = World(width=width, height=height)
    world.act_as(world.add_ally(me_at, **me_kw))
    return world


# ----------------------------------------------------------------- get_visible_enemies


def test_visible_enemies_excludes_allies_and_hidden_enemies() -> None:
    world = open_world()
    world.add_ally((6, 5))
    near = world.add_enemy((7, 7))
    world.add_enemy((11, 11))  # 6 tiles away, outside the 4-tile vision
    world.add_enemy((6, 6), alive=False)
    assert bot.get_visible_enemies() == [near]


def test_no_enemies_gives_empty_list() -> None:
    open_world()
    assert bot.get_visible_enemies() == []


# ----------------------------------------------------------------- attack_first_in_range


def test_empty_target_list_does_nothing() -> None:
    world = open_world()
    assert bot.attack_first_in_range([]) is False
    assert world.attacks() == []


def test_does_not_attack_when_attack_is_on_cooldown() -> None:
    world = open_world()
    enemy = world.add_enemy((6, 5))
    world.me_champion().attacked = True
    assert bot.attack_first_in_range([enemy]) is False
    assert world.attacks() == []


def test_attacks_the_weakest_target_in_range() -> None:
    world = open_world()
    strong = world.add_enemy((6, 5), hp=80)
    weak = world.add_enemy((4, 4), hp=20)
    assert bot.attack_first_in_range([strong, weak]) is True
    assert world.attacks() == [(0, int(weak))]


def test_skips_a_weaker_target_that_is_out_of_range() -> None:
    world = open_world()
    in_range = world.add_enemy((6, 5), hp=80)
    weak_far = world.add_enemy((8, 5), hp=5)
    assert bot.attack_first_in_range([weak_far, in_range]) is True
    assert world.attacks() == [(0, int(in_range))]


def test_respects_longer_attack_range() -> None:
    world = open_world(attack_range=3)
    target = world.add_enemy((8, 8))
    assert bot.attack_first_in_range([target]) is True


def test_nothing_in_range_returns_false() -> None:
    world = open_world()
    far = world.add_enemy((8, 5))
    assert bot.attack_first_in_range([far]) is False
    assert world.attacks() == []


def test_can_attack_camps() -> None:
    world = open_world()
    group = world.add_camp_group([(6, 6)])
    assert bot.attack_first_in_range(cambc.vision.camps()) is True
    assert world.attacks() == [(0, int(group.camps()[0]))]


def test_target_that_left_vision_does_not_crash() -> None:
    world = open_world()
    gone = world.add_enemy((10, 5))
    visible = world.add_enemy((6, 5))
    world.vision_radius = 3  # `gone` is now outside vision
    assert bot.attack_first_in_range([gone, visible]) is True


def test_a_kill_is_recorded_and_the_target_dies() -> None:
    world = open_world(strength=50)
    enemy = world.add_enemy((6, 5), hp=30)
    bot.attack_first_in_range([enemy])
    assert not enemy.is_alive()


# ----------------------------------------------------------------- attack_enemies


def test_attacks_without_moving_when_already_in_range() -> None:
    world = open_world()
    enemy = world.add_enemy((6, 6))
    bot.attack_enemies([enemy])
    assert world.moves() == []
    assert world.attacks() == [(0, int(enemy))]


def test_chases_then_attacks_in_the_same_turn() -> None:
    world = open_world()
    enemy = world.add_enemy((7, 5))  # 2 tiles away, melee range 1
    bot.attack_enemies([enemy])
    assert len(world.moves()) == 1
    assert world.me_champion().pos.chebyshev_distance(enemy.pos) == 1
    assert world.attacks() == [(0, int(enemy))]


def test_chases_the_closest_enemy() -> None:
    world = open_world()
    close = world.add_enemy((5, 8))  # 3 away
    world.add_enemy((7, 9))  # 4 away, same side, so it stays in vision after our step
    bot.attack_enemies(bot.get_visible_enemies())
    assert world.me_champion().pos.chebyshev_distance(close.pos) == 2


def test_does_not_move_when_movement_is_used_up() -> None:
    world = open_world()
    enemy = world.add_enemy((8, 5))
    world.me_champion().moved = True
    bot.attack_enemies([enemy])
    assert world.moves() == [] and world.attacks() == []


def test_enemy_behind_a_wall_is_not_attacked() -> None:
    world = World.from_ascii(
        """
        . . # . .
        . M # E .
        . . # . .
        """
    )
    enemy = world.add_enemy((3, 1))
    bot.attack_enemies([enemy])
    assert world.attacks() == []


def test_chasing_one_enemy_while_another_leaves_vision_does_not_crash() -> None:
    world = open_world(width=14, me_at=(5, 5))
    chased = world.add_enemy((8, 5))  # 3 tiles east: closest, so we step east
    behind = world.add_enemy((1, 5))  # 4 tiles west: visible now, 5 tiles away after we step
    enemies = bot.get_visible_enemies()
    assert set(map(int, enemies)) == {int(chased), int(behind)}
    bot.attack_enemies(enemies)
