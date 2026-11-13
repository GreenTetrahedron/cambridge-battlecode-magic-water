"""Which camp group each champion takes (mite-analysis.md sections 3 and 10, mite-attack-farming-analysis.md 2-4).

Every champion picks its own group by score and claims it in shared memory. Own third first, the middle more as
the game goes on, never the enemy third; monoliths only late and when ahead, unless they hold every gem we can
reach (monolith_jackpots).

Squads (mite-attack-farming-analysis.md section 2): Mite fights anything that hits back in pairs and trios (67% of
its elk attack turns have a second champion on the group) and farms clusters alone. So a group with a monster may be
claimed by a squad (see squad_size), and once it dies one champion captures it alone, the first in CAPTURE_ORDER
(section 3: Marcella and Vesper Vale, whose passives multiply the reward); the others walk on to their next group.

Shared memory: byte ``rank`` (0-5, our position among allied champion ids) holds the claimed group
index + 1, or 0 for no claim.
"""

from typing import TYPE_CHECKING, Optional

import cambc
import map_plan

if TYPE_CHECKING:  # never imported in the sandbox
    from collections.abc import Iterable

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
# (health, strength) keyed by plain int camp type: hashing a CampType enum costs far more fuel in the sandbox.
# CampType keys still find these (an IntEnum hashes like its int).
HEALTH_AND_STRENGTH = {int(kind): (CAMP_REWARDS[kind][0], CAMP_STRENGTH[kind]) for kind in CAMP_REWARDS}
UNKNOWN_HEALTH_AND_STRENGTH = (UNKNOWN_CAMP[0], UNKNOWN_STRENGTH)
# Tough camps over several trips (mite-analysis.md 3.3: Mite takes elk and golem groups solo). Camps don't heal
# between our visits (GameRules: only a captured group respawns at full health), so a champion can clear until it
# has to recall, heal, and come back to finish.
RECALL_SHARE = 0.45  # we go home at this share of max health (bot.RECALL_HEALTH_FRACTION)
MAX_TRIPS = 3  # never plan more trips than this for one group
MAX_PARTY = 3  # a group too tough to clear alone: at most this many champions team up on it
PARTY_JOIN_BONUS = 1.5  # a party group a teammate already claimed counts this much more (don't each start one)
RECALL_TURNS = 5  # a recall channel
GOLD_PER_GEM = 5  # gold is worth this much less than a gem when scoring a camp
UNREACHED = 65535  # DistanceField value for tiles a search did not reach

MIDDLE_START_WEIGHT = 1.0  # the middle third counts as much as our own (Mite: 56-61% of captures are in the middle)
FULL_PUSH_ROUND = 600  # ...rising to full weight by this round (section 3.2)
MONOLITH_ROUND = 800  # monoliths only from here, and only when ahead (section 3.3)
SPELL_COOLDOWN = 8  # turns between casts of an ability (every ability has an 8-turn cooldown)
# Prize groups (draft.prize_groups: rich and as near the enemy as us). A gem we take there is also one the enemy
# doesn't, so it counts PRIZE_WEIGHT times; a big one gets enough champions to clear it fast (prize_party).
PRIZE_WEIGHT = 2.0
PRIZE_CLEAR_TURNS = 20  # a prize gets enough champions to clear it in about this many turns...
PRIZE_MAX_PARTY = 4  # ...up to this many (00vault: 49 gem clusters, ~100 turns alone)
GATE_WEIGHT = 3.0  # a group walling in our only altar tiles counts this much more: every bag waits on it
# Herds (v7): a group in our own or the middle third that holds at least JACKPOT_SHARE of the gems per round we can
# reach (monoliths left out) and that no party of MAX_PARTY can clear. On 00stampede one herd (six elk, ten gem
# clusters, 160 gems) is every gem on the map: v6 farmed gold all game (0-354 gems in three platform losses) while
# opponents took the herd with their whole team from round 711-864, four to six times a game; the same on
# 00pilgrimage and 01starvation. Like an altar gate (bot.find_altar_gates), a herd is a target for the whole team
# from HERD_ROUND, as long as its camps together hit for no more than HERD_MAX_STRENGTH (nobody takes the four
# golems of 00great-wall or 02tangle). Tried and dropped: counting every 30% group more (1 + 3 x share) and giving
# it a party as big as its share of the team: no gain over 512 games against v5 and v6, and wild swings on the maps
# it touched (00vault 1092-367 became 12-1126, and 903-1427 became 1207-16).
JACKPOT_SHARE = 0.3
HERD_ROUND = 500
HERD_MAX_STRENGTH = 360
# Monolith herds (v8): when monoliths are the only gems in our own and the middle third (00contest, 03homonoliths:
# everything else is gold clusters), "monoliths only when ahead" can never come true: we can't get ahead without
# them. v7 scored 0 in all eight such platform games (twice 0-0, lost on gold) while opponents took the monoliths
# with their whole team from round 720-870. Those monoliths are herds (Bot.herds: the whole team, rallying out of
# reach first) from MONOLITH_ROUND, ahead or not. Tried and dropped: starting them earlier, like the platform
# opponents (captures from round 720-870). On 00contest and 03homonoliths against v7, v6, v5 and CB (16 games
# each) the start rounds 400 / 500 / 600 / 700 / 800 / 900 won 9 / 11 / 10 / 11 / 13 / 13 (gem margin +6.9k /
# +7.8k / +7.6k / +7.2k / +10.0k / +10.6k): going in before the team has its items doesn't bring the first
# 00contest monolith any sooner (rounds 1,358-1,868 or never from round 400, 994-1,682 from 800).
RESPAWN_ROUNDS = {C.WOLF: 40, C.ELK: 60, C.GOLEM: 80, C.GEM_CLUSTER: 50, C.GOLD_CLUSTER: 50, C.MONOLITH: 150}

