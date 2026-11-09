"""randomness.below: a seeded LCG (WASI randomness is always zero in real matches).

The autouse fixture in conftest.py resets ``randomness._state`` around every test.
"""

from __future__ import annotations

import pytest

import randomness
from cambc import Vec2, World


def make_world(spawn=(1, 1), me_at=(2, 2), draft: bool = False) -> World:
    world = World(width=12, height=12)
    world.spawns[0].set(Vec2(*spawn))
    if not draft:
        world.act_as(world.add_ally(me_at))
    return world


def sequence(n: int = 20, limit: int = 1000) -> list[int]:
    return [randomness.below(limit) for _ in range(n)]


def fresh_sequence(**kw) -> list[int]:
    randomness._state = None
    make_world(**kw)
    return sequence()


def test_same_world_gives_the_same_sequence() -> None:
    assert fresh_sequence() == fresh_sequence()


@pytest.mark.parametrize("limit", [1, 2, 3, 7, 11, 1000, 2**40])
def test_values_are_in_range(limit: int) -> None:
    make_world()
    values = [randomness.below(limit) for _ in range(300)]
    assert all(0 <= v < limit for v in values)


def test_limit_one_is_always_zero() -> None:
    make_world()
    assert {randomness.below(1) for _ in range(50)} == {0}


def test_sequence_is_not_constant() -> None:
    make_world()
    assert len(set(sequence(50, 1000))) > 30


def test_different_champion_starts_give_different_sequences() -> None:
    a = fresh_sequence(me_at=(2, 2))
    b = fresh_sequence(me_at=(3, 2))
    c = fresh_sequence(me_at=(2, 3))
    assert a != b and a != c and b != c


def test_different_spawns_give_different_draft_sequences() -> None:
    assert fresh_sequence(spawn=(1, 1), draft=True) != fresh_sequence(spawn=(9, 9), draft=True)


def test_draft_seed_ignores_champions() -> None:
    """During the draft there is no ``me``; the seed must come from the spawn alone."""
    assert fresh_sequence(draft=True) == fresh_sequence(draft=True)


def test_seed_is_computed_once_so_moving_later_does_not_reseed() -> None:
    expected = fresh_sequence(me_at=(2, 2))

    randomness._state = None
    world = make_world(me_at=(2, 2))
    got = [randomness.below(1000)]
    world.me_champion().pos = Vec2(5, 5)
    got += sequence(19)
    assert got == expected


def test_small_limits_hit_every_value() -> None:
    make_world()
    assert {randomness.below(6) for _ in range(200)} == set(range(6))
