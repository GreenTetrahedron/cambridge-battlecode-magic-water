"""Fake ``cambc.draft``."""

from __future__ import annotations

from cambc._fake import Error, current_world


def current_draft(team: int) -> list[int]:
    return list(current_world().draft_picks[team])


def pick(champion: int) -> None:
    # GameRules.md "Selection rules": only our own team's picks are excluded; the opponent
    # may hold the same champion. Ids 0..10 are released (11 = HEART_OF_RUIN is not).
    world = current_world()
    if champion in world.draft_picks[0] or not 0 <= champion < 11:
        raise Error(14, "Champion unavailable.")
    world.draft_picks[0].append(champion)
