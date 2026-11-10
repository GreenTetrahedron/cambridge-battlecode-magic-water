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


# ---- optional extras: spawn walks and camp types per group (saves the champions' first turn)

WALKS = [3, 12, 40, map_plan.UNREACHED]
KINDS = [[1], [0, 0], [2], [4, 3]]
SORTED = [(1,), (0, 0), (2,), (3, 4)]  # what champions read back: sorted tuples


def test_extras_round_trip() -> None:
    plan = map_plan.decode(sample(walks=WALKS, kinds=KINDS))
    assert plan is not None
    assert plan.spawn_walks == WALKS
    assert plan.group_kinds == SORTED
    assert plan.zone(1) == ZONE_MIDDLE  # the core plan is untouched


def test_without_extras_the_fields_are_none() -> None:
    plan = map_plan.decode(sample())
    assert plan is not None and plan.spawn_walks is None and plan.group_kinds is None


def test_extras_need_every_group() -> None:
    assert map_plan.decode(sample(walks=WALKS[:2], kinds=KINDS)).spawn_walks is None  # type: ignore[union-attr]
    assert map_plan.decode(sample(walks=WALKS, kinds=None)).group_kinds is None  # type: ignore[union-attr]


def test_unreadable_or_unknown_camp_types_read_back_as_none() -> None:
    plan = map_plan.decode(sample(walks=WALKS, kinds=[[None], [9], [2], [0]]))
    assert plan is not None and plan.group_kinds == [(NONE,), (NONE,), (2,), (0,)]


def test_walks_are_clamped_to_two_bytes() -> None:
    plan = map_plan.decode(sample(walks=[-5, 70000, 1, 2], kinds=KINDS))
    assert plan is not None and plan.spawn_walks == [0, map_plan.UNREACHED, 1, 2]


def test_damaged_extras_are_ignored_but_the_core_plan_still_reads() -> None:
    good = sample(walks=WALKS, kinds=KINDS)
    core = len(sample())
    damaged = [
        good[:-1],                                      # cut short
        good + b"\x01",                                 # unexpected trailing byte
        good[:core] + b"\x00" + good[core + 1 :],       # wrong tag
        good[:core + 1] + b"\x00\x01" + good[core + 3 :],  # wrong length
    ]
    for data in damaged:
        plan = map_plan.decode(data)
        assert plan is not None and plan.group_count == 4
        assert plan.spawn_walks is None and plan.group_kinds is None


def test_extras_that_would_overflow_draft_memory_are_dropped() -> None:
    count = map_plan.MAX_GROUPS
    data = sample(groups=[0] * count, walks=[5] * count, kinds=[[0, 0, 0]] * count)
    assert len(data) <= map_plan.DRAFT_MEMORY_SIZE
    plan = map_plan.decode(data)
    assert plan is not None and plan.group_count == count  # core plan kept
    assert plan.group_kinds is None and plan.spawn_walks is None  # extras dropped, not cut in half


def test_extras_fill_draft_memory_exactly_when_they_fit() -> None:
    # 22 core bytes + 100 groups + 3 header + 200 walk bytes + 100 * (1 + n) kind bytes
    count, size = 100, 5
    data = sample(groups=[0] * count, walks=[1] * count, kinds=[[0] * size] * count)
    assert len(data) == 22 + count + 3 + 2 * count + count * (1 + size) <= map_plan.DRAFT_MEMORY_SIZE
    assert map_plan.decode(data).group_kinds is not None  # type: ignore[union-attr]


def test_zero_padding_after_the_extras_is_fine() -> None:
    # The engine hands champions the full 1,024 bytes, zero-padded [measured].
    data = sample(walks=WALKS, kinds=KINDS)
    plan = map_plan.decode(data + bytes(map_plan.DRAFT_MEMORY_SIZE - len(data)))
    assert plan is not None and plan.group_kinds == SORTED and plan.spawn_walks == WALKS


def test_zones_and_late_in_one_pass_match_the_per_group_reads() -> None:
    plan = map_plan.decode(sample())
    assert plan is not None
    zones, late = plan.zones_and_late(6)  # two more than the plan has: unknown groups
    assert zones == [plan.zone(i) for i in range(6)]
    assert late == [plan.late_only(i) for i in range(6)]


def test_the_prize_bit_round_trips_without_touching_the_rest() -> None:
    packed = [map_plan.pack_group(ZONE_MIDDLE, 5, False, prize=True), map_plan.pack_group(ZONE_MIDDLE, 5, True)]
    plan = map_plan.decode(map_plan.encode(3, 0, None, None, [], [], [], packed))
    assert plan is not None
    assert plan.prizes(4) == {0}  # groups past the plan's count are never prizes
    assert [plan.prize(i) for i in range(2)] == [True, False]
    assert [plan.zone(i) for i in range(2)] == [ZONE_MIDDLE, ZONE_MIDDLE]
    assert [plan.tier(i) for i in range(2)] == [5, 5]
    assert [plan.late_only(i) for i in range(2)] == [False, True]
