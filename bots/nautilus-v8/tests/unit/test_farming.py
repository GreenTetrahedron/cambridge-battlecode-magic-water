"""Split farming: scoring, exclusions, claims and target choice (mite-analysis.md sections 3 and 10)."""

from __future__ import annotations

import pytest

import bot
import farming
import map_plan
from bot import Bot
from cambc import CampType, ChampionDraft, ChampionType, ItemType, Vec2, World
from map_plan import ZONE_ENEMY, ZONE_MIDDLE, ZONE_OWN, ZONE_UNREACHABLE

C = CampType


# ======================================================================= pure scoring


def test_group_reward_sums_health_and_value() -> None:
    assert farming.group_reward([C.GEM_CLUSTER]) == (120, 7.0)
    assert farming.group_reward([C.WOLF, C.ELK]) == (1350 + 2400, 4 + 8 + 15 + 18)
    assert farming.group_reward([None]) == (1350, 4 + 8)  # unknown camp: scored like a wolf


def test_zone_weight_pushes_into_the_middle_over_time() -> None:
    assert farming.zone_weight(ZONE_OWN, 0) == 1.0
    assert farming.zone_weight(ZONE_MIDDLE, 0) == farming.MIDDLE_START_WEIGHT
    half = farming.FULL_PUSH_ROUND // 2
    assert farming.zone_weight(ZONE_MIDDLE, half) == pytest.approx((1 + farming.MIDDLE_START_WEIGHT) / 2)
    assert farming.zone_weight(ZONE_MIDDLE, 5000) == 1.0
    assert farming.zone_weight(ZONE_ENEMY, 1500) == farming.zone_weight(ZONE_UNREACHABLE, 0) == 0.0


def test_near_gem_cluster_beats_a_far_wolf() -> None:
    damage = farming.damage_per_turn(50, 100)
    gem = farming.score_group(7, 1.0, 5, 120 / damage, 0)
    wolf = farming.score_group(12, 1.0, 20, 1350 / damage, 0)
    assert gem > wolf


def test_damage_taken_kills_the_weakest_camp_first() -> None:
    assert farming.damage_taken([C.GEM_CLUSTER, C.GOLD_CLUSTER], 50) == 0
    assert farming.damage_taken([C.WOLF], 50) == pytest.approx(20 * 1350 / 50)
    # wolf first (27 turns, 20/turn), then elk (another 48 turns, 60/turn)
    assert farming.damage_taken([C.ELK, C.WOLF], 50) == pytest.approx(20 * 27 + 60 * (27 + 48))
    # clusters come last and never hit back: they add nothing, however many there are
    assert farming.damage_taken([C.GEM_CLUSTER] * 6 + [C.WOLF], 50) == pytest.approx(20 * 27)


def test_trips_needed_counts_recalls() -> None:
    # 1000 max health, recall at 45%: 550 to spend now from full health, 550 per later trip
    assert farming.trips_needed(500, 1000, 1000) == 1
    assert farming.trips_needed(600, 1000, 1000) == 2
    assert farming.trips_needed(1650, 1000, 1000) == 3
    assert farming.trips_needed(1700, 1000, 1000) == 4
    assert farming.trips_needed(100, 400, 1000) == 2  # already near recall health


def test_party_size_is_the_fewest_champions_within_the_trip_limit() -> None:
    assert farming.party_size(500, 1000) == 1
    assert farming.party_size(1650, 1000) == 1  # 3 trips alone
    assert farming.party_size(1700, 1000) == 2  # 4 trips alone; a pair takes ~425 each
    assert farming.party_size(9 * 1650, 1000) == 3
    assert farming.party_size(9 * 1700, 1000) is None  # too much even for three


def test_group_too_tough_alone_is_shared_and_too_tough_for_a_party_is_left_out() -> None:
    scores = score([5, 5, 5, 5], dangers=[100.0, 700.0, 2000.0, 20000.0], health_left=1000, max_health=1000)
    assert set(scores) == {0, 1, 2}
    assert scores[1] < scores[0]  # the second trip costs a recall and the walk back
    assert scores[2] < scores[0]  # a pair splits the reward


