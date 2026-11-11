"""Bot.deposit: when to head for an altar, which one, and starting the tribute."""

from __future__ import annotations

from unittest import mock

import bot
import cambc
import map_plan
from bot import DEPOSIT_THRESHOLD, MID_BAG_RANGE, MID_BAG_THRESHOLD, NEAR_ALTAR_RANGE, NEAR_ALTAR_THRESHOLD, Bot
from cambc import CampType, ChampionDraft, Vec2, World, game_map

# 16 wide: altar at (14, 2) is 10 tiles from M at (4, 2) -> further than NEAR_ALTAR_RANGE.
FAR_ALTAR = """
    . . . . . . . . . . . . . . . .
    . . . . . . . . . . . . . . . .
    . . . . M . . . . . . . . . A .
    . . . . . . . . . . . . . . . .
"""
NEAR_ALTAR = """
    . . . . . . . .
    . . . . . . . .
    . M . . . A . .
    . . . . . . . .
"""


def setup(art: str, gems: int) -> tuple[World, Bot]:
    world = World.from_ascii(art)
    world.me_champion().gems = gems
    return world, Bot()


def test_empty_bag_leaves_the_deposit_state() -> None:
    _, b = setup(NEAR_ALTAR, gems=0)
    b.focused_altar = Vec2(5, 2)
    assert b.deposit() is False
    assert b.focused_altar is None


def test_few_gems_and_near_altar_does_not_deposit() -> None:
    world, b = setup(NEAR_ALTAR, gems=NEAR_ALTAR_THRESHOLD - 1)
    assert b.deposit() is False
    assert world.actions == []


def test_enough_gems_and_near_altar_heads_there() -> None:
    world, b = setup(NEAR_ALTAR, gems=NEAR_ALTAR_THRESHOLD)
    assert b.deposit() is True
    assert b.focused_altar == Vec2(5, 2)
    assert world.me_champion().pos.chebyshev_distance(Vec2(5, 2)) == 3


def test_medium_bag_ignores_far_altars() -> None:
    world, b = setup(FAR_ALTAR, gems=MID_BAG_THRESHOLD - 1)
    assert b.deposit() is False
    assert world.actions == []


def test_full_bag_walks_to_a_far_altar() -> None:
    world, b = setup(FAR_ALTAR, gems=DEPOSIT_THRESHOLD)
    assert b.deposit() is True
    assert b.focused_altar == Vec2(14, 2)
    assert world.me_champion().pos == Vec2(5, 2) or world.me_champion().pos.x == 5


def test_adjacent_to_altar_submits_without_moving() -> None:
    world, b = setup(". . M A .", gems=NEAR_ALTAR_THRESHOLD)
    assert b.deposit() is True
    assert world.moves() == []
    assert world.submits() == [(0, Vec2(3, 0))]


def test_moves_next_to_altar_and_submits_in_the_same_turn() -> None:
    world, b = setup(". M . A .", gems=NEAR_ALTAR_THRESHOLD)
    assert b.deposit() is True
    assert world.me_champion().pos == Vec2(2, 0)
    assert world.submits() == [(0, Vec2(3, 0))]


def test_keeps_its_chosen_altar_across_turns() -> None:
    world, b = setup(FAR_ALTAR, gems=DEPOSIT_THRESHOLD)
    b.deposit()
    chosen = b.focused_altar
    world.act_as(world.me_champion())
    world.altars.set(Vec2(0, 0))  # a new, closer altar appears; we stay committed
    b.deposit()
    assert b.focused_altar == chosen


def test_does_not_mutate_the_cached_altar_board() -> None:
    _, b = setup(NEAR_ALTAR, gems=DEPOSIT_THRESHOLD)
    before = game_map.altars().copy()
    b.deposit()
    assert game_map.altars() == before


def test_thresholds_are_ordered() -> None:
    assert 0 < bot.NEAR_ALTAR_THRESHOLD <= bot.DEPOSIT_THRESHOLD


def test_near_range_constant_is_8() -> None:
    assert NEAR_ALTAR_RANGE == 8  # mite-analysis.md section 10: bank if the altar is within ~8 tiles


def plan_with_altars(home: tuple[int, int], backup: tuple[int, int] | None = None) -> bytes:
    return map_plan.encode(5, map_plan.MAP_NORMAL, home, backup, [], [], [int(ChampionDraft.VESPER_VALE)], [])


