"""Bot.play_turn (leader / follower dispatch) and Bot.take_turn (priority order)."""

from __future__ import annotations

from unittest import mock

import pytest

import bot
from bot import Bot
from cambc import Vec2, World


def open_world(width: int = 14, height: int = 12) -> World:
    return World(width=width, height=height)


def anchor_passed(spy: mock.MagicMock) -> Vec2 | None:
    """The ``anchor`` argument of the single take_turn call (autospec passes ``self`` first)."""
    spy.assert_called_once()
    return spy.call_args.args[1]


# ======================================================================= play_turn


def test_dead_champion_does_nothing(world: World) -> None:
    world.add_ally((1, 1))
    me = world.act_as(world.add_ally((2, 2), alive=False))
    world.add_enemy((3, 3))
    with mock.patch.object(Bot, "take_turn", autospec=True) as spy:
        Bot().play_turn()
    spy.assert_not_called()
    assert world.actions == []
    assert list(world.shared) == [0] * 8
    assert not me.is_alive()


def test_leader_acts_alone_then_publishes_its_final_position() -> None:
    world = open_world()
    world.round = 17
    world.act_as(world.add_ally((2, 5)))
    world.add_camp_group([(9, 5)])  # something to walk towards, so the published tile is post-move
    Bot().play_turn()
    assert len(world.moves()) == 1
    end = world.me_champion().pos
    assert end != Vec2(2, 5)
    assert world.shared[bot.SM_LEADER_X] == end.x
    assert world.shared[bot.SM_LEADER_Y] == end.y
    assert world.shared[bot.SM_STAMP] == bot.round_stamp(17)


def test_leader_that_dies_during_its_turn_does_not_publish() -> None:
    """Found by the 00collision smoke run: 'bot error: bytes must be in range(0, 256)'.

    A leader can die mid-turn (e.g. Ren's retaliation). It must not publish a dead tile.
    """
    world = open_world()
    world.round = 12
    me = world.act_as(world.add_ally((5, 5)))
    world.shared[:] = bytes([9, 9, 0, 0, 0, 0, 0, bot.round_stamp(11)])

    def die(self, anchor):
        me.alive = False
        me.pos = Vec2(-1, -1)  # whatever the engine reports for a corpse, it is not a real tile

    with mock.patch.object(Bot, "take_turn", autospec=True, side_effect=die):
        Bot().play_turn()
    assert list(world.shared) == [9, 9, 0, 0, 0, 0, 0, bot.round_stamp(11)]


def test_leader_passes_no_anchor() -> None:
    world = open_world()
    world.act_as(world.add_ally((2, 5)))
    world.add_ally((3, 5))
    with mock.patch.object(Bot, "take_turn", autospec=True) as spy:
        Bot().play_turn()
    assert anchor_passed(spy) is None


def test_leader_publishes_even_when_idle() -> None:
    world = open_world()
    world.act_as(world.add_ally((4, 6)))
    Bot().play_turn()
    assert world.actions == []
    assert list(world.shared)[:2] == [4, 6] and world.shared[bot.SM_STAMP] != 0


def test_next_lowest_id_leads_when_the_leader_is_dead() -> None:
    world = open_world()
    world.add_ally((10, 10), alive=False)
    world.act_as(world.add_ally((3, 3)))
    with mock.patch.object(Bot, "take_turn", autospec=True) as spy:
        Bot().play_turn()
    assert anchor_passed(spy) is None
    assert list(world.shared)[:2] == [3, 3]


def test_follower_uses_the_leaders_live_position_when_visible() -> None:
    world = open_world()
    world.add_ally((7, 5))  # id 0, in vision
    world.act_as(world.add_ally((5, 5)))
    bot.write_leader_position(Vec2(1, 1))  # fresh but outdated: the live position must win
    with mock.patch.object(Bot, "take_turn", autospec=True) as spy:
        Bot().play_turn()
    assert anchor_passed(spy) == Vec2(7, 5)


