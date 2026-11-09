"""Split farming: which camp group each champion takes (mite-analysis.md sections 3 and 10).

Every champion picks its own group by score and claims it in shared memory, so two champions don't
farm (and split) the same camp. Own third first, the middle more as the game goes on, never the enemy
third; monoliths only late and when ahead.

Shared memory: byte ``rank`` (0-5, our position among allied champion ids) holds the claimed group
index + 1, or 0 for no claim.
"""

from typing import Optional

import cambc
import map_plan

C = cambc.CampType
Team = cambc.Team

# Camp table from GameRules.md: health, gems, gold.
CAMP_REWARDS = {
    C.WOLF: (1350, 4, 40),
    C.ELK: (2400, 15, 90),
    C.GOLEM: (5000, 36, 160),
    C.GEM_CLUSTER: (120, 7, 0),
    C.GOLD_CLUSTER: (120, 0, 20),
    C.MONOLITH: (20000, 200, 300),
}
UNKNOWN_CAMP = (1350, 4, 40)  # a camp we can't read the type of is scored like a wolf
# Camp strength (damage per turn) from GameRules.md; clusters don't fight back.
CAMP_STRENGTH = {C.WOLF: 20, C.ELK: 60, C.GOLEM: 120, C.GEM_CLUSTER: 0, C.GOLD_CLUSTER: 0, C.MONOLITH: 200}
UNKNOWN_STRENGTH = 20
SAFE_HEALTH_SHARE = 0.6  # skip groups that would cost more than this share of our current health to clear
GOLD_PER_GEM = 5  # gold is worth this much less than a gem when scoring a camp
UNREACHED = 65535  # DistanceField value for tiles a search did not reach

MIDDLE_START_WEIGHT = 0.5  # the middle third counts half at round 0...
FULL_PUSH_ROUND = 800  # ...rising to full weight by this round (section 3.2)
MONOLITH_ROUND = 800  # monoliths only from here, and only when ahead (section 3.3)
SPELL_COOLDOWN = 8  # turns between casts of a damage spell
SPELL_FOCUS_MULTIPLIER = 2  # a typical camp-damage spell deals 2x focus

CLAIM_BYTES = 6  # shared-memory bytes 0-5: one claim per champion body (Cassi and Issac are two)


def group_reward(kinds: list) -> tuple[int, float]:
    """Total health and value (gems + gold / GOLD_PER_GEM) of a group with these camp types."""
    health, value = 0, 0.0
    for kind in kinds:
        camp_health, gems, gold = CAMP_REWARDS.get(kind, UNKNOWN_CAMP)
        health += camp_health
        value += gems + gold / GOLD_PER_GEM
    return health, value


def damage_taken(kinds: list, damage: float) -> float:
    """Damage a group deals us while we clear it alone, killing the weakest camp first."""
    camps = sorted((CAMP_REWARDS.get(kind, UNKNOWN_CAMP)[0], CAMP_STRENGTH.get(kind, UNKNOWN_STRENGTH))
                   for kind in kinds)
    elapsed, taken = 0.0, 0.0
    for health, strength in camps:
        elapsed += health / damage
        taken += strength * elapsed  # this camp hits us every turn until it dies
    return taken


def zone_weight(zone: int, round_number: int) -> float:
    """How much a group in ``zone`` counts: own 1, middle rising from 0.5 to 1, enemy and unreachable 0."""
    if zone == map_plan.ZONE_OWN:
        return 1.0
    if zone == map_plan.ZONE_MIDDLE:
        progress = min(1.0, max(0, round_number) / FULL_PUSH_ROUND)
        return MIDDLE_START_WEIGHT + (1 - MIDDLE_START_WEIGHT) * progress
    return 0.0


def damage_per_turn(strength: float, focus: float) -> float:
    """Rough damage we deal to a camp each turn: a basic attack plus a spell every few turns."""
    return max(1.0, strength + SPELL_FOCUS_MULTIPLIER * focus / SPELL_COOLDOWN)


def score_group(value: float, weight: float, walk: int, clear_turns: float, wait: int) -> float:
    """Value per turn spent getting it: weight x value / (walk + clear + wait)."""
    return weight * value / (walk + clear_turns + wait + 1)


def score_groups(
    rewards: list[tuple[int, float]],
    walks: list[int],
    zones: list[int],
    late_only: list[bool],
    respawn_at: dict[int, int],
    excluded: set[int],
    now: int,
    damage: float,
    ahead: bool,
    dangers: Optional[list[float]] = None,
    health_left: float = float("inf"),
) -> dict[int, float]:
    """Score every group we may farm; groups we must not (or can't survive) are left out.

    ``dangers``: damage each group would deal us while we clear it (see damage_taken).
    """
    monoliths_allowed = now >= MONOLITH_ROUND and ahead
    scores: dict[int, float] = {}
    for i, (health, value) in enumerate(rewards):
        walk = walks[i]
        if i in excluded or walk >= UNREACHED or (late_only[i] and not monoliths_allowed):
            continue
        if dangers is not None and dangers[i] > SAFE_HEALTH_SHARE * health_left:
            continue
        weight = zone_weight(zones[i], now)
        if weight <= 0:
            continue
        wait = max(0, respawn_at.get(i, 0) - now - walk)
        scores[i] = score_group(value, weight, walk, health / damage, wait)
    return scores


# ---- claims in shared memory


def ally_rank(champion: cambc.Champion) -> Optional[int]:
    """Our claim byte: position of our id among allied champions, or None past the last byte."""
    ids = sorted(int(ally) for ally in cambc.champions(Team.ALLY))
    rank = ids.index(int(champion)) if int(champion) in ids else None
    return rank if rank is not None and rank < CLAIM_BYTES else None


def other_claims(champion: cambc.Champion) -> dict[int, int]:
    """Groups claimed by other living allies: group index -> lowest claiming rank."""
    memory = cambc.shared_memory
    claims: dict[int, int] = {}
    allies = sorted(cambc.champions(Team.ALLY), key=int)
    for rank, ally in enumerate(allies[:CLAIM_BYTES]):
        if int(ally) == int(champion) or not ally.is_alive():
            continue
        value = memory[rank]
        if value:
            claims.setdefault(value - 1, rank)
    return claims


def write_claim(rank: Optional[int], group: Optional[int]) -> None:
    """Claim ``group`` (None clears our claim)."""
    if rank is None:
        return
    value = 0 if group is None or group >= 255 else group + 1
    if cambc.shared_memory[rank] != value:
        cambc.shared_memory[rank] = value
