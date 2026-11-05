"""Shared-memory protocol: round_stamp, write_leader_position, read_leader_position, current_leader."""

from __future__ import annotations

import pytest

import bot
import cambc
from cambc import Vec2, World


@pytest.mark.parametrize(("rnd", "stamp"), [(0, 1), (1, 2), (253, 254), (254, 255), (255, 1), (509, 0 + 1 + 254)])
def test_round_stamp_is_in_1_to_255_and_wraps(rnd: int, stamp: int) -> None:
    assert bot.round_stamp(rnd) == stamp
    assert 1 <= bot.round_stamp(rnd) <= 255  # 0 must stay reserved for "never written"


def test_protocol_offsets_fit_in_eight_bytes() -> None:
    offsets = [bot.SM_LEADER_X, bot.SM_LEADER_Y, bot.SM_STAMP]
    assert len(set(offsets)) == len(offsets)
    assert all(0 <= o < len(cambc.shared_memory) for o in offsets)


@pytest.fixture
def leader_world(world: World) -> World:
    world.act_as(world.add_ally((3, 4)))
    return world


def test_never_written_reads_as_none(leader_world: World) -> None:
    assert bot.read_leader_position() is None


@pytest.mark.parametrize("age", [0, 1, 2])
def test_recent_position_is_returned(leader_world: World, age: int) -> None:
    leader_world.round = 40
    bot.write_leader_position(Vec2(7, 9))
    leader_world.round = 40 + age
    assert bot.read_leader_position() == Vec2(7, 9)


@pytest.mark.parametrize("age", [3, 4, 100, 254])
def test_stale_position_is_ignored(leader_world: World, age: int) -> None:
    leader_world.round = 40
    bot.write_leader_position(Vec2(7, 9))
    leader_world.round = 40 + age
    assert bot.read_leader_position() is None


@pytest.mark.parametrize("written_at", [253, 254, 255])
def test_freshness_survives_the_stamp_wrapping_round(leader_world: World, written_at: int) -> None:
    leader_world.round = written_at
    bot.write_leader_position(Vec2(1, 2))
    for age in range(bot.STALE_ROUNDS + 1):
        leader_world.round = written_at + age
        assert bot.read_leader_position() == Vec2(1, 2)


@pytest.mark.xfail(strict=True, reason="Known limitation: the 1-byte stamp repeats every 255 rounds, "
                                       "so data exactly 255 rounds old looks fresh again.")
def test_data_255_rounds_old_is_stale(leader_world: World) -> None:
    leader_world.round = 10
    bot.write_leader_position(Vec2(1, 2))
    leader_world.round = 10 + 255
    assert bot.read_leader_position() is None


def test_write_only_touches_bytes_0_1_and_7(leader_world: World) -> None:
    leader_world.shared[:] = bytes([0xAA] * 8)
    bot.write_leader_position(Vec2(5, 6))
    assert list(leader_world.shared) == [5, 6, 0xAA, 0xAA, 0xAA, 0xAA, 0xAA, bot.round_stamp(leader_world.round)]


def test_coordinates_above_255_are_clamped_not_crashing(leader_world: World) -> None:
    bot.write_leader_position(Vec2(300, 999))
    assert bot.read_leader_position() == Vec2(255, 255)


# ----------------------------------------------------------------- current_leader


def test_leader_is_lowest_id_living_ally(world: World) -> None:
    a0 = world.add_ally((1, 1), alive=False)
    a1 = world.add_ally((2, 2))
    world.add_ally((3, 3))
    world.add_enemy((4, 4), cid=-5)  # enemies never lead, even with a smaller id
    world.act_as(a1)
    assert bot.current_leader() == a1
    assert a0 not in [bot.current_leader()]


def test_leader_is_found_without_vision(world: World) -> None:
    far_leader = world.add_ally((19, 19))
    me = world.add_ally((0, 0))
    world.act_as(me)
    assert not far_leader.is_visible()
    assert bot.current_leader() == far_leader


def test_no_leader_when_whole_team_is_dead(world: World) -> None:
    me = world.add_ally((0, 0), alive=False)
    world.add_ally((1, 0), alive=False)
    world.act_as(me)
    assert bot.current_leader() is None