def test_full_groups_are_left_out_and_a_started_party_is_joined() -> None:
    kw: dict = {"dangers": [100.0, 2000.0, 2000.0], "health_left": 1000, "max_health": 1000}
    alone = score([5, 5, 5], **kw)
    shared = score([5, 5, 5], claimed={0: 1, 1: 1}, **kw)
    assert 0 not in shared  # one champion fills a group it can clear alone
    assert shared[1] == pytest.approx(farming.PARTY_JOIN_BONUS * alone[1])  # a teammate waits for a partner
    assert shared[2] == alone[2]
    assert 1 not in score([5, 5, 5], claimed={1: 2}, **kw)  # the pair is complete


def score(walks: list[int], **kw: object) -> dict[int, float]:
    count = len(walks)
    args: dict = {
        "rewards": [(1000, 10.0)] * count,
        "walks": walks,
        "zones": [ZONE_OWN] * count,
        "late_only": [False] * count,
        "respawn_at": {},
        "excluded": set(),
        "now": 100,
        "damage": 50.0,
        "ahead": False,
    }
    args.update(kw)
    return farming.score_groups(**args)


def test_closer_group_scores_higher() -> None:
    scores = score([5, 15])
    assert scores[0] > scores[1]


def test_enemy_unreachable_and_claimed_groups_are_left_out() -> None:
    scores = score([5, 5, farming.UNREACHED, 5], zones=[ZONE_OWN, ZONE_ENEMY, ZONE_OWN, ZONE_OWN], excluded={3})
    assert set(scores) == {0}


@pytest.mark.parametrize(("now", "ahead", "allowed"), [(100, True, False), (900, False, False), (900, True, True)])
def test_monoliths_only_late_and_when_ahead(now: int, ahead: bool, allowed: bool) -> None:
    scores = score([5, 5], late_only=[False, True], now=now, ahead=ahead)
    assert (1 in scores) is allowed


def test_a_group_still_respawning_on_arrival_pays_the_wait() -> None:
    scores = score([5, 5], respawn_at={1: 100 + 5 + 30})
    assert scores[1] < scores[0]
    assert score([5, 5], respawn_at={1: 100 + 3})[1] == scores[0]  # back before we get there: no penalty


# ======================================================================= bot target choice


def farm_world(me_at=(1, 4), width=20, height=9, **kw: object) -> World:
    """A champion with real-ish stats (Vendetta-like), so a wolf is safe to solo."""
    world = World(width=width, height=height, vision_radius=6)
    stats: dict = {"hp": 900, "strength": 65, "focus": 100}
    stats.update(kw)
    world.act_as(world.add_ally(me_at, **stats))
    return world


def plan_memory(zones: list[int], openings: list[int] | None = None, late: list[bool] | None = None) -> bytes:
    late = late or [False] * len(zones)
    return map_plan.encode(
        5,
        map_plan.MAP_NORMAL,
        None,
        None,
        openings or [],
        [],
        [int(ChampionDraft.VESPER_VALE)],
        [map_plan.pack_group(zone, 0, is_late) for zone, is_late in zip(zones, late, strict=True)],
    )


def test_picks_the_best_group_and_claims_it() -> None:
    world = farm_world()
    world.add_camp_group([(15, 4)], kind=C.WOLF)  # 0: far
    world.add_camp_group([(4, 4)], kind=C.GEM_CLUSTER)  # 1: near and cheap
    b = Bot()
    assert b.farm_camps() is True
    assert b.target == 1
    assert world.shared[0] == 2


def test_never_targets_the_enemy_third() -> None:
    world = farm_world()
    world.add_camp_group([(4, 4)], kind=C.GEM_CLUSTER)  # 0: close, but the plan says enemy third
    world.add_camp_group([(12, 4)], kind=C.WOLF)  # 1
    world.draft_memory = plan_memory([ZONE_ENEMY, ZONE_OWN])
    b = Bot()
    b.farm_camps()
    assert b.target == 1


def test_nothing_farmable_returns_false_and_claims_nothing() -> None:
    world = farm_world()
    world.add_camp_group([(4, 4)])
    world.draft_memory = plan_memory([ZONE_ENEMY])
    b = Bot()
    assert b.farm_camps() is False
    assert b.target is None and world.shared[0] == 0
    assert world.actions == []


