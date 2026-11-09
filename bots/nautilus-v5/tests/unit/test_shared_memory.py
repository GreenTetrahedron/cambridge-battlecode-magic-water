"""Shared-memory protocol: one camp claim per champion body (farming.ally_rank / write_claim / other_claims)."""

from __future__ import annotations

import cambc
import farming
from cambc import World


def team(world: World, size: int) -> list[cambc.Champion]:
    return [world.add_ally((i, 0)) for i in range(size)]


def test_claim_bytes_fit_in_shared_memory() -> None:
    assert len(cambc.shared_memory) >= farming.CLAIM_BYTES


def test_rank_is_position_among_ally_ids(world: World) -> None:
    allies = team(world, 4)
    world.add_enemy((5, 5))
    world.act_as(allies[2])
    assert [farming.ally_rank(ally) for ally in allies] == [0, 1, 2, 3]


def test_rank_counts_dead_allies_so_bytes_never_shift(world: World) -> None:
    allies = team(world, 3)
    allies[0].alive = False
    world.act_as(allies[2])
    assert farming.ally_rank(allies[2]) == 2


def test_a_seventh_body_has_no_claim_byte(world: World) -> None:
    allies = team(world, 7)
    world.act_as(allies[6])
    assert farming.ally_rank(allies[6]) is None
    farming.write_claim(None, 3)  # no byte: nothing written, no crash
    assert list(world.shared) == [0] * 8


def test_claim_is_group_plus_one_and_none_clears_it(world: World) -> None:
    world.act_as(team(world, 2)[1])
    farming.write_claim(1, 0)
    assert world.shared[1] == 1
    farming.write_claim(1, 41)
    assert world.shared[1] == 42
    farming.write_claim(1, None)
    assert list(world.shared) == [0] * 8


def test_group_index_too_big_for_a_byte_is_not_claimed(world: World) -> None:
    world.act_as(team(world, 1)[0])
    farming.write_claim(0, 255)
    assert world.shared[0] == 0


def test_other_claims_skip_ourselves_and_dead_allies(world: World) -> None:
    allies = team(world, 4)
    world.act_as(allies[0])
    world.shared[0:4] = bytes([5, 3, 3, 8])  # ours, two on group 2, a dead ally on group 7
    allies[3].alive = False
    assert farming.other_claims(allies[0]) == {2: [1, 2]}  # every claimer, lowest rank first


def test_no_claims_when_memory_is_empty(world: World) -> None:
    allies = team(world, 3)
    world.act_as(allies[1])
    assert farming.other_claims(allies[1]) == {}
