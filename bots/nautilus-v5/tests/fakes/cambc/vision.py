"""Fake ``cambc.vision``: what the acting champion can currently see.

[measured] these return fresh boards each call and include our own champion.
"""

from __future__ import annotations

from cambc._fake import Bitboard, Camp, Champion, Error, Vec2, current_world


def visible_tiles() -> Bitboard:
    return current_world().visible_tiles()


def in_vision(position: Vec2) -> bool:
    return current_world().visible_tiles().is_set(position)


def champion_tiles(team: int | None = None) -> Bitboard:
    return Bitboard.from_positions(c.pos for c in current_world().visible_champions(team))


def champions(team: int | None = None) -> list[Champion]:
    return current_world().visible_champions(team)


def camp_tiles() -> Bitboard:
    return Bitboard.from_positions(c.pos for c in current_world().visible_camps())


def awake_camp_tiles() -> Bitboard:
    return Bitboard.from_positions(c.pos for c in current_world().visible_camps() if c.awake)


def camps() -> list[Camp]:
    return current_world().visible_camps()


def teleport_tiles() -> Bitboard:
    return current_world().teleports.copy()


def altar_lock_tiles(team: int | None = None) -> Bitboard:
    """Visible altar locks (teams are relative to the acting champion: ALLY is ours)."""
    world = current_world()
    vis = world.visible_tiles()
    mine = world.me_champion().team_value
    relative = {altar: (0 if lock[0] == mine else 1) for altar, lock in world.altar_locks.items()}
    return Bitboard.from_positions(a for a, t in relative.items() if vis.is_set(a) and (team is None or t == team))


def has_altar_lock(position: Vec2) -> bool:
    return altar_lock_tiles().is_set(position)


def has_champion(position: Vec2) -> bool:
    return champion_tiles().is_set(position)


def has_camp(position: Vec2) -> bool:
    return camp_tiles().is_set(position)


def champion_at(position: Vec2) -> Champion:
    for c in current_world().visible_champions():
        if c.pos == position:
            return c
    raise Error(98, "No visible champion there.")


def camp_at(position: Vec2) -> Camp:
    for c in current_world().visible_camps():
        if c.pos == position:
            return c
    raise Error(98, "No visible camp there.")


def camp_groups() -> list:
    vis = current_world().visible_tiles()
    return [g for g in current_world().groups if any(vis.is_set(c.spawn) for c in g)]
