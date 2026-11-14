"""Deaths to camps (v8): hits from camps we can't see (bushes) stop the recall loop, and escape routes go around
awake camps' reach."""

from __future__ import annotations

import bot
import cambc
from bot import Bot
from cambc import Bitboard, CampType, Vec2, World


def field(**kw: object) -> World:
    """Me (id 0) at (8, 5) on an empty field; our spawn is the left column. The fake sees 4 tiles."""
    world = World.from_ascii(
        """
        S . . . . . . . . . . . . . .
        S . . . . . . . . . . . . . .
        S . . . . . . . . . . . . . .
        S . . . . . . . . . . . . . .
        S . . . . . . . . . . . . . .
        S . . . . . . . . . . . . . .
        S . . . . . . . . . . . . . .
        S . . . . . . . . . . . . . .
        S . . . . . . . . . . . . . .
        S . . . . . . . . . . . . . .
        S . . . . . . . . . . . . . .
        """
    )
    world.champions.clear()
    world.act_as(world.add_ally((8, 5), cid=0, hp=kw.pop("hp", 100), max_hp=100, **kw))
    return world


def knows_camp(b: Bot, world: World, tiles: list[tuple[int, int]], kind: CampType) -> None:
    """Give the bot the static layout of one camp group (normally read by farm_camps)."""
    group = world.add_camp_group(tiles, hp=500, kind=kind)
    board = Bitboard.from_positions([Vec2(*t) for t in tiles])
    b.camp_layout = (board, [(group, board)])
    b.map_width = 15
    b.cell_group = {y * 15 + x: 0 for x, y in tiles}
    b.group_mix = [tuple(int(kind) for _ in tiles)]


# ======================================================================= hits we can't explain


def test_a_hit_nothing_in_sight_explains_blocks_the_recall() -> None:
    world = field(hp=40)
    world.round = 50
    b = Bot()
    knows_camp(b, world, [(13, 5)], CampType.ELK)  # 5 tiles away: out of the fake's sight
    b.end_health = 100.0
    b.note_hit(cambc.me())
    assert b.unseen_until == 50 + bot.UNSEEN_HIT_ROUNDS
    assert b.recall_safe() is False
    world.round = 51 + bot.UNSEEN_HIT_ROUNDS
    assert b.recall_safe() is True


def test_a_hit_from_an_enemy_we_see_is_no_hidden_camp() -> None:
    world = field(hp=40)
    world.add_enemy((10, 5), cid=5)
    b = Bot()
    b.end_health = 100.0
    b.note_hit(cambc.me())
    assert b.unseen_until == -1


def test_no_hit_no_mark() -> None:
    field(hp=100)
    b = Bot()
    b.end_health = 100.0
    b.note_hit(cambc.me())
    assert b.unseen_until == -1


def test_we_step_out_of_a_hidden_camps_reach() -> None:
    world = field(hp=40)
    world.round = 10
    world.vision_radius = 3  # the camp 4 tiles away is hidden (a bush, in the real game)
    b = Bot()
    knows_camp(b, world, [(12, 5)], CampType.ELK)  # elk reach 4: our tile (8, 5) is in it
    b.unseen_until = 12
    assert b.hidden_reach(Vec2(8, 5)).is_set(Vec2(8, 5))
    assert b.step_out_of_hidden_reach(cambc.me()) is True
    (_, _, to), *_ = world.moves()
    assert to.x == 7


def test_hidden_reach_skips_dead_groups_and_stale_hits() -> None:
    world = field()
    world.round = 10
    b = Bot()
    knows_camp(b, world, [(12, 5)], CampType.ELK)
    assert b.hidden_reach(Vec2(8, 5)).is_empty()  # no unexplained hit
    b.unseen_until = 12
    b.respawn_at = {0: 40}
    assert b.hidden_reach(Vec2(8, 5)).is_empty()  # the group is dead until round 40


def test_a_wolf_reaches_less_far_than_an_elk() -> None:
    world = field()
    world.round = 10
    world.vision_radius = 3
    b = Bot()
    knows_camp(b, world, [(12, 5)], CampType.WOLF)
    b.unseen_until = 12
    reach = b.hidden_reach(Vec2(8, 5))
    assert reach.is_set(Vec2(9, 5)) and not reach.is_set(Vec2(8, 5))


def test_a_champion_killed_earlier_this_turn_reads_no_reach() -> None:
    world = field()
    world.round = 10
    b = Bot()
    knows_camp(b, world, [(12, 5)], CampType.ELK)
    b.unseen_until = 12
    assert b.hidden_reach(Vec2(-1, -1)).is_empty()
    assert b.camp_reach(Vec2(-1, -1)).is_empty()


def test_stepping_out_of_reach_after_being_killed_this_turn_does_nothing() -> None:
    """[02the-pack] A champion killed earlier in its own turn reads position (-1, -1), and the engine raises on
    boards drawn around it: step_out_of_camp_reach and step_out_of_hidden_reach must not touch it."""
    world = field()
    world.round = 10
    b = Bot()
    knows_camp(b, world, [(12, 5)], CampType.ELK)
    b.unseen_until = 12
    me = cambc.me()
    world.me_champion().pos = Vec2(-1, -1)
    assert b.step_out_of_camp_reach(me) is False
    assert b.step_out_of_hidden_reach(me) is False
    assert world.moves() == []


# ======================================================================= the end of the turn


def test_play_turn_remembers_our_health_for_next_turn() -> None:
    field(hp=70)
    b = Bot()
    b.end_health = None
    b.play_turn()
    assert b.end_health == 70.0