def test_opening_from_the_draft_comes_first() -> None:
    world = farm_world()
    world.add_camp_group([(4, 4)], kind=C.GEM_CLUSTER)  # 0: the best by score
    world.add_camp_group([(9, 4)], kind=C.WOLF)  # 1: the draft's opening for our slot
    world.draft_memory = plan_memory([ZONE_OWN, ZONE_OWN], openings=[1])
    b = Bot()
    b.farm_camps()
    assert b.target == 1


def test_claimed_opening_is_skipped() -> None:
    world = farm_world()
    world.add_camp_group([(4, 4)], kind=C.GEM_CLUSTER)
    world.add_camp_group([(9, 4)], kind=C.GOLD_CLUSTER)  # clusters are farmed alone
    world.add_ally((0, 0))  # rank 1
    world.shared[1] = 2  # claimed group 1
    world.draft_memory = plan_memory([ZONE_OWN, ZONE_OWN], openings=[1])
    b = Bot()
    b.farm_camps()
    assert b.target == 0


def test_two_champions_in_one_round_take_different_camps() -> None:
    world = farm_world()
    second = world.add_ally((1, 5))
    world.add_camp_group([(4, 4)], kind=C.GEM_CLUSTER)
    world.add_camp_group([(4, 7)], kind=C.GEM_CLUSTER)
    first_bot, second_bot = Bot(), Bot()
    first_bot.farm_camps()
    world.act_as(second)
    second_bot.farm_camps()
    assert {first_bot.target, second_bot.target} == {0, 1}
    assert sorted(world.shared[:2]) == [1, 2]


def test_lower_ranked_ally_wins_a_shared_claim() -> None:
    world = World(width=20, height=9, vision_radius=6)
    world.add_ally((1, 1))  # rank 0
    me = world.act_as(world.add_ally((1, 4)))  # rank 1
    world.add_camp_group([(4, 4)], kind=C.GEM_CLUSTER)
    world.add_camp_group([(8, 4)], kind=C.GEM_CLUSTER)
    b = Bot()
    b.farm_camps()
    assert b.target == 0
    world.shared[0] = 1  # rank 0 claims the same group
    world.round += 1
    world.act_as(me)
    b.farm_camps()
    assert b.target == 1


def test_target_is_kept_unless_something_much_better_turns_up() -> None:
    world = farm_world()
    world.add_camp_group([(10, 4)], kind=C.WOLF)
    b = Bot()
    b.farm_camps()
    assert b.target == 0
    world.add_camp_group([(1, 7)], kind=C.WOLF)  # a bit closer: not worth switching
    world.round += bot.RESCORE_ROUNDS
    world.act_as(world.me_champion())
    b.camp_layout = b.group_rewards = None  # let the bot see the new group
    b.farm_camps()
    assert b.target == 0
    world.add_camp_group([(2, 2)], kind=C.GEM_CLUSTER)  # far better
    world.round += bot.RESCORE_ROUNDS
    world.act_as(world.me_champion())
    b.camp_layout = b.group_rewards = None
    b.farm_camps()
    assert b.target == 2


def test_a_scheduled_rescore_waits_for_a_turn_with_fuel_but_not_for_long() -> None:
    world = farm_world()
    world.add_camp_group([(10, 4)], kind=C.WOLF)
    b = Bot()
    b.farm_camps()
    assert b.target == 0
    world.add_camp_group([(2, 2)], kind=C.GEM_CLUSTER)  # far better
    b.camp_layout = b.group_rewards = None
    world.fuel = bot.TURN_REST_FUEL - 1  # a heavy turn
    world.round += bot.RESCORE_ROUNDS
    world.act_as(world.me_champion())
    b.farm_camps()
    assert b.target == 0  # put off
    world.round += bot.RESCORE_DELAY_MAX
    world.act_as(world.me_champion())
    b.farm_camps()
    assert b.target == 1  # not put off for ever


