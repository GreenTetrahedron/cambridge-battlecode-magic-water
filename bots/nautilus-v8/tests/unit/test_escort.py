"""The escort on monolith-only maps (v8, "protect the president"): the champion carrying a monolith's bag marks
itself in shared memory and the others guard it."""

from __future__ import annotations

import bot
import cambc
import consumables
from bot import Bot
from cambc import Vec2, World, shared_memory


def field(**kw: object) -> World:
    """Me (id 0, claim rank 0) at (8, 5) on an empty field; our spawn is the left column."""
    world = World.from_ascii(
        """
        S . . . . . . . . . . . . .
        S . . . . . . . . . . . . .
        S . . . . . . . . . . . . .
        S . . . . . . . . . . . . .
        S . . . . . . . . . . . . .
        S . . . . . . . . . . . . .
        S . . . . . . . . . . . . .
        """
    )
    world.champions.clear()
    world.act_as(world.add_ally((8, 5), cid=0, hp=kw.pop("hp", 100), max_hp=100, **kw))
    return world


# ======================================================================= the mark


def test_no_mark_means_no_escort() -> None:
    field()
    assert bot.escorted_rank() is None


def test_a_mark_lasts_a_few_rounds() -> None:
    world = field()
    world.round = 40
    bot.mark_escort(3)
    assert bot.escorted_rank() == 3
    world.round = 40 + bot.ESCORT_FRESH
    assert bot.escorted_rank() == 3
    world.round = 41 + bot.ESCORT_FRESH
    assert bot.escorted_rank() is None


def test_the_mark_leaves_the_hop_bit_alone_and_clears_only_our_own() -> None:
    world = field()
    world.round = 7
    consumables.note_hop()
    bot.mark_escort(2)
    assert consumables.hops_pay() is True and bot.escorted_rank() == 2
    bot.clear_escort(4)  # someone else's: no change
    assert bot.escorted_rank() == 2
    bot.clear_escort(2)
    assert bot.escorted_rank() is None and consumables.hops_pay() is True
    assert shared_memory[bot.ESCORT_BYTE] == 1


def test_a_carrier_marks_itself_and_clears_the_mark_once_banked() -> None:
    field(gems=200)
    me = cambc.me()
    b = Bot()
    b.mark_carrier(me)
    assert bot.escorted_rank() == 0
    me.gems = 0
    b.mark_carrier(me)
    assert bot.escorted_rank() is None


# ======================================================================= escorts


def test_an_escort_walks_to_the_carrier() -> None:
    world = field()
    world.add_ally((4, 5), cid=1, gems=200)  # in sight (the fake sees 4 tiles)
    bot.mark_escort(1)
    me = cambc.me()
    assert Bot().escort(me, []) is True
    (_, _, to), *_ = world.moves()
    assert to.x == 7


def test_an_escort_heads_for_the_altar_when_the_carrier_is_out_of_sight() -> None:
    world = field()
    world.add_ally((1, 0), cid=1, gems=200)
    bot.mark_escort(1)
    b = Bot()
    b.home_altar_board = cambc.Bitboard.from_positions([Vec2(13, 5)])
    assert b.escort(cambc.me(), []) is True
    (_, _, to), *_ = world.moves()
    assert to.x == 9


def test_an_escort_hits_the_enemy_nearest_the_carrier_first() -> None:
    world = field()
    world.add_ally((10, 3), cid=1, gems=200)
    near_carrier = world.add_enemy((9, 4), cid=5, hp=500, max_hp=500)
    weaker = world.add_enemy((7, 6), cid=6, hp=50, max_hp=500)
    bot.mark_escort(1)
    me = cambc.me()
    assert Bot().escort(me, [weaker, near_carrier]) is True
    assert world.attacks()[0] == (0, int(near_carrier))


def test_no_escort_for_ourselves_when_hurt_or_without_a_mark() -> None:
    world = field(gems=200)
    me = cambc.me()
    world.add_ally((3, 5), cid=1)
    assert Bot().escort(me, []) is False  # no mark
    bot.mark_escort(0)
    assert Bot().escort(me, []) is False  # we are the carrier
    shared_memory[bot.ESCORT_BYTE] = 0
    hurt = field(hp=30)
    hurt.add_ally((3, 5), cid=1, gems=200)
    bot.mark_escort(1)
    assert Bot().escort(cambc.me(), []) is False


# ======================================================================= the carrier waits


def test_the_carrier_waits_for_its_escort_but_not_for_ever() -> None:
    world = field(gems=200)
    me = cambc.me()
    world.vision_radius = 12  # the enemy stays in sight while we back off
    world.add_ally((13, 0), cid=1)  # alive, far away (we back off the other way)
    world.add_enemy((12, 5), cid=5)  # by the altar and close to us
    altar = Vec2(12, 3)
    b = Bot()
    for _ in range(bot.ESCORT_WAIT):
        assert b.await_escort(me, altar) is True
    assert b.await_escort(me, altar) is False


def test_the_carrier_goes_once_escorted_or_with_no_enemy_near() -> None:
    world = field(gems=200)
    me = cambc.me()
    altar = Vec2(12, 3)
    assert Bot().await_escort(me, altar) is False  # nobody there
    world.add_enemy((12, 5), cid=5)
    world.add_ally((8, 4), cid=1)
    world.add_ally((7, 5), cid=2)
    assert Bot().await_escort(me, altar) is False  # two escorts by us
