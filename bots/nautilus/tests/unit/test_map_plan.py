"""map_plan: packing and reading the draft-memory plan (mite-analysis.md section 11)."""

from __future__ import annotations

import map_plan
from cambc import ChampionDraft, ChampionType, Vec2, World
from map_plan import NONE, ZONE_ENEMY, ZONE_MIDDLE, ZONE_OWN, ZONE_UNREACHABLE

D = ChampionDraft


def sample(**overrides: object) -> bytes:
    args: dict = {
        "team_size": 5,
        "map_type": map_plan.MAP_CLUSTER_RICH,
        "home": (4, 7),
        "backup": None,
        "openings": [3, 1, 0],
        "emblems": [map_plan.PROSPECTOR] * 5,
        "picks": [int(D.VESPER_VALE), int(D.CASSI_AND_ISSAC), int(D.MARCELLA)],
        "groups": [
            map_plan.pack_group(ZONE_OWN, 7, False),
            map_plan.pack_group(ZONE_MIDDLE, 3, True),
            map_plan.pack_group(ZONE_ENEMY, 0, False),
            map_plan.pack_group(ZONE_UNREACHABLE, 0, False),
        ],
    }
    args.update(overrides)
    return map_plan.encode(**args)


def test_round_trip() -> None:
    plan = map_plan.decode(sample())
    assert plan is not None
    assert (plan.team_size, plan.map_type) == (5, map_plan.MAP_CLUSTER_RICH)
    assert plan.home_altar == Vec2(4, 7) and plan.backup_altar is None
    assert plan.group_count == 4
    assert [plan.zone(i) for i in range(4)] == [ZONE_OWN, ZONE_MIDDLE, ZONE_ENEMY, ZONE_UNREACHABLE]
    assert [plan.tier(i) for i in range(4)] == [7, 3, 0, 0]
    assert [plan.late_only(i) for i in range(4)] == [False, True, False, False]
    assert [plan.opening(slot) for slot in range(5)] == [3, 1, 0, None, None]
    assert plan.picks == [D.VESPER_VALE, D.CASSI_AND_ISSAC, D.MARCELLA]


def test_layout_offsets_match_section_11() -> None:
    data = sample()
    assert data[0] == map_plan.VERSION
    assert data[1] == 5 | map_plan.MAP_CLUSTER_RICH << 3
    assert list(data[2:6]) == [4, 7, NONE, NONE]
    assert list(data[6:11]) == [3, 1, 0, NONE, NONE]
    assert data[21] == 4 and len(data) == 22 + 4


def test_unknown_group_reads_as_unreachable() -> None:
    plan = map_plan.decode(sample())
    assert plan is not None
    assert plan.zone(99) == ZONE_UNREACHABLE and plan.tier(-1) == 0 and not plan.late_only(4)


def test_cassi_and_issac_share_a_slot() -> None:
    plan = map_plan.decode(sample())
    assert plan is not None
    assert plan.slot_for(ChampionType.CASSI) == plan.slot_for(ChampionType.ISSAC) == 1
    assert plan.slot_for(ChampionType.MARCELLA) == 2
    assert plan.slot_for(ChampionType.HEART_OF_RUIN) is None


def test_every_champion_type_maps_to_its_draft_pick() -> None:
    for kind in ChampionType:
        expected = "CASSI_AND_ISSAC" if kind.name in ("CASSI", "ISSAC") else kind.name
        assert D(map_plan.draft_pick_for(kind)).name == expected


def test_first_shard_uses_the_champions_main_stat() -> None:
    plan = map_plan.decode(sample())
    assert plan is not None
    assert plan.first_shard_name(0) == "PROSPECTOR_SHARD_OF_STRENGTH"  # Vesper Vale
    assert plan.first_shard_name(1) == "PROSPECTOR_SHARD_OF_HEALTH"  # Cassi & Issac
    assert plan.first_shard_name(2) == "PROSPECTOR_SHARD_OF_FOCUS"  # Marcella
    assert plan.first_shard_name(3) is None  # nobody in that slot yet
    assert plan.first_shard_name(None) is None


def test_bad_data_decodes_to_none() -> None:
    assert map_plan.decode(b"") is None
    assert map_plan.decode(b"hello world") is None  # old draft memory
    assert map_plan.decode(sample()[:-1]) is None  # truncated group list
    assert map_plan.decode(bytes([map_plan.VERSION + 1]) + sample()[1:]) is None


def test_biggest_plan_fits_in_draft_memory() -> None:
    data = sample(groups=[0] * 400)
    assert len(data) <= 1024
    plan = map_plan.decode(data)
    assert plan is not None and plan.group_count == map_plan.MAX_GROUPS


def test_load_reads_draft_memory_once() -> None:
    world = World(width=10, height=10)
    world.draft_memory = sample()
    plan = map_plan.load()
    assert plan is not None and plan.team_size == 5
    world.draft_memory = b""
    assert map_plan.load() is plan


def test_load_without_a_plan_is_none() -> None:
    World(width=10, height=10)
    assert map_plan.load() is None