CLAIM_BYTES = 6  # shared-memory bytes 0-5: one claim per champion body (Cassi and Issac are two)

CAPTURE_TURNS = 5  # a capture holds the capturer on the group's tiles this long (helpers walk on meanwhile)
MONSTERS = (int(C.WOLF), int(C.ELK), int(C.GOLEM), int(C.MONOLITH))
# Who takes a squad's reward (mite-attack-farming-analysis.md section 3): Marcella earns 2 gold per gem she tributes,
# Vesper Vale 33% more gold; Cassi and Issac die together and lose both bags. Champions not listed come last.
_T = cambc.ChampionType
CAPTURE_ORDER = {
    int(_T.MARCELLA): 0, int(_T.VESPER_VALE): 1, int(_T.VENDETTA): 2, int(_T.HEART_OF_RUIN): 3,
    int(_T.ISSAC): 5, int(_T.CASSI): 6,
}  # fmt: skip
OTHER_CAPTURER = 4  # any other champion: after the four above, before Cassi and Issac


def capture_key(champion_type: int, champion_id: int) -> tuple[int, int]:
    """Sort key for who captures a squad's group: lowest first."""
    return CAPTURE_ORDER.get(int(champion_type), OTHER_CAPTURER), int(champion_id)


def squad_size(mix: "Iterable", party: Optional[int], bodies: int) -> Optional[int]:
    """How many champions may fight a group: at least ``party`` (party_size), and for a group with a monster a pair,
    or a trio when it has more than one lone wolf's worth of fight (Mite: one wolf 38% shared, elk 67%, elk packs,
    golems and monoliths 64-91%). Never more than ``bodies`` - 1 champions, so one is always free to farm, nor less
    than a pair; clusters stay solo."""
    if party is None:
        return None
    monsters = [kind for kind in mix if kind in MONSTERS]
    if not monsters:
        return party
    want = 2 if monsters == [int(C.WOLF)] else 3
    want = min(want, max(2, bodies - 1), MAX_PARTY)
    return max(party, want)


def group_reward(kinds: "Iterable") -> tuple[int, float]:
    """Total health and value (gems + gold / GOLD_PER_GEM) of a group with these camp types."""
    health, value = 0, 0.0
    for kind in kinds:
        camp_health, gems, gold = CAMP_REWARDS.get(kind, UNKNOWN_CAMP)
        health += camp_health
        value += gems + gold / GOLD_PER_GEM
    return health, value


def damage_taken(kinds, damage: float) -> float:
    """Damage a group deals us while we clear it alone: its monsters first, the weakest first, then its clusters
    (which never hit back, so they add nothing; see Bot.camp_key).

    ``kinds``: camp types, or their ints (cheaper); None or an unknown value counts as an unknown camp.
    """
    camps = sorted(HEALTH_AND_STRENGTH.get(kind, UNKNOWN_HEALTH_AND_STRENGTH) for kind in kinds)
    elapsed, taken = 0.0, 0.0
    for health, strength in camps:
        if strength <= 0:
            continue
        elapsed += health / damage
        taken += strength * elapsed  # this camp hits us every turn until it dies
    return taken


