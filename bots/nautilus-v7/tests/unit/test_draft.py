"""draft.play: Mite's fixed pick list per team size, with map variants (mite-analysis.md section 1)."""

from __future__ import annotations

import pytest

import draft
import map_plan
from cambc import CampType, ChampionDraft, ChampionType, Vec2, World
from map_plan import ZONE_ENEMY, ZONE_MIDDLE, ZONE_OWN, ZONE_UNREACHABLE

D = ChampionDraft
C = CampType


def draft_world(size: int = 5, width: int = 50, height: int = 50) -> World:
    world = World(width=width, height=height, team_size=size)
    world.spawns[0].set(Vec2(2, 3))
    world.start_draft()
    return world


def add_camps(world: World, kind: CampType, count: int) -> None:
    """`count` single-camp groups of `kind`, laid out row by row."""
    start = sum(len(group.camps()) for group in world.groups)
    for i in range(start, start + count):
        world.add_camp_group([(i % world.width, 10 + i // world.width)], kind=kind)


def run_draft(world: World) -> list[int]:
    for _ in range(world.team_size):
        draft.play()
    return world.draft_picks[0]


def mixed_map(world: World) -> None:
    add_camps(world, C.WOLF, 8)
    add_camps(world, C.ELK, 4)
    add_camps(world, C.GEM_CLUSTER, 10)
    add_camps(world, C.GOLD_CLUSTER, 10)


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (5, [D.VESPER_VALE, D.VENDETTA, D.HEART_OF_RUIN, D.MARCELLA, D.CASSI_AND_ISSAC]),
        (4, [D.VESPER_VALE, D.VENDETTA, D.HEART_OF_RUIN, D.CASSI_AND_ISSAC]),
        (3, [D.HEART_OF_RUIN, D.VENDETTA, D.MARCELLA]),
    ],
)
def test_standard_list_per_team_size(size: int, expected: list[int]) -> None:
    world = draft_world(size)
    mixed_map(world)
    assert run_draft(world) == expected


def test_monolith_and_gold_cluster_map_drafts_prism() -> None:
    world = draft_world(5)
    add_camps(world, C.MONOLITH, 2)
    add_camps(world, C.GOLD_CLUSTER, 30)
    assert run_draft(world) == [D.VESPER_VALE, D.PRISM, D.HEART_OF_RUIN, D.MARCELLA, D.CASSI_AND_ISSAC]


def test_three_pick_monolith_map_drafts_prism() -> None:
    world = draft_world(3, 36, 36)
    add_camps(world, C.MONOLITH, 6)
    add_camps(world, C.GOLD_CLUSTER, 26)
    assert run_draft(world) == [D.VESPER_VALE, D.HEART_OF_RUIN, D.PRISM]


def test_small_cluster_heavy_four_pick_map_opens_marcella() -> None:
    """00quarry: 35x29 with 18 gold, 14 gem clusters and 4 wolves."""
    world = draft_world(4, 35, 29)
    add_camps(world, C.GOLD_CLUSTER, 18)
    add_camps(world, C.GEM_CLUSTER, 14)
    add_camps(world, C.WOLF, 4)
    assert run_draft(world) == [D.MARCELLA, D.VENDETTA, D.HEART_OF_RUIN, D.CASSI_AND_ISSAC]


def test_small_mixed_four_pick_map_stays_standard() -> None:
    """00reverse-spiral: 30x30 but only 61% clusters, Mite still opens VV."""
    world = draft_world(4, 30, 30)
    add_camps(world, C.GEM_CLUSTER, 22)
    add_camps(world, C.WOLF, 12)
    add_camps(world, C.GOLD_CLUSTER, 6)
    add_camps(world, C.ELK, 4)
    add_camps(world, C.GOLEM, 2)
    assert run_draft(world)[0] == D.VESPER_VALE


def test_busy_three_pick_arena_drafts_vv_hor_ci() -> None:
    """02arena: 30x30 with 30 camps."""
    world = draft_world(3, 30, 30)
    add_camps(world, C.GOLD_CLUSTER, 16)
    add_camps(world, C.GEM_CLUSTER, 8)
    add_camps(world, C.WOLF, 4)
    add_camps(world, C.ELK, 2)
    assert run_draft(world) == [D.VESPER_VALE, D.HEART_OF_RUIN, D.CASSI_AND_ISSAC]


def test_starved_three_pick_map_drafts_hor_ven_mar() -> None:
    """00anvil: 37x31 with 25 camps."""
    world = draft_world(3, 37, 31)
    add_camps(world, C.GOLD_CLUSTER, 14)
    add_camps(world, C.GEM_CLUSTER, 6)
    add_camps(world, C.WOLF, 4)
    add_camps(world, C.MONOLITH, 1)
    assert run_draft(world) == [D.HEART_OF_RUIN, D.VENDETTA, D.MARCELLA]


def test_continues_the_plan_after_earlier_picks() -> None:
    world = draft_world(5)
    mixed_map(world)
    world.draft_picks[0] = [int(D.VESPER_VALE), int(D.VENDETTA)]
    draft.play()
    assert world.draft_picks[0][-1] == D.HEART_OF_RUIN


def test_opponent_picks_do_not_restrict_us() -> None:
    """GameRules: you may select the same champion as your opponent."""
    world = draft_world(5)
    mixed_map(world)
    world.draft_picks[1] = [int(D.VESPER_VALE), int(D.VENDETTA)]
    draft.play()
    assert world.draft_picks[0] == [D.VESPER_VALE]


def test_falls_back_when_the_plan_is_already_taken() -> None:
    world = draft_world(5)
    mixed_map(world)
    world.draft_picks[0] = [int(p) for p in draft.STANDARD[5][:4]] + [int(D.CASSI_AND_ISSAC)]
    world.team_size = 6
    draft.play()
    assert world.draft_picks[0][-1] == D.PRISM


def test_unusual_team_size_uses_the_five_pick_list() -> None:
    world = draft_world(2)
    mixed_map(world)
    assert run_draft(world) == [D.VESPER_VALE, D.VENDETTA]


def test_draft_memory_holds_the_picks_so_far() -> None:
    world = draft_world(4)
    mixed_map(world)
    draft.play()
    plan = map_plan.decode(world.draft_memory)
    assert plan is not None and plan.team_size == 4
    assert plan.picks == [D.VESPER_VALE]
    run_draft(world)
    plan = map_plan.decode(world.draft_memory)
    assert plan is not None and plan.picks == world.draft_picks[0]
    assert len(world.draft_memory) <= 1024


def test_empty_map_still_drafts_a_full_unique_team() -> None:
    world = draft_world(5)
    picks = run_draft(world)
    assert len(set(picks)) == 5


# ---- map plan (mite-analysis.md section 11)


def lane_world(size: int = 5) -> World:
    """A 30x5 lane: our spawn on the left edge, theirs on the right, altars along the top."""
    world = World(width=30, height=5, team_size=size)
    for y in range(5):
        world.spawns[0].set(Vec2(0, y))
        world.spawns[1].set(Vec2(29, y))
    for x in (5, 10, 25):  # ours (home), ours (backup), theirs
        world.altars.set(Vec2(x, 0))
    world.add_camp_group([(3, 2)], kind=C.ELK)  # 0: own third
    world.add_camp_group([(15, 2)], kind=C.WOLF)  # 1: middle
    world.add_camp_group([(26, 2)], kind=C.GEM_CLUSTER)  # 2: enemy third
    world.add_camp_group([(14, 4)], kind=C.MONOLITH)  # 3: middle, late only
    world.add_camp_group([(6, 3), (6, 4)], kind=C.GEM_CLUSTER)  # 4: own third, two camps
    world.start_draft()
    return world


def drafted_plan(world: World) -> map_plan.MapPlan:
    run_draft(world)
    plan = map_plan.decode(world.draft_memory)
    assert plan is not None
    return plan


def test_groups_are_split_into_thirds_by_walking_distance() -> None:
    plan = drafted_plan(lane_world())
    assert [plan.zone(i) for i in range(5)] == [ZONE_OWN, ZONE_MIDDLE, ZONE_ENEMY, ZONE_MIDDLE, ZONE_OWN]


def test_walled_off_group_is_unreachable() -> None:
    world = lane_world()
    for x in range(19, 22):
        for y in range(5):
            world.walls.set(Vec2(x, y))
    world.add_camp_group([(24, 2)], kind=C.WOLF)
    plan = drafted_plan(world)
    assert plan.zone(5) == ZONE_UNREACHABLE and plan.tier(5) == 0


def test_home_altar_is_the_nearest_on_our_side() -> None:
    plan = drafted_plan(lane_world())
    assert plan.home_altar == Vec2(5, 0)
    assert plan.backup_altar == Vec2(10, 0)


def test_enemy_side_altar_is_never_the_backup() -> None:
    world = lane_world()
    world.altars.set(Vec2(10, 0), False)
    plan = drafted_plan(world)
    assert plan.home_altar == Vec2(5, 0) and plan.backup_altar is None


def test_monolith_group_is_late_only() -> None:
    plan = drafted_plan(lane_world())
    assert plan.late_only(3)
    assert not any(plan.late_only(i) for i in (0, 1, 2, 4))


def test_enemy_groups_get_the_lowest_tier_and_close_gems_the_highest() -> None:
    plan = drafted_plan(lane_world())
    assert plan.tier(2) == 0
    assert plan.tier(4) == 7  # gem clusters next to our spawn
    assert plan.tier(4) > plan.tier(1)


def test_openings_are_near_us_never_late_or_enemy_and_paired_on_monsters() -> None:
    plan = drafted_plan(lane_world())
    openings = [plan.opening(slot) for slot in range(5)]
    assert all(group in (0, 1, 4) for group in openings)
    assert len(set(openings)) == 3  # every candidate is taken
    for group in (0, 1):  # the elk and the wolf: a pair of slots each
        assert openings.count(group) == 2
    assert openings.count(4) == 1  # the gem clusters: one champion
    assert openings[:2] == [0, 0]  # the richest (the elk next to our spawn) goes to the first picks


def test_opening_slots_fill_every_slot() -> None:
    gem, wolf = int(C.GEM_CLUSTER), int(C.WOLF)
    slots = draft.opening_slots([0, 1], [False, False], [3, 5], [2.0, 1.0], [[wolf], [gem]], 5)
    assert slots[:3] == [0, 0, 1]
    assert len(slots) == 5
    assert draft.opening_slots([], [], [], [], [], 5) == []


def test_mixed_side_opens_jungle() -> None:
    plan = drafted_plan(lane_world())
    assert plan.map_type == map_plan.MAP_NORMAL
    assert all(plan.first_emblem(slot) == map_plan.JUNGLE for slot in range(5))


def test_cluster_rich_side_opens_prospector() -> None:
    world = lane_world()
    for x in range(2, 13):
        world.add_camp_group([(x, 1)], kind=C.GEM_CLUSTER)
    plan = drafted_plan(world)  # own and middle zones: 13 cluster camps of 16
    assert plan.map_type == map_plan.MAP_CLUSTER_RICH
    assert all(plan.first_emblem(slot) == map_plan.PROSPECTOR for slot in range(5))


@pytest.mark.parametrize(
    ("size", "width", "expected"),
    [(3, 30, map_plan.MAP_STARVED), (3, 12, map_plan.MAP_SMALL_ARENA)],
)
def test_three_pick_map_types(size: int, width: int, expected: int) -> None:
    world = World(width=width, height=5, team_size=size)
    world.spawns[0].set(Vec2(0, 2))
    world.spawns[1].set(Vec2(width - 1, 2))
    world.add_camp_group([(width // 2, 0)], kind=C.WOLF)  # 2 camps: 60 tiles is busy, 150 tiles is starved
    world.add_camp_group([(width // 2, 4)], kind=C.WOLF)
    world.start_draft()
    assert drafted_plan(world).map_type == expected


def test_monolith_only_map_type() -> None:
    world = draft_world(5)
    add_camps(world, C.MONOLITH, 2)
    add_camps(world, C.GOLD_CLUSTER, 4)
    assert drafted_plan(world).map_type == map_plan.MAP_MONOLITH_ONLY


def test_champions_find_their_slot_in_the_drafted_plan() -> None:
    world = lane_world()
    run_draft(world)
    world.act_as(world.add_ally((0, 2), kind=ChampionType.ISSAC))
    plan = map_plan.load()
    assert plan is not None
    slot = plan.slot_for(ChampionType.ISSAC)
    assert slot == world.draft_picks[0].index(D.CASSI_AND_ISSAC)
    assert plan.opening(slot) is not None


def test_three_pick_cluster_heavy_map_still_opens_prospector() -> None:
    """00anvil: 3 picks, so the map type is starved, but 80% of the camps are clusters."""
    world = World(width=40, height=40, team_size=3)  # few camps for its size: starved, not an arena
    world.spawns[0].set(Vec2(0, 20))
    world.spawns[1].set(Vec2(39, 20))
    for x in range(2, 10):
        world.add_camp_group([(x, 18)], kind=C.GOLD_CLUSTER)
    world.add_camp_group([(5, 22)], kind=C.WOLF)
    world.start_draft()
    plan = drafted_plan(world)
    assert plan.map_type == map_plan.MAP_STARVED
    assert all(plan.first_emblem(slot) == map_plan.PROSPECTOR for slot in range(3))


# ---- plan extras: what the champions' first turn reads instead of the engine


def test_plan_carries_camp_types_and_spawn_walks_per_group() -> None:
    plan = drafted_plan(lane_world())
    assert plan.group_kinds == [(int(C.ELK),), (int(C.WOLF),), (int(C.GEM_CLUSTER),), (int(C.MONOLITH),),
                                (int(C.GEM_CLUSTER), int(C.GEM_CLUSTER))]
    assert plan.spawn_walks is not None
    assert plan.spawn_walks[0] == 3 and plan.spawn_walks[4] == 6  # nearest camp of each group from x = 0


def test_refused_full_plan_falls_back_to_the_core_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    import cambc

    world = lane_world()
    real_submit = type(cambc.draft_memory).submit
    calls: list[int] = []

    def picky_submit(self, data) -> None:
        calls.append(len(data))
        if len(calls) == 1:
            raise cambc.Error(19, "Draft memory write out of range.")
        real_submit(self, data)

    monkeypatch.setattr(type(cambc.draft_memory), "submit", picky_submit)
    draft.play()
    assert len(calls) == 2 and calls[1] < calls[0]
    plan = map_plan.decode(world.draft_memory)
    assert plan is not None and plan.group_count == 5 and plan.group_kinds is None


# ---- prizes: rich groups as near the enemy as us (draft.prize_groups)


def test_prize_groups_are_rich_quick_groups_in_the_middle() -> None:
    gem, wolf, elk = int(C.GEM_CLUSTER), int(C.WOLF), int(C.ELK)
    kinds = [
        [gem] * 3,       # 0: middle, 3 gem clusters - the richest quick group (00anvil)
        [gem] * 3,       # 1: just as rich, but in our own third
        [elk, gem, gem],  # 2: middle and rich, but an elk: a squad target, not a prize
        [wolf] * 48,     # 3: middle, rich, nothing tougher than a wolf, but far too much health (02the-pack)
        [gem],           # 4: middle, but a small share of the map's gems
        [gem] * 49,      # 5: middle, 00vault's cluster vault (5,880 health)
    ]
    zones = [ZONE_MIDDLE, ZONE_OWN, ZONE_MIDDLE, ZONE_MIDDLE, ZONE_MIDDLE, ZONE_MIDDLE]
    late = [False] * len(kinds)
    assert draft.prize_groups(zones, late, kinds) == {5}  # the vault dwarfs everything else
    rest = [0, 1, 2, 4]  # without the vault and the wolf pack, the three gem clusters stand out
    assert draft.prize_groups([zones[i] for i in rest], [False] * 4, [kinds[i] for i in rest]) == {0}
    assert draft.prize_groups([ZONE_MIDDLE], [False], [kinds[3]]) == set()  # all the gems, but too much health
    assert draft.prize_groups([ZONE_OWN] * 6, late, kinds) == set()  # nothing both teams reach as fast
    assert draft.prize_groups([], [], []) == set()


def test_a_monolith_is_never_a_prize_nor_counted_in_the_share() -> None:
    gem, mono = int(C.GEM_CLUSTER), int(C.MONOLITH)
    kinds = [[gem] * 3, [mono], [gem] * 3]
    zones = [ZONE_MIDDLE, ZONE_MIDDLE, ZONE_MIDDLE]
    assert draft.prize_groups(zones, [False, True, False], kinds) == {0, 2}


def test_openings_go_to_prizes_first_however_far() -> None:
    """00anvil: Mite takes the two gem groups next to the altar by rounds 16 and 25, before nearer groups."""
    gem, gold = int(C.GEM_CLUSTER), int(C.GOLD_CLUSTER)
    farmable = [0, 1, 2, 3, 4, 5, 6]
    late = [False] * 7
    near = [3, 4, 5, 6, 7, 20, 22]
    rich = [1.0, 0.9, 0.8, 0.7, 0.6, 2.0, 1.5]
    kinds = [[gold]] * 5 + [[gem] * 3] * 2
    slots = draft.opening_slots(farmable, late, near, rich, kinds, 3, prizes={5, 6}, healths=[120] * 5 + [360] * 2)
    assert slots[:2] == [5, 6]
    assert slots[2] == 0  # one slot is always left for the rest
    assert draft.opening_slots(farmable, late, near, rich, kinds, 3)[:1] == [0]  # no prizes: nearest richest


def test_a_big_prize_of_clusters_gets_a_party_of_openers() -> None:
    """00vault: 49 gem clusters take ~100 turns alone; the opponents that won there sent four champions."""
    gem, gold = int(C.GEM_CLUSTER), int(C.GOLD_CLUSTER)
    slots = draft.opening_slots([0, 1], [False, False], [15, 3], [3.0, 1.0], [[gem] * 49, [gold]], 5,
                                prizes={0}, healths=[5880, 120])
    assert slots.count(0) == 4 and slots.count(1) == 1


def test_the_plan_marks_prizes_and_opens_on_them() -> None:
    world = World(width=30, height=5, team_size=3)
    for y in range(5):
        world.spawns[0].set(Vec2(0, y))
        world.spawns[1].set(Vec2(29, y))
    world.add_camp_group([(14, 2), (15, 2), (16, 2)], kind=C.GEM_CLUSTER)  # 0: middle, three gem clusters
    world.add_camp_group([(3, 2)], kind=C.WOLF)  # 1: own third
    world.add_camp_group([(26, 2)], kind=C.GEM_CLUSTER)  # 2: enemy third
    world.start_draft()
    plan = drafted_plan(world)
    assert plan.prizes(3) == {0}
    assert [plan.prize(i) for i in range(3)] == [True, False, False]
    assert plan.opening(0) == 0
