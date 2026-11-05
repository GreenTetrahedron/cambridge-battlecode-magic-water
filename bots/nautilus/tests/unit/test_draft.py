"""draft.play: pick a released champion our team does not have yet, and write draft memory."""

from __future__ import annotations

import pytest

import draft
import randomness
from cambc import Vec2, World

RELEASED = set(range(11))  # ChampionDraft 0..10; 11 (HEART_OF_RUIN) is not released


def draft_world(spawn=(2, 3)) -> World:
    world = World(width=10, height=10)
    world.spawns[0].set(Vec2(*spawn))
    world.start_draft()
    return world


def test_picks_one_released_champion_and_submits_memory() -> None:
    world = draft_world()
    draft.play()
    assert len(world.draft_picks[0]) == 1
    assert world.draft_picks[0][0] in RELEASED
    assert world.draft_memory == b"hello world"
    assert len(world.draft_memory) <= 1024


@pytest.mark.parametrize("already", [[0], [3, 7], list(range(10)), [10, 0, 5, 2]])
def test_never_repicks_our_own_champions(already: list[int]) -> None:
    world = draft_world()
    world.draft_picks[0] = list(already)
    draft.play()
    new = world.draft_picks[0][-1]
    assert new not in already and new in RELEASED


def test_last_remaining_champion_is_picked() -> None:
    world = draft_world()
    world.draft_picks[0] = [p for p in RELEASED if p != 6]
    draft.play()
    assert world.draft_picks[0][-1] == 6


def test_opponent_picks_do_not_restrict_us() -> None:
    """GameRules: you may select the same champion as your opponent."""
    world = draft_world()
    world.draft_picks[1] = sorted(RELEASED)
    draft.play()
    assert world.draft_picks[0][0] in RELEASED


def test_full_roster_of_five_is_unique() -> None:
    world = draft_world()
    for _ in range(5):
        draft.play()
    assert len(set(world.draft_picks[0])) == 5


def test_draft_is_deterministic_per_spawn() -> None:
    picks = []
    for _ in range(2):
        randomness._state = None
        world = draft_world(spawn=(4, 4))
        for _ in range(3):
            draft.play()
        picks.append(world.draft_picks[0])
    assert picks[0] == picks[1]