def trips_needed(danger: float, health: float, max_health: float) -> int:
    """Trips to clear a group dealing ``danger`` to us: this one until we must recall, then from full health."""
    first = max(0.0, health - RECALL_SHARE * max_health)
    if danger <= first:
        return 1
    per_trip = (1 - RECALL_SHARE) * max_health
    if per_trip <= 0:
        return MAX_TRIPS + 1
    return 1 + int(-(-(danger - first) // per_trip))


def party_size(danger: float, max_health: float) -> Optional[int]:
    """Fewest champions (up to MAX_PARTY) who clear a group within MAX_TRIPS trips each, or None.

    Planned from full health, so the answer stays the same while we fight. With k champions the group dies
    k times sooner and its hits spread over the party (whoever is nearest takes them, and the next one takes
    over when that one recalls), so each takes about danger / k^2.
    """
    for party in range(1, MAX_PARTY + 1):
        if trips_needed(danger / (party * party), max_health, max_health) <= MAX_TRIPS:
            return party
    return None


def gem_rate(mix: "Iterable") -> float:
    """Gems a group with these camp types gives per round if taken on every respawn (0 with a monolith: late only)."""
    gems, respawn = 0, 1
    for kind in mix:
        if kind == C.MONOLITH:
            return 0.0
        gems += CAMP_REWARDS.get(kind, UNKNOWN_CAMP)[1]
        respawn = max(respawn, RESPAWN_ROUNDS.get(kind, 50))
    return gems / respawn


def group_strength(mix: "Iterable") -> int:
    """Damage a group's camps deal together each turn."""
    return sum(CAMP_STRENGTH.get(kind, UNKNOWN_STRENGTH) for kind in mix)


def jackpots(mixes: list, zones: list[int]) -> dict[int, float]:
    """group -> its share of the gems per round in our own and the middle third, for the groups holding at least
    JACKPOT_SHARE of them. Found from camp types and zones only: no map is special-cased."""
    rate_of: dict = {}
    rates: list[float] = []
    for mix, zone in zip(mixes, zones, strict=False):
        if zone not in (map_plan.ZONE_OWN, map_plan.ZONE_MIDDLE):
            rates.append(0.0)
            continue
        if mix not in rate_of:
            rate_of[mix] = gem_rate(mix)
        rates.append(rate_of[mix])
    total: float = sum(rates)
    if total <= 0:
        return {}
    return {i: rate / total for i, rate in enumerate(rates) if rate >= JACKPOT_SHARE * total}


def monolith_jackpots(mixes: list, zones: list[int]) -> set[int]:
    """The groups with a monolith in our own and the middle third, when nothing else there gives gems (no gem rate
    outside monoliths): the only way to score. Empty otherwise. From camp types and zones only."""
    found: set[int] = set()
    monolith: int = int(C.MONOLITH)  # mixes hold plain ints (bot.group_mix)
    for i, (mix, zone) in enumerate(zip(mixes, zones, strict=False)):
        if zone not in (map_plan.ZONE_OWN, map_plan.ZONE_MIDDLE):
            continue
        if monolith in mix:
            found.add(i)
        elif gem_rate(mix) > 0:
            return set()
    return found


def zone_weight(zone: int, round_number: int) -> float:
    """How much a group in ``zone`` counts: own 1, middle rising from 0.5 to 1, enemy and unreachable 0."""
    if zone == map_plan.ZONE_OWN:
        return 1.0
    if zone == map_plan.ZONE_MIDDLE:
        progress = min(1.0, max(0, round_number) / FULL_PUSH_ROUND)
        return MIDDLE_START_WEIGHT + (1 - MIDDLE_START_WEIGHT) * progress
    return 0.0


def prize_party(health: float, damage: float, bodies: int) -> int:
    """Champions for a prize of ``health``: enough to clear it in about PRIZE_CLEAR_TURNS turns at ``damage`` each,
    at most PRIZE_MAX_PARTY and never every body (one stays free to farm)."""
    wanted = int(-(-health // (max(1.0, damage) * PRIZE_CLEAR_TURNS)))
    return max(1, min(wanted, PRIZE_MAX_PARTY, bodies - 1))


def damage_per_turn(strength: float, focus: float, resets: int = 0, focus_multiplier: float = 0.0) -> float:
    """Rough damage we deal to a camp each turn: a basic attack, plus the casts we really make on cooldown.

    ``resets``: attack-reset slots (an extra basic attack every cooldown). ``focus_multiplier``: summed focus
    multipliers of our damaging slots (spells, stuns that hurt, a dash landing), each cast once per cooldown.
    """
    return max(1.0, strength * (1 + resets / SPELL_COOLDOWN) + focus_multiplier * focus / SPELL_COOLDOWN)


def score_group(value: float, weight: float, walk: int, clear_turns: float, wait: int) -> float:
    """Value per turn spent getting it: weight x value / (walk + clear + capture + wait)."""
    return weight * value / (walk + clear_turns + CAPTURE_TURNS + wait + 1)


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
    max_health: float = float("inf"),
    claimed: Optional[dict[int, int]] = None,
    parties: Optional[list[Optional[int]]] = None,
    gates: Optional[set[int]] = None,
    prizes: Optional[set[int]] = None,
    gate_party: int = MAX_PARTY,
) -> dict[int, float]:
    """Score every group we may farm; groups we must not (or can't clear in MAX_TRIPS trips) are left out.

    ``dangers``: damage each group would deal us while we clear it (see damage_taken), already reduced by
    our camp-damage passives. Each extra trip costs a recall and the walk back. A group too tough to clear
    alone needs a party (see party_size): we share its clearing and its reward.
    ``claimed``: how many teammates claim each group; a group is full once that reaches its party size.
    ``parties``: each group's party_size for ``max_health``, if the caller cached them (it costs fuel).
    ``gates``: groups walling in our altar (bot.find_altar_gates). They are scored whatever their zone, toughness
    or monoliths, with a full squad (MAX_PARTY) and GATE_WEIGHT: until one is cleared nobody can bank.
    ``prizes``: rich groups as near the enemy as us (draft.prize_groups); they count PRIZE_WEIGHT times.
    ``gate_party``: champions for a gate no party can clear (the whole team: Mite at the 01boss-battle monoliths).
    """
    # Fuel: this runs over every group on each rescore (40+ on big maps), so the loop avoids function calls
    # (each costs several k fuel in the sandbox); the maths is trips_needed / zone_weight / score_group inlined.
    monoliths_allowed = now >= MONOLITH_ROUND and ahead
    claimed = claimed or {}
    weights = [zone_weight(zone, now) for zone in range(4)]  # map_plan zones are 0-3
    first = max(0.0, health_left - RECALL_SHARE * max_health)  # damage we can take before our first recall
    scores: dict[int, float] = {}
    gates = gates or set()
    prizes = prizes or set()
    for i, (health, value) in enumerate(rewards):
        walk = walks[i]
        gate = i in gates
        if walk >= UNREACHED or i in excluded or (late_only[i] and not monoliths_allowed and not gate):
            continue
        weight = GATE_WEIGHT * max(1.0, weights[zones[i]]) if gate else weights[zones[i]]
        if weight <= 0:
            continue
        if i in prizes:
            weight *= PRIZE_WEIGHT
        if dangers is None:
            party, trips = 1, 1
        else:
            party = parties[i] if parties is not None else party_size(dangers[i], max_health)
            if party is None:
                if not gate:
                    continue
                party = gate_party
            shared = dangers[i] / (party * party)
            trips = 1 if shared <= first else trips_needed(shared, health_left, max_health)
            if trips > MAX_TRIPS:
                if not gate:
                    continue
                trips = MAX_TRIPS
        teammates = claimed.get(i, 0)
        if teammates >= party:
            continue
        if party > 1 and teammates:
            weight *= PARTY_JOIN_BONUS  # join a teammate rather than start another party
        wait = respawn_at.get(i, 0) - now - walk
        wait = wait if wait > 0 else 0
        if trips > 1:
            wait += (trips - 1) * (RECALL_TURNS + 2 * walk)
        scores[i] = weight * (value / party) / (walk + (health / damage + CAPTURE_TURNS) / party + wait + 1)
    return scores


# ---- claims in shared memory


def ally_rank(champion: cambc.Champion, allies: Optional[list[cambc.Champion]] = None) -> Optional[int]:
    """Our claim byte: position of our id among allied champions, or None past the last byte.

    ``allies``: the allied champions, if the caller already has them (the roster never changes).
    """
    ids = sorted(int(ally) for ally in (cambc.champions(Team.ALLY) if allies is None else allies))
    rank = ids.index(int(champion)) if int(champion) in ids else None
    return rank if rank is not None and rank < CLAIM_BYTES else None


def other_claims(champion: cambc.Champion, allies: Optional[list[cambc.Champion]] = None) -> dict[int, list[int]]:
    """Groups claimed by other living allies: group index -> claiming ranks, lowest first.

    ``allies``: the allied champions sorted by id, if the caller already has them.
    """
    memory = cambc.shared_memory
    claims: dict[int, list[int]] = {}
    if allies is None:
        allies = sorted(cambc.champions(Team.ALLY), key=int)
    me = int(champion)
    for rank, ally in enumerate(allies[:CLAIM_BYTES]):
        value = memory[rank]
        # Only claimed bytes need the (costly) alive check.
        if not value or int(ally) == me or not ally.is_alive():
            continue
        claims.setdefault(value - 1, []).append(rank)
    return claims


def write_claim(rank: Optional[int], group: Optional[int]) -> None:
    """Claim ``group`` (None clears our claim)."""
    if rank is None:
        return
    value = 0 if group is None or group >= 255 else group + 1
    if cambc.shared_memory[rank] != value:
        cambc.shared_memory[rank] = value