def test_follower_falls_back_to_shared_memory_when_leader_is_out_of_vision() -> None:
    world = open_world(width=20, height=20)
    leader = world.add_ally((18, 18))
    world.act_as(world.add_ally((1, 1)))
    assert not leader.is_visible()
    bot.write_leader_position(Vec2(17, 16))
    with mock.patch.object(Bot, "take_turn", autospec=True) as spy:
        Bot().play_turn()
    assert anchor_passed(spy) == Vec2(17, 16)


@pytest.mark.parametrize("age", [None, 3, 50])
def test_follower_acts_solo_without_fresh_leader_data(age: int | None) -> None:
    world = open_world(width=20, height=20)
    world.add_ally((18, 18))
    world.act_as(world.add_ally((1, 1)))
    world.round = 100
    if age is not None:  # None = shared memory never written
        world.round = 100 - age
        bot.write_leader_position(Vec2(17, 16))
        world.round = 100
    with mock.patch.object(Bot, "take_turn", autospec=True) as spy:
        Bot().play_turn()
    assert anchor_passed(spy) is None


def test_follower_never_writes_shared_memory() -> None:
    world = open_world()
    world.add_ally((7, 5))
    world.act_as(world.add_ally((5, 5)))
    world.add_camp_group([(10, 5)])
    Bot().play_turn()
    assert list(world.shared) == [0] * 8


def test_leader_then_follower_in_one_round_shares_the_anchor() -> None:
    """Lower ids act first, so a far-away follower sees this round's leader tile."""
    world = open_world(width=20, height=20)
    world.round = 30
    leader = world.add_ally((16, 16))
    follower = world.add_ally((2, 2))
    leader_bot, follower_bot = Bot(), Bot()

    world.act_as(leader)
    leader_bot.play_turn()
    world.act_as(follower)
    with mock.patch.object(Bot, "take_turn", autospec=True) as spy:
        follower_bot.play_turn()
    assert anchor_passed(spy) == leader.pos


# ======================================================================= take_turn priorities


@pytest.fixture
def spies():
    """Patch deposit/farm_camps with spies that fall through to the real code."""
    with mock.patch.object(Bot, "deposit", autospec=True, side_effect=Bot.deposit) as dep, \
            mock.patch.object(Bot, "farm_camps", autospec=True, side_effect=Bot.farm_camps) as farm:
        yield dep, farm


def test_channeling_blocks_every_action(spies) -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5), submitting=True, gems=40))
    world.add_enemy((6, 5))
    world.add_camp_group([(4, 4)])
    Bot().take_turn(Vec2(12, 10))
    assert world.actions == []
    assert spies[0].call_count == spies[1].call_count == 0


def test_enemy_in_range_is_attacked_and_ends_the_turn(spies) -> None:
    world = World.from_ascii(
        """
        . . . . . . . .
        . . . . . . . .
        . . A M . . . .
        . . . . . . . .
        """
    )
    world.me_champion().gems = 40  # would otherwise tribute at the adjacent altar
    enemy = world.add_enemy((4, 3))
    world.add_camp_group([(3, 1)])
    Bot().take_turn(None)
    assert world.attacks() == [(0, int(enemy))]
    assert world.moves() == [] and world.submits() == []
    assert spies[0].call_count == spies[1].call_count == 0


def test_enemy_out_of_range_is_chased_instead_of_farming(spies) -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5)))
    enemy = world.add_enemy((8, 5))
    world.add_camp_group([(4, 4)])  # adjacent camp is ignored while an enemy is in vision
    Bot().take_turn(None)
    assert len(world.moves()) == 1
    assert world.me_champion().pos.chebyshev_distance(enemy.pos) == 2
    assert world.attacks() == []
    assert spies[0].call_count == spies[1].call_count == 0


