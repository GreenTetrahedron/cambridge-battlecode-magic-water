"""Focus fire through shared memory, and the recall started at the end of every safe turn (Mite's ``x ... r``)."""

from __future__ import annotations

import bot
from bot import Bot
from cambc import CampType, ItemType, Vec2, World, shared_memory


def field(**kw: object) -> World:
    """Me at (8, 5) on an empty field; our spawn is the left column."""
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
    world.act_as(world.add_ally((8, 5), hp=kw.pop("hp", 100), max_hp=100, **kw))
    return world


# ======================================================================= focus fire


def test_no_mark_means_no_focus() -> None:
    field()
    assert bot.focus_target() is None


def test_a_mark_lasts_this_round_and_the_next() -> None:
    world = field()
    world.round = 30
    bot.mark_focus(4)
    assert bot.focus_target() == 4
    world.round = 31
    assert bot.focus_target() == 4
    world.round = 32
    assert bot.focus_target() is None


def test_the_mark_survives_the_round_counter_wrapping() -> None:
    world = field()
    world.round = 15
    bot.mark_focus(2)
    world.round = 16
    assert bot.focus_target() == 2


def test_ids_too_big_for_four_bits_are_not_marked() -> None:
    field()
    bot.mark_focus(15)
    assert shared_memory[bot.FOCUS_BYTE] == 0


def test_hitting_an_enemy_marks_it() -> None:
    world = field()
    enemy = world.add_enemy((9, 5), cid=4, hp=500, max_hp=500)
    assert bot.attack_first_in_range([enemy])
    assert bot.focus_target() == int(enemy)


def test_we_hit_the_focus_target_rather_than_the_weakest() -> None:
    world = field()
    weak = world.add_enemy((9, 5), cid=5, hp=300, max_hp=500)
    marked = world.add_enemy((9, 4), cid=6, hp=450, max_hp=500)
    bot.mark_focus(int(marked))
    assert bot.attack_first_in_range([weak, marked])
    assert world.attacks() == [(0, int(marked))]


def test_a_kill_in_one_hit_beats_the_focus_target() -> None:
    world = field()
    dying = world.add_enemy((9, 5), cid=7, hp=10, max_hp=500)
    marked = world.add_enemy((9, 4), cid=8, hp=450, max_hp=500)
    bot.mark_focus(int(marked))
    assert bot.attack_first_in_range([marked, dying])
    assert world.attacks() == [(0, int(dying))]


def test_a_focus_target_out_of_range_falls_back_to_the_weakest_in_range() -> None:
    world = field()
    weak = world.add_enemy((9, 5), cid=9, hp=300, max_hp=500)
    marked = world.add_enemy((11, 1), cid=10, hp=450, max_hp=500)
    bot.mark_focus(int(marked))
    assert bot.attack_first_in_range([marked, weak])
    assert world.attacks() == [(0, int(weak))]
    assert bot.focus_target() == int(weak)


def test_camps_are_not_marked() -> None:
    world = field()
    [camp] = world.add_camp_group([(9, 5)], kind=CampType.WOLF)
    assert bot.attack_first_in_range([camp])
    assert shared_memory[bot.FOCUS_BYTE] == 0


# ======================================================================= pre-started recall


def test_a_safe_turn_ends_with_a_recall() -> None:
    world = field()
    b = Bot()
    b.play_turn()
    assert world.recalls() == [0]
    assert b.pre_recall


def test_no_pre_recall_with_an_enemy_near() -> None:
    world = field()
    world.add_enemy((11, 5))
    b = Bot()
    b.play_turn()
    assert world.recalls() == []
    assert not b.pre_recall


def test_no_pre_recall_on_our_spawn() -> None:
    world = field()
    world.me_champion().pos = Vec2(0, 3)
    b = Bot()
    b.play_turn()
    assert world.recalls() == []


def test_no_pre_recall_when_fuel_is_short() -> None:
    world = field()
    world.fuel = bot.PRE_RECALL_FUEL - 1
    Bot().play_turn()
    assert world.recalls() == []


def test_a_healthy_champion_cancels_the_pre_recall_and_plays() -> None:
    world = field()
    world.add_enemy((10, 5), cid=11, hp=60, max_hp=500)  # two of our hits
    world.me_champion().recalling = True
    b = Bot()
    b.pre_recall = True
    b.take_turn()
    assert ("cancel_recall", 0) in world.actions
    assert world.attacks() or world.moves()  # the turn was played


def test_a_hurt_champion_keeps_the_pre_recall() -> None:
    world = field(hp=20)
    world.me_champion().recalling = True
    b = Bot()
    b.pre_recall = True
    b.take_turn()
    assert world.actions == []
    assert b.retreating and not b.pre_recall


def test_a_recall_we_chose_is_never_cancelled() -> None:
    world = field()
    world.me_champion().recalling = True
    b = Bot()
    b.take_turn()
    assert world.actions == []


def test_four_steps_from_home_walks_rather_than_keep_the_pre_recall() -> None:
    """A pre-started recall lands in four turns: four steps on foot are as quick and can still hit."""
    world = field(hp=20)
    me = world.me_champion()
    me.pos = Vec2(4, 5)
    me.recalling = True
    b = Bot()
    b.pre_recall = True
    b.take_turn()
    assert ("cancel_recall", 0) in world.actions
    assert me.pos.x == 3


def test_five_steps_from_home_keeps_the_pre_recall() -> None:
    world = field(hp=20)
    me = world.me_champion()
    me.pos = Vec2(5, 5)
    me.recalling = True
    b = Bot()
    b.pre_recall = True
    b.take_turn()
    assert world.actions == []


def test_home_emblem_keeps_the_pre_recall_from_three_steps() -> None:
    world = field(hp=20)
    me = world.me_champion()
    me.pos = Vec2(3, 5)
    me.items[int(ItemType.HOME_EMBLEM_OF_HEALTH)] = 1
    me.recalling = True
    b = Bot()
    b.pre_recall = True
    b.take_turn()
    assert world.actions == []