def test_a_forced_rescore_short_of_fuel_measures_now_and_scores_next_turn() -> None:
    world = farm_world()
    world.add_camp_group([(10, 4)], kind=C.WOLF)
    b = Bot()
    b.farm_camps()
    assert b.target == 0
    b.drop_target()  # e.g. just captured it
    world.round += bot.WALKS_FRESH + 1  # our last walks are stale
    world.fuel = bot.TURN_REST_FUEL - 1  # the walks leave too little for the scoring
    world.act_as(world.me_champion())
    assert b.farm_camps() is True  # holds still (no recall to shop) ...
    assert b.target is None and b.walks_round == world.round
    world.round += 1
    world.fuel = 2_500_000
    world.act_as(world.me_champion())
    b.farm_camps()
    assert b.target == 0  # ... and picks next turn


def test_target_seen_respawning_is_dropped() -> None:
    world = farm_world()
    captured = world.add_camp_group([(3, 4)], kind=C.GEM_CLUSTER)
    world.add_camp_group([(9, 4)], kind=C.WOLF)
    b = Bot()
    b.farm_camps()
    assert b.target == 0
    captured.set_respawning(timer=40)
    world.round += 1
    world.act_as(world.me_champion())
    b.farm_camps()
    assert b.target == 1


def test_sleeping_camp_of_another_group_is_not_hit() -> None:
    world = farm_world(me_at=(5, 4))
    other = world.add_camp_group([(6, 4)], kind=C.WOLF)  # adjacent, but not our target
    world.add_camp_group([(5, 7)], kind=C.GEM_CLUSTER)  # 1: our target
    b = Bot()
    b.target, b.target_round, b.opened = 1, world.round, True
    b.farm_camps()
    assert b.target == 1
    assert int(other.camps()[0]) not in [target for _, target in world.attacks()]


def test_awake_camp_in_range_is_hit_back() -> None:
    world = farm_world(me_at=(5, 4))
    other = world.add_camp_group([(6, 4)], kind=C.WOLF)
    other.camps()[0].awake = True
    world.add_camp_group([(5, 8)], kind=C.GEM_CLUSTER)
    b = Bot()
    b.target, b.target_round, b.opened = 1, world.round, True
    b.farm_camps()
    assert world.attacks()[0] == (0, int(other.camps()[0]))


def test_stuck_champion_gives_its_target_up() -> None:
    world = farm_world()
    world.add_camp_group([(10, 4)], kind=C.WOLF)
    me = world.me_champion()
    b = Bot()
    for _ in range(bot.STUCK_TURNS):
        world.round += 1
        world.act_as(me)
        me.moved = True  # can't move (as if blocked every turn)
        b.farm_camps()
    assert b.target is None
    assert b.avoid_until[0] > world.round
    assert world.shared[0] == 0


def test_champion_finds_its_opening_slot_by_type() -> None:
    world = farm_world(kind=ChampionType.VESPER_VALE)
    world.add_camp_group([(4, 4)], kind=C.GEM_CLUSTER)
    world.add_camp_group([(9, 4)], kind=C.WOLF)
    world.draft_memory = plan_memory([ZONE_OWN, ZONE_OWN], openings=[1])
    b = Bot()
    b.farm_camps()
    assert b.target == 1
    assert world.me_champion().pos != Vec2(1, 4)


def test_two_champions_team_up_on_a_camp_too_tough_alone() -> None:
    world = farm_world(hp=300, strength=90)
    world.add_camp_group([(4, 4)], kind=C.ELK)  # 60 damage a turn for ~27 turns: ~1600 damage, 6 trips alone
    first = Bot()
    first.farm_camps()
    assert first.target == 0
    assert first.party_for(0) == 2
    second_champion = world.add_ally((1, 6), hp=300, strength=90, focus=100)
    world.act_as(second_champion)
    second = Bot()
    second.farm_camps()
    assert second.target == 0  # joins the first
    world.act_as(world.add_ally((1, 2), hp=300, strength=90, focus=100))
    third = Bot()
    third.farm_camps()
    assert third.target is None  # the pair is complete