def test_only_home_side_altars_are_used() -> None:
    world, b = setup(
        """
        . . . . . . . . . . . . . . . .
        . A . M . . . . . . . . . A . .
        . . . . . . . . . . . . . . . .
        """,
        gems=DEPOSIT_THRESHOLD,
    )
    world.draft_memory = plan_with_altars(home=(13, 1))  # the nearer altar is on the enemy side
    assert b.deposit() is True
    assert b.focused_altar == Vec2(13, 1)


def test_backup_altar_counts_as_home_side() -> None:
    world, b = setup(NEAR_ALTAR, gems=NEAR_ALTAR_THRESHOLD)
    world.altars.set(Vec2(7, 0))
    world.draft_memory = plan_with_altars(home=(7, 0), backup=(5, 2))
    assert b.deposit() is True
    assert b.focused_altar in (Vec2(5, 2), Vec2(7, 0))


def test_near_enemy_side_altar_is_not_banked_at() -> None:
    world, b = setup(NEAR_ALTAR, gems=NEAR_ALTAR_THRESHOLD)
    world.altars.set(Vec2(7, 0))
    world.draft_memory = plan_with_altars(home=(7, 0))
    b.deposit()
    assert b.focused_altar == Vec2(7, 0)


def test_bigger_bag_banks_at_an_altar_further_away() -> None:
    world, b = setup(FAR_ALTAR, gems=MID_BAG_THRESHOLD)  # altar 10 tiles away: within MID_BAG_RANGE
    assert MID_BAG_RANGE >= 10
    assert b.deposit() is True
    assert b.focused_altar == Vec2(14, 2)


# ----------------------------------------------------------------- altars among awake camps (02guardians)

GUARDED_ALTAR = """
    S . . . . . . . . . . . . . . .
    . . . . . . . . . . . . . . . .
    . . . . M . . . . . . . . . A .
    . . . . . . . . . . . . . . . .
"""


def guarded(me_at: tuple[int, int], awake: bool = True, gems: int = DEPOSIT_THRESHOLD) -> tuple[World, Bot]:
    """A monolith two tiles from the altar reaches every tile around it, and hits far too hard to tribute under."""
    world, b = setup(GUARDED_ALTAR, gems=gems)
    world.vision_radius = 8  # champions see 8 tiles
    me = world.me_champion()
    me.pos = Vec2(*me_at)
    world.add_camp_group([(12, 2)], kind=CampType.MONOLITH).camps()[0].awake = awake
    return world, b


def test_waits_out_of_reach_while_awake_camps_guard_the_altar() -> None:
    world, b = guarded((4, 2))
    assert b.deposit() is True
    assert world.moves() == []
    assert world.submits() == []


PLAZA = """
    M . . . . . . . . . . .
    . . . . S S S . . . . .
    . . . . S S S . . . . .
    . . . . S S S . . . . .
    . . . . . . . . . . . .
    . . . . . . . . . . . .
    . . . . . . . . . . . .
    . . . . . . . . . . . .
    . . . . . A . . . . . .
"""


def test_waiting_on_spawn_in_reach_of_an_awake_guard_steps_out_of_its_reach() -> None:
    """04plaza: a golem by our altar reaches part of our spawn; waiting there kept it awake for 1,700 rounds."""
    world, b = setup(PLAZA, gems=DEPOSIT_THRESHOLD)
    world.vision_radius = 8
    me = world.me_champion()
    me.pos = Vec2(5, 2)  # on spawn, 5 tiles from the golem (THREAT_RADIUS)
    world.add_camp_group([(5, 7)], kind=CampType.GOLEM).camps()[0].awake = True
    assert b.deposit() is True
    assert me.pos.chebyshev_distance(Vec2(5, 7)) > bot.THREAT_RADIUS
    assert game_map.spawn_region(cambc.Team.ALLY).is_set(me.pos)  # still on spawn


def test_backs_off_when_an_awake_guard_can_hit_us() -> None:
    world, b = guarded((8, 2))
    assert b.deposit() is True
    assert world.me_champion().pos.chebyshev_distance(Vec2(12, 2)) == 5  # stepped towards our spawn


def test_sleeping_guards_do_not_stop_a_tribute() -> None:
    world, b = guarded((8, 2), awake=False)
    assert b.deposit() is True
    assert world.me_champion().pos.x == 9  # one step closer to the altar


