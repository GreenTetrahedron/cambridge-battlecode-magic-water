"""Fake ``cambc.draft``."""

from __future__ import annotations

from cambc._fake import ChampionDraft, Error, current_world


def team_size() -> int:
    return current_world().team_size


def current_draft(team: int) -> list[ChampionDraft]:
    return [ChampionDraft(pick) for pick in current_world().draft_picks[team]]


def pick(champion: int) -> None:
    # GameRules.md "Selection rules": only our own team's picks are excluded; the opponent
    # may hold the same champion. Ids 0..11 (RYTH..HEART_OF_RUIN) are all released.
    world = current_world()
    if champion in world.draft_picks[0] or not 0 <= champion <= 11:
        raise Error(14, "Champion unavailable.")
    if len(world.draft_picks[0]) >= world.team_size:
        raise Error(15, "Invalid draft round.")
    world.draft_picks[0].append(int(champion))
