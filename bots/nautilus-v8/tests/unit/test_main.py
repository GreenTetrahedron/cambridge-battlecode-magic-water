"""main.main: draft vs gameplay dispatch, and a crashing turn is logged but still ends the turn."""

from __future__ import annotations

from unittest import mock

import main
import pytest

from bot import Bot
from cambc import StopSimulation, Vec2, World


def test_draft_turns_pick_champions() -> None:
    world = World(width=8, height=8, turn_limit=3)
    world.spawns[0].set(Vec2(1, 1))
    with pytest.raises(StopSimulation):
        main.main()
    assert len(world.draft_picks[0]) == 3
    assert world.turns_ended == 3


def test_gameplay_turns_call_play_turn() -> None:
    world = World(width=8, height=8, turn_limit=2)
    world.act_as(world.add_ally((2, 2)))
    with mock.patch.object(Bot, "play_turn", autospec=True) as spy, pytest.raises(StopSimulation):
        main.main()
    assert spy.call_count == 2


def test_errors_are_printed_and_the_turn_still_ends(capsys: pytest.CaptureFixture[str]) -> None:
    world = World(width=8, height=8, turn_limit=2)
    world.act_as(world.add_ally((2, 2)))
    with (
        mock.patch.object(Bot, "play_turn", autospec=True, side_effect=RuntimeError("boom")),
        pytest.raises(StopSimulation),
    ):
        main.main()
    out = capsys.readouterr().out
    assert [line for line in out.splitlines() if line.startswith("bot error")] == ["bot error: boom", "bot error: boom"]
    assert out.count("Traceback (most recent call last):") == 2  # each error says where it happened
    assert "RuntimeError: boom" in out
    assert world.turns_ended == 2
