"""Test-only fake of the ``cambc`` SDK. See ``_fake.py`` for the rules it copies.

Tests put ``tests/fakes`` first on ``sys.path`` so ``import cambc`` in the bot
resolves here. Never ship this: it lives outside ``src/`` so ``cambc submit``
cannot pick it up.
"""

from cambc import draft, game_map, vision
from cambc._fake import (
    Ability,
    AbilityAoeDamage,
    AbilityAttackReset,
    AbilityCc,
    AbilityDamage,
    AbilityDash,
    AbilityHeal,
    AbilityShield,
    Bitboard,
    Camp,
    CampType,
    Champion,
    ChampionDraft,
    ChampionStats,
    ChampionType,
    Consumable,
    ConsumableType,
    DistanceField,
    DraftMemoryBuffer,
    Error,
    ItemType,
    SharedMemoryBuffer,
    StopSimulation,
    Team,
    Unit,
    Vec2,
    World,
    champions,
    current_world,
    draft_memory,
    end_turn,
    fuel_remaining,
    global_submitted_gems,
    is_draft,
    me,
    resign,
    round_number,
    shared_memory,
)

__all__ = [
    "Ability", "AbilityAoeDamage", "AbilityAttackReset", "AbilityCc", "AbilityDamage", "AbilityDash", "AbilityHeal", "AbilityShield",
    "Bitboard", "Camp", "CampType", "Champion", "ChampionDraft", "ChampionStats", "ChampionType", "Consumable", "ConsumableType",
    "DistanceField",
    "DraftMemoryBuffer", "Error",
    "ItemType", "SharedMemoryBuffer", "StopSimulation", "Team", "Unit", "Vec2", "World", "champions",
    "current_world", "draft", "draft_memory", "end_turn", "fuel_remaining", "game_map",
    "global_submitted_gems", "is_draft", "me", "resign", "round_number", "shared_memory", "vision",
]