def test_jungle_emblem_lets_a_champion_take_a_tougher_camp() -> None:
    world = farm_world(hp=1500, strength=200)
    world.add_camp_group([(4, 4)], kind=C.GOLEM)  # 5000 health, 120 damage a turn: ~2670 damage to clear
    b = Bot()
    b.farm_camps()
    before = b.dangers[0]
    me = world.me_champion()
    me.items[int(ItemType.JUNGLE_EMBLEM_OF_STRENGTH)] = 1
    me.items[int(ItemType.DURABILITY_EMBLEM_OF_HEALTH)] = 1  # ~1680 damage: 3 trips
    world.round += bot.RESCORE_ROUNDS
    world.act_as(me)
    assert b.camp_damage_factor() == pytest.approx(0.63)
    b.farm_camps()
    assert b.target == 0
    assert b.dangers[0] == pytest.approx(0.63 * before)
    assert farming.party_size(b.dangers[0], me.max_health()) == 1  # alone it is now 3 trips, not 4
    assert b.party_for(0) == 2  # still fought as a pair (squads, see test_squads_*)


# ======================================================================= draft-plan extras on the first turn


def extras_memory(count: int, walks: list[int], kinds: list[list]) -> bytes:
    return map_plan.encode(
        5,
        map_plan.MAP_NORMAL,
        None,
        None,
        [],
        [],
        [int(ChampionDraft.VESPER_VALE)],
        [map_plan.pack_group(ZONE_OWN, 0, False)] * count,
        walks,
        kinds,
    )


def spawn_farm_world() -> World:
    world = farm_world()
    world.spawns[0].set(Vec2(1, 4))  # we stand on our spawn, as on the first turn
    world.add_camp_group([(4, 4)], kind=C.GEM_CLUSTER)
    world.add_camp_group([(12, 4)], kind=C.WOLF)
    return world