def test_low_health_under_camp_fire_cancels_the_tribute() -> None:
    world, b = guarded((13, 2))
    me = world.me_champion()
    me.submitting = True
    me.hp = me.max_hp * (bot.RECALL_HEALTH_FRACTION - 0.1)
    b.take_turn()
    assert ("cancel_submit", me.id) in world.actions
    assert me.is_submitting_gems() is False


def test_healthy_champion_finishes_the_tribute_under_camp_fire() -> None:
    world, b = guarded((13, 2))
    me = world.me_champion()
    me.submitting = True
    b.take_turn()
    assert me.is_submitting_gems() is True
    assert world.actions == []


# ----------------------------------------------------------------- awake camps that can't reach every altar tile

HORSESHOE = """
    . . . . . . . . . . . . .
    . . . . . . . . . . . . .
    . . . . . . A . . . . . .
    . . . . . . . . . . . . .
    . . . . . . . . . . . . .
    . . . . . . . . . . . . .
    . . . . . . M . . . . . .
"""


def horseshoe(health: float = 100, gems: int = DEPOSIT_THRESHOLD) -> tuple[World, Bot]:
    """04horseshoes: awake golems five tiles left and right of the altar reach four."""
    world, b = setup(HORSESHOE, gems=gems)
    world.vision_radius = 8
    me = world.me_champion()
    me.hp = me.max_hp = health
    for x in (1, 11):
        world.add_camp_group([(x, 2)], kind=CampType.GOLEM).camps()[0].awake = True
    return world, b


def test_walks_to_an_altar_tile_the_awake_camps_cannot_reach() -> None:
    world, b = horseshoe()
    me = world.me_champion()
    for _ in range(4):
        assert b.deposit() is True
        world.act_as(me)
    assert me.pos == Vec2(6, 3)  # in line with the altar: five tiles from both golems
    assert world.submits() == [(0, Vec2(6, 2))]


def test_never_steps_into_their_reach_on_the_way() -> None:
    world, b = horseshoe()
    me = world.me_champion()
    for _ in range(4):
        b.deposit()
        assert all(me.pos.chebyshev_distance(Vec2(x, 2)) > 4 for x in (1, 11))
        world.act_as(me)


BESIEGED = """
    . . . . . . .
    . . M A . . .
    . . . . . . .
"""


def besieged(health: float, gems: int) -> tuple[World, Bot]:
    """An awake wolf next to the altar reaches every tile around it."""
    world, b = setup(BESIEGED, gems=gems)
    world.vision_radius = 8
    me = world.me_champion()
    me.hp = me.max_hp = health
    world.add_camp_group([(4, 1)], kind=CampType.WOLF).camps()[0].awake = True
    return world, b


def test_tributes_under_fire_when_the_damage_is_small() -> None:
    world, b = besieged(health=1000, gems=20)  # two turns of a wolf's 20: nothing
    assert b.deposit() is True
    assert world.submits() == [(0, Vec2(3, 1))]


def test_waits_when_the_tribute_would_cost_too_much_health() -> None:
    world, b = besieged(health=100, gems=40)  # four turns of 20 leaves 20%: under the recall line
    assert b.deposit() is True
    assert world.submits() == []
    assert world.me_champion().pos.chebyshev_distance(Vec2(4, 1)) > 1  # backing off


# ----------------------------------------------------------------- banking instead of standing around


def test_banks_while_its_camp_respawns_if_the_trip_fits() -> None:
    world, b = setup(NEAR_ALTAR, gems=bot.WAIT_BANK_GEMS)  # altar four tiles away, bag under every threshold
    b.target, b.respawn_at = 0, {0: world.round + 20}
    assert b.deposit() is True
    assert b.focused_altar == Vec2(5, 2)


def test_stays_by_its_camp_when_it_respawns_too_soon() -> None:
    world, b = setup(NEAR_ALTAR, gems=bot.WAIT_BANK_GEMS)
    b.target, b.respawn_at = 0, {0: world.round + 6}
    assert b.deposit() is False
    assert world.actions == []


# ======================================================================= altars walled in by camps (stall fixes)


def bank_turns(world: World, b: Bot, turns: int) -> list[bool]:
    """Run ``turns`` deposit turns as our champion; return what deposit() said each time."""
    me = world.me_champion()
    said = []
    for _ in range(turns):
        world.round += 1
        world.act_as(me)
        said.append(b.deposit())
    return said


# A camp column covers the altar's near side (01shortcut): free tiles wait on the far side.
CAMPS_BESIDE_ALTAR = """
    . . . . . .
    . . . . . .
    . M . A . .
    . . . . . .
    . . . . . .
"""


