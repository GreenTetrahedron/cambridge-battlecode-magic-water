"""Fake ``cambc.game_map``. Terrain getters return cached boards, like the engine."""

from __future__ import annotations

from typing import Union

from cambc._fake import (
    Bitboard,
    Camp,
    CampGroup,
    CampGroupAlive,
    CampGroupRespawning,
    CampGroupRewardAvailable,
    Error,
    Team,
    Vec2,
    current_world,
)

CampGroupState = Union[CampGroupAlive, CampGroupRewardAvailable, CampGroupRespawning]

__all__ = [
    "CampGroup",
    "CampGroupAlive",
    "CampGroupRespawning",
    "CampGroupRewardAvailable",
    "CampGroupState",
    "altars",
    "bushes",
    "camp",
    "camp_groups",
    "height",
    "holes",
    "is_in_bounds",
    "spawn_region",
    "walls",
    "width",
]


def width() -> int:
    return current_world().width


def height() -> int:
    return current_world().height


def is_in_bounds(position: Vec2) -> bool:
    return current_world().in_bounds(position)


def walls() -> Bitboard:
    return current_world().walls


def holes() -> Bitboard:
    return current_world().holes


def bushes() -> Bitboard:
    return current_world().bushes


def altars() -> Bitboard:
    return current_world().altars


def spawn_region(team: int) -> Bitboard:
    if team == Team.ALLY:
        return current_world().spawns[0]
    if team == Team.ENEMY:
        return current_world().spawns[1]
    raise ValueError("invalid team")


def camp_groups() -> tuple[CampGroup, ...]:
    return tuple(current_world().groups)


def camp(position: Vec2) -> Camp:
    for c in current_world().camps():
        if c.spawn == position:
            return c
    raise Error(98, "No camp at that position.")
