"""draft.play: Mite's fixed pick list per team size, with map variants (mite-analysis.md section 1)."""

from __future__ import annotations

import pytest

import draft
from cambc import CampType, ChampionDraft, Vec2, World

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


def test_draft_memory_holds_the_plan() -> None:
    world = draft_world(4)
    mixed_map(world)
    draft.play()
    assert list(world.draft_memory) == [int(p) for p in draft.STANDARD[4]]
    assert len(world.draft_memory) <= 1024


def test_empty_map_still_drafts_a_full_unique_team() -> None:
    world = draft_world(5)
    picks = run_draft(world)
    assert len(set(picks)) == 5