def count_engine_reads(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    reads: list[int] = []
    real = bot.camp_kinds

    def counted(group):
        reads.append(1)
        return real(group)

    monkeypatch.setattr(bot, "camp_kinds", counted)
    return reads


def test_first_turn_takes_camp_types_and_walks_from_the_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    world = spawn_farm_world()
    world.draft_memory = extras_memory(2, [5, 30], [[int(C.GEM_CLUSTER)], [int(C.WOLF)]])
    reads = count_engine_reads(monkeypatch)
    b = Bot()
    b.farm_camps()
    assert reads == []  # no camp type read from the engine
    assert b.group_kinds == [(int(C.GEM_CLUSTER),), (int(C.WOLF),)]
    assert b.walks == [5, 30]  # the draft's walks (deliberately not the true 3 and 11): no search of our own
    assert b.target == 0


def test_plan_for_another_map_is_not_trusted(monkeypatch: pytest.MonkeyPatch) -> None:
    world = spawn_farm_world()
    world.draft_memory = extras_memory(3, [5, 30, 20], [[0], [0], [0]])  # three groups, the map has two
    reads = count_engine_reads(monkeypatch)
    b = Bot()
    b.farm_camps()
    assert len(reads) == 2  # read from the engine instead
    assert b.walks == [3, 11]  # measured ourselves


def test_walks_from_the_plan_are_only_used_on_our_spawn() -> None:
    world = spawn_farm_world()
    world.spawns[0].set(Vec2(1, 4), False)  # our spawn is elsewhere
    world.spawns[0].set(Vec2(0, 0))
    world.draft_memory = extras_memory(2, [5, 30], [[int(C.GEM_CLUSTER)], [int(C.WOLF)]])
    b = Bot()
    b.farm_camps()
    assert b.walks == [3, 11]  # not on the spawn: our own measurement


# ======================================================================= squads (mite-attack-farming-analysis.md 2-3)


def test_squads_fight_monsters_and_leave_clusters_solo() -> None:
    wolf, elk, gem = int(C.WOLF), int(C.ELK), int(C.GEM_CLUSTER)
    assert farming.squad_size((gem, gem), 1, 6) == 1
    assert farming.squad_size((wolf,), 1, 6) == 2
    assert farming.squad_size((gem, wolf), 1, 6) == 2
    assert farming.squad_size((wolf, wolf), 1, 6) == 3
    assert farming.squad_size((elk,), 1, 6) == 3
    assert farming.squad_size((elk,), 1, 3) == 2  # one champion of three stays free
    assert farming.squad_size((elk,), 1, 1) == 2
    assert farming.squad_size((elk,), 3, 3) == 3  # never fewer than the group needs
    assert farming.squad_size((elk,), None, 6) is None


def test_capture_order_puts_marcella_and_vesper_vale_first_and_cassi_last() -> None:
    order = sorted(
        [
            ChampionType.CASSI,
            ChampionType.ISSAC,
            ChampionType.HEART_OF_RUIN,
            ChampionType.VENDETTA,
            ChampionType.VESPER_VALE,
            ChampionType.MARCELLA,
            ChampionType.TAVI,
        ],
        key=lambda kind: farming.capture_key(kind, 0),
    )
    assert order == [
        ChampionType.MARCELLA,
        ChampionType.VESPER_VALE,
        ChampionType.VENDETTA,
        ChampionType.HEART_OF_RUIN,
        ChampionType.TAVI,
        ChampionType.ISSAC,
        ChampionType.CASSI,
    ]


def squad_world(my_kind: ChampionType, mate_kind: ChampionType, mate_at: tuple[int, int]) -> World:
    """Us on a dead wolf's tile, a squad mate claiming the same group at ``mate_at``."""
    world = farm_world(me_at=(4, 4), kind=my_kind)
    world.add_camp_group([(4, 4)], kind=C.WOLF).set_reward_available()
    world.add_camp_group([(12, 4)], kind=C.GEM_CLUSTER)
    world.add_ally(mate_at, kind=mate_kind)
    world.shared[1] = 1  # the mate (rank 1) claims group 0
    return world


def test_squad_mate_first_in_capture_order_takes_the_reward() -> None:
    world = squad_world(ChampionType.VENDETTA, ChampionType.MARCELLA, (5, 5))
    b = Bot()
    b.target = 0
    b.target_round = world.round
    b.farm_camps()
    assert b.target == 1  # walked on to the next group
    assert world.me_champion().pos != Vec2(4, 4)  # and off the dead group's tile, so the reward isn't split
    assert b.avoid_until[0] > world.round


def test_first_in_capture_order_stays_to_capture() -> None:
    world = squad_world(ChampionType.MARCELLA, ChampionType.VENDETTA, (5, 5))
    b = Bot()
    b.target = 0
    b.target_round = world.round
    b.farm_camps()
    assert b.target == 0
    assert world.me_champion().pos == Vec2(4, 4)


def test_a_far_squad_mate_does_not_take_the_reward() -> None:
    world = squad_world(ChampionType.VENDETTA, ChampionType.MARCELLA, (16, 4))
    b = Bot()
    b.target = 0
    b.target_round = world.round
    b.farm_camps()
    assert b.target == 0
    assert world.me_champion().pos == Vec2(4, 4)


def test_an_altar_gate_is_scored_however_tough_and_late() -> None:
    """01boss-battle: a monolith stands on the only tile next to our altar. It is scored with a full squad, from any
    zone, before the monolith round, even though no party could clear it within MAX_TRIPS."""
    rewards = [(20000, 200 + 300 / farming.GOLD_PER_GEM)]
    args = dict(
        rewards=rewards,
        walks=[10],
        zones=[map_plan.ZONE_ENEMY],
        late_only=[True],
        respawn_at={},
        excluded=set(),
        now=300,
        damage=100.0,
        ahead=False,
        dangers=[1e9],
        health_left=1000.0,
        max_health=1000.0,
        claimed={},
        parties=[None],
    )
    assert farming.score_groups(**args) == {}
    assert set(farming.score_groups(**args, gates={0})) == {0}


def test_a_prize_counts_prize_weight_times() -> None:
    plain = score([5, 5])
    prized = score([5, 5], prizes={1})
    assert prized[0] == plain[0]
    assert prized[1] == pytest.approx(farming.PRIZE_WEIGHT * plain[1])


def test_prize_party_clears_a_big_prize_fast_but_leaves_one_champion_free() -> None:
    assert farming.prize_party(360, 60.0, 4) == 1  # 00anvil's three gem clusters: one champion
    assert farming.prize_party(2760, 60.0, 6) == 3  # 00the-line's 23 clusters: ~46 turns alone
    assert farming.prize_party(5880, 60.0, 6) == farming.PRIZE_MAX_PARTY  # 00vault: capped
    assert farming.prize_party(5880, 60.0, 3) == 2  # never every body
    assert farming.prize_party(5880, 0.0, 1) == 1


def test_a_gate_no_party_can_clear_takes_the_whole_team() -> None:
    """01boss-battle: Mite goes at the monoliths by its altar with its whole team at once."""
    rewards = [(20000, 200 + 300 / farming.GOLD_PER_GEM)]
    args = dict(
        rewards=rewards,
        walks=[10],
        zones=[map_plan.ZONE_MIDDLE],
        late_only=[True],
        respawn_at={},
        excluded=set(),
        now=300,
        damage=100.0,
        ahead=False,
        dangers=[1e9],
        health_left=1000.0,
        max_health=1000.0,
        parties=[None],
        gates={0},
    )
    full = {0: farming.MAX_PARTY}
    assert farming.score_groups(**args, claimed=full) == {}
    assert set(farming.score_groups(**args, claimed=full, gate_party=6)) == {0}


# ======================================================================= jackpots (v7)


def test_a_group_holding_most_of_the_gems_is_a_jackpot() -> None:
    """00stampede: one herd (six elk, ten gem clusters) is every gem we can reach; the rest is gold."""
    herd = tuple(sorted([int(C.ELK)] * 6 + [int(C.GEM_CLUSTER)] * 10 + [int(C.GOLD_CLUSTER)] * 4))
    gold = (int(C.GOLD_CLUSTER), int(C.GOLD_CLUSTER))
    found = farming.jackpots([gold, herd, gold], [ZONE_OWN, ZONE_MIDDLE, ZONE_OWN])
    assert found == {1: pytest.approx(1.0)}


def test_jackpots_only_count_what_we_can_reach_and_never_monoliths() -> None:
    gems = (int(C.GEM_CLUSTER),)
    monolith = (int(C.MONOLITH),)
    # the enemy's and the unreachable group don't dilute ours; a monolith is late-only and no jackpot
    found = farming.jackpots([gems, gems, gems, monolith], [ZONE_OWN, ZONE_ENEMY, ZONE_UNREACHABLE, ZONE_MIDDLE])
    assert found == {0: pytest.approx(1.0)}
    # many equal groups: none holds 30%
    assert farming.jackpots([gems] * 5, [ZONE_OWN] * 5) == {}
    assert farming.jackpots([], []) == {}
    assert farming.jackpots([(int(C.GOLD_CLUSTER),)], [ZONE_OWN]) == {}  # no gems at all


# ======================================================================= monolith jackpots (v8)


def test_monoliths_are_jackpots_when_nothing_else_we_reach_gives_gems() -> None:
    """00contest / 03homonoliths: monoliths and gold clusters only. The enemy's monoliths are not ours to count."""
    monolith = (int(C.MONOLITH),)
    trio = (int(C.MONOLITH),) * 3
    gold = (int(C.GOLD_CLUSTER), int(C.GOLD_CLUSTER))
    zones = [ZONE_MIDDLE, ZONE_MIDDLE, ZONE_OWN, ZONE_ENEMY]
    assert farming.monolith_jackpots([monolith, monolith, gold, gold], zones) == {0, 1}
    assert farming.monolith_jackpots([trio, trio, gold], [ZONE_OWN, ZONE_ENEMY, ZONE_MIDDLE]) == {0}


def test_monoliths_are_no_jackpot_when_other_groups_give_gems() -> None:
    monolith = (int(C.MONOLITH),)
    gems = (int(C.GEM_CLUSTER),)
    assert farming.monolith_jackpots([monolith, gems], [ZONE_MIDDLE, ZONE_OWN]) == set()
    assert farming.monolith_jackpots([gems, monolith], [ZONE_OWN, ZONE_MIDDLE]) == set()
    # gems only in the enemy third still leave the monoliths as our only source
    assert farming.monolith_jackpots([monolith, gems], [ZONE_MIDDLE, ZONE_ENEMY]) == {0}
    assert farming.monolith_jackpots([monolith], [ZONE_ENEMY]) == set()
    assert farming.monolith_jackpots([], []) == set()


def test_group_strength_adds_up_what_the_camps_hit_for() -> None:
    assert farming.group_strength([int(C.ELK)] * 6 + [int(C.GEM_CLUSTER)] * 10) == 360
    assert farming.group_strength([int(C.GOLEM)] * 4) == 480
    assert farming.group_strength([int(C.GEM_CLUSTER)]) == 0