def test_combat_beats_the_leash(spies) -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5)))
    enemy = world.add_enemy((3, 5))
    Bot().take_turn(Vec2(12, 5))  # leader far east, enemy west
    assert world.me_champion().pos.chebyshev_distance(enemy.pos) == 1
    assert world.attacks() == [(0, int(enemy))]


def test_follower_beyond_the_leash_regroups_first(spies) -> None:
    world = open_world()
    world.act_as(world.add_ally((2, 5), gems=40))
    world.altars.set(Vec2(1, 5))  # adjacent altar and camp are ignored while regrouping
    world.add_camp_group([(2, 7)])
    anchor = Vec2(2 + bot.LEASH_RADIUS + 2, 5)
    Bot().take_turn(anchor)
    assert len(world.moves()) == 1
    assert world.me_champion().pos.chebyshev_distance(anchor) == bot.LEASH_RADIUS + 1
    assert world.submits() == [] and world.attacks() == []
    assert spies[0].call_count == spies[1].call_count == 0


def test_regroup_step_attacks_a_camp_it_ends_up_next_to() -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5)))
    camp = world.add_camp_group([(7, 5)]).camps()[0]
    Bot().take_turn(Vec2(11, 5))
    assert world.me_champion().pos.x == 6
    assert world.attacks() == [(0, int(camp))]


def test_regroup_that_cannot_move_does_nothing_else(spies) -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5), stunned=True))
    Bot().take_turn(Vec2(12, 5))
    assert world.actions == []
    assert spies[0].call_count == spies[1].call_count == 0


@pytest.mark.parametrize("offset", [0, 1, bot.LEASH_RADIUS])
def test_inside_the_leash_deposit_is_tried_with_the_anchor(offset: int) -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5)))
    anchor = Vec2(5 + offset, 5)
    with mock.patch.object(Bot, "deposit", autospec=True, return_value=True) as dep, \
            mock.patch.object(Bot, "farm_camps", autospec=True) as farm:
        Bot().take_turn(anchor)
    assert dep.call_args.args[1] == anchor
    farm.assert_not_called()  # depositing ends the turn


def test_farming_follows_when_not_depositing() -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5)))
    anchor = Vec2(7, 5)
    with mock.patch.object(Bot, "deposit", autospec=True, return_value=False), \
            mock.patch.object(Bot, "farm_camps", autospec=True, return_value=True) as farm:
        Bot().take_turn(anchor)
    assert farm.call_args.args[1] == anchor
    assert world.actions == []  # farm reported success, so no close-ranks step afterwards


def test_deposit_beats_farming_for_real(spies) -> None:
    world = World.from_ascii(
        """
        . . . . . . .
        . . A M . . .
        . . . . . . .
        """
    )
    world.me_champion().gems = 10
    world.add_camp_group([(4, 2)])
    Bot().take_turn(None)
    assert world.submits() == [(0, Vec2(2, 1))]
    assert world.attacks() == []
    spies[1].assert_not_called()


def test_idle_follower_closes_ranks() -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5)))
    anchor = Vec2(5 + bot.FOLLOW_RADIUS + 1, 5)
    Bot().take_turn(anchor)
    assert len(world.moves()) == 1
    assert world.me_champion().pos.chebyshev_distance(anchor) == bot.FOLLOW_RADIUS


def test_idle_follower_already_close_stays_put() -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5)))
    Bot().take_turn(Vec2(5 + bot.FOLLOW_RADIUS, 5))
    assert world.actions == []


def test_idle_leader_does_nothing() -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5)))
    Bot().take_turn(None)
    assert world.actions == []


def test_follower_ignores_camps_far_from_the_leader() -> None:
    world = open_world(width=20)
    world.act_as(world.add_ally((5, 5)))
    world.add_camp_group([(1, 5)])  # 4 west of us, 7 from the leader: outside LEASH_RADIUS - 1
    anchor = Vec2(8, 5)
    Bot().take_turn(anchor)
    assert world.attacks() == []
    assert world.me_champion().pos.x == 6  # closed ranks towards the leader instead