def test_walks_round_camps_beside_the_altar_to_a_free_tile() -> None:
    world, b = setup(CAMPS_BESIDE_ALTAR, gems=NEAR_ALTAR_THRESHOLD)
    world.add_camp_group([(2, 1), (2, 2), (2, 3)])
    bank_turns(world, b, 4)
    me = world.me_champion()
    assert me.pos.chebyshev_distance(Vec2(3, 2)) == 1 and me.pos.x > 2
    assert world.submits()


# The only tile next to the altar holds a monolith (01boss-battle).
MONOLITH_GATE = """
    . . . . . .
    . . # # # .
    . M . A # .
    . . # # # .
"""


def test_gives_up_an_altar_a_monolith_walls_in() -> None:
    world, b = setup(MONOLITH_GATE, gems=NEAR_ALTAR_THRESHOLD)
    world.add_camp_group([(2, 2)], hp=20000, kind=CampType.MONOLITH)
    said = bank_turns(world, b, bot.BANK_STUCK_TURNS)
    assert said[:-1] == [True] * (bot.BANK_STUCK_TURNS - 1) and said[-1] is False
    assert world.attacks() == []  # never takes a monolith on alone
    assert b.focused_altar is None
    assert b.blocked_altars[(3, 2)] > world.round
    assert bank_turns(world, b, 1) == [False]  # leaves it alone for a while: farms instead


# Wolves ring the altar (02the-pack).
WOLF_RING = """
    . . . . . . .
    . . . . . . .
    . . . . . . .
    M . . A . . .
    . . . . . . .
    . . . . . . .
    . . . . . . .
"""


def test_attacks_the_camp_in_the_way_when_camps_ring_the_altar() -> None:
    world, b = setup(WOLF_RING, gems=NEAR_ALTAR_THRESHOLD)
    world.vision_radius = 8  # the engine's: the whole ring in sight
    ring = [(x, y) for x in range(1, 6) for y in range(1, 6) if x in (1, 5) or y in (1, 5)]
    group = world.add_camp_group(ring, hp=1350, kind=CampType.WOLF)
    assert b.deposit() is True
    [(_, target)] = world.attacks()
    assert target in {int(camp) for camp in group.camps()}
    assert world.moves() == []


def test_pacing_between_two_tiles_counts_as_stuck() -> None:
    _, b = setup(NEAR_ALTAR, gems=NEAR_ALTAR_THRESHOLD)
    b.bank_trail = [(2, 2), (1, 2)]  # we stand on (1, 2)
    with (
        mock.patch.object(bot, "move_towards_closest", return_value=True),
        mock.patch.object(Bot, "break_through", return_value=False) as through,
    ):
        b.deposit()  # "moved", but onto a tile of our trail (the champion did not move)
    through.assert_called_once()
    assert b.bank_stuck == 1


def test_walled_off_altar_is_skipped_and_another_altar_used() -> None:
    world, b = setup(". . . A . M . . . A", gems=DEPOSIT_THRESHOLD)
    b.blocked_altars[(3, 0)] = world.round + 10
    b.deposit()
    assert b.focused_altar == Vec2(9, 0)


# ----------------------------------------------------------------- the last rounds (v7)


def test_a_small_bag_goes_home_before_the_game_ends() -> None:
    """Four gems is no reason to bank mid-game, but at the end of the game a carried bag counts for nothing."""
    world, b = setup(FAR_ALTAR, gems=4)
    assert b.deposit() is False  # mid-game: keep farming
    world.round = bot.LAST_ROUND - 25  # the altar is 10 tiles away: the trip still fits, and it is time
    world.act_as(world.me_champion())
    assert b.deposit() is True
    assert b.focused_altar == Vec2(14, 2)


def test_no_trip_to_the_altar_that_can_not_finish_in_time() -> None:
    world, b = setup(FAR_ALTAR, gems=4)
    world.round = bot.LAST_ROUND - 5  # ten tiles away: no tribute before the end
    world.act_as(world.me_champion())
    assert b.deposit() is False


def test_the_last_rounds_do_not_send_us_home_too_early() -> None:
    world, b = setup(FAR_ALTAR, gems=4)
    world.round = bot.LAST_ROUND - 120  # plenty of time for a ten-tile walk: farm on
    world.act_as(world.me_champion())
    assert b.deposit() is False
