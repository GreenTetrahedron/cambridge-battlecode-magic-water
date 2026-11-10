"""Draft: Mite's fixed priority list per team size, with a few map-based variants (mite-analysis.md section 1),
plus the map plan written to draft memory for the champions (section 11, format in map_plan.py).

Picks are not exclusive between teams and the list ignores the opponent, so each call just takes the
first planned champion our own team does not have yet. The map analysis runs once, on the first draft
turn, which gets 100x fuel.
"""

from typing import Optional

import cambc
import map_plan
from farming import CAMP_REWARDS, MONSTERS, prize_party
from map_plan import (
    MAP_CLUSTER_RICH,
    MAP_MONOLITH_ONLY,
    MAP_NORMAL,
    MAP_SMALL_ARENA,
    MAP_STARVED,
    ZONE_ENEMY,
    ZONE_MIDDLE,
    ZONE_OWN,
    ZONE_UNREACHABLE,
)

D = cambc.ChampionDraft
C = cambc.CampType

# The default list for each team size. 4 picks drops Marcella, not Cassi & Issac.
STANDARD = {
    5: (D.VESPER_VALE, D.VENDETTA, D.HEART_OF_RUIN, D.MARCELLA, D.CASSI_AND_ISSAC),
    4: (D.VESPER_VALE, D.VENDETTA, D.HEART_OF_RUIN, D.CASSI_AND_ISSAC),
    3: (D.HEART_OF_RUIN, D.VENDETTA, D.MARCELLA),
}
# Maps with only monoliths and gold clusters (00contest, 03homonoliths): Prism takes Vendetta's slot.
MONOLITH_ONLY = {
    5: (D.VESPER_VALE, D.PRISM, D.HEART_OF_RUIN, D.MARCELLA, D.CASSI_AND_ISSAC),
    4: (D.VESPER_VALE, D.PRISM, D.HEART_OF_RUIN, D.CASSI_AND_ISSAC),
    3: (D.VESPER_VALE, D.HEART_OF_RUIN, D.PRISM),
}
# 4 picks on a small, cluster-heavy map (00quarry, 01hooks): Marcella opens.
SMALL_CLUSTER_4 = (D.MARCELLA, D.VENDETTA, D.HEART_OF_RUIN, D.CASSI_AND_ISSAC)
# 3 picks on a small arena that is busy with camps (02arena, 02the-pond, 04compass).
ARENA_3 = (D.VESPER_VALE, D.HEART_OF_RUIN, D.CASSI_AND_ISSAC)
# Only used if every planned pick is rejected or the team size is unusual.
FALLBACK = (
    D.VESPER_VALE, D.VENDETTA, D.HEART_OF_RUIN, D.MARCELLA, D.CASSI_AND_ISSAC,
    D.PRISM, D.TAVI, D.VARG, D.REN, D.RYTH, D.STELLAR, D.WILLOW,
)  # fmt: skip

SMALL_MAP_AREA = 1600  # tiles; 00quarry is 35x29, 01hooks 31x31, 00interlock (a VV map) 40x40
CLUSTER_HEAVY_SHARE = 0.8  # 00quarry 89% and 01hooks 86% clusters; the 4-pick VV maps are at most 67%
PROSPECTOR_SHARE = 0.7  # first emblem: Prospector at ~80% clusters, Jungle at ~55% (section 5); 00anvil is 78%
BUSY_ARENA_DENSITY = 0.028  # camps per tile: 02arena 0.033, 04compass 0.036 vs 00anvil 0.022

CLUSTERS = (C.GEM_CLUSTER, C.GOLD_CLUSTER)
MONSTERS_FOR_PRISM_CHECK = (C.WOLF, C.ELK, C.GOLEM, C.GEM_CLUSTER)  # any of these and Prism is not needed

GOLD_PER_GEM = 5  # gold is worth this much less than a gem when scoring a camp
CAMP_DAMAGE_PER_TURN = 60  # rough damage one champion deals to a camp each turn, for clear time
UNREACHED = 65535  # DistanceField value for tiles a search did not reach
OPENING_EXTRA = 2  # opening targets come from the (team size + this) nearest groups
OPENING_SQUAD = 2  # pick slots sent together to an opening group with a monster
CAPTURE_TURNS = 5  # a capture holds one champion on the group this long
# Prizes: a group in the middle third earning at least PRIZE_SHARE of the map's gems per round (each group's gems
# over its respawn time; monoliths left out, they are late-only). Both teams reach it equally fast, so every
# capture there is also one the enemy doesn't make. Mite takes them early and holds them: 00anvil's two 3-gem
# groups by rounds 16 and 25, then 13-23 captures each a game (opponents 0-7); 00quarry, 00interlock, 01hooks and
# 04compass likewise. Our platform losses by 500+ gems were mostly an opponent holding such groups (00vault's
# 49-cluster group, 01starvation's 4-gem group, 00anvil's gem groups). Found from camp types and walks only, so
# it works on maps we have never seen.
PRIZE_SHARE = 0.15
PRIZE_MAX_HEALTH = 6000  # ...and quick to clear (00vault's 49 clusters: 5,880; 02the-pack's 48 wolves: 64,800)
RESPAWN_ROUNDS = {C.WOLF: 40, C.ELK: 60, C.GOLEM: 80, C.GEM_CLUSTER: 50, C.GOLD_CLUSTER: 50, C.MONOLITH: 150}
# Only groups with nothing tougher than a wolf: quick to clear and re-take, like the groups Mite holds early
# (00anvil's gem groups by round 16, 00quarry's wolf + gem groups by 44-60). Elk and golem groups stay squad
# targets: scoring every rich middle group this way cost gold and lives against v5.
PRIZE_KINDS = (C.WOLF, C.GEM_CLUSTER, C.GOLD_CLUSTER)

_plan: Optional[tuple] = None
_analysis: Optional[dict] = None


def camp_kinds() -> list:
    """The type of every camp on the map (the draft sees the whole map)."""
    return [camp.kind() for group in cambc.game_map.camp_groups() for camp in group.camps()]


def choose_plan(size: int, kinds: list, area: int) -> tuple:
    """The ordered picks for a team of `size` on a map with these camp types and `area` tiles."""
    if kinds and not any(kind in MONSTERS_FOR_PRISM_CHECK for kind in kinds) and size in MONOLITH_ONLY:
        return MONOLITH_ONLY[size]
    clusters = sum(kind in CLUSTERS for kind in kinds)
    if size == 4 and area <= SMALL_MAP_AREA and kinds and clusters / len(kinds) >= CLUSTER_HEAVY_SHARE:
        return SMALL_CLUSTER_4
    if size == 3 and area <= SMALL_MAP_AREA and len(kinds) / area >= BUSY_ARENA_DENSITY:
        return ARENA_3
    return STANDARD.get(size, STANDARD[5])


def cluster_heavy(side_kinds: list, share: float = CLUSTER_HEAVY_SHARE) -> bool:
    """Gem and gold clusters make up at least ``share`` of the camps on our side (own and middle thirds)."""
    return bool(side_kinds) and sum(kind in CLUSTERS for kind in side_kinds) / len(side_kinds) >= share


def map_type_for(size: int, kinds: list, area: int, side_kinds: list) -> int:
    """Map type for the plan; ``side_kinds`` are the camp types in our own and middle zones."""
    if kinds and not any(kind in MONSTERS_FOR_PRISM_CHECK for kind in kinds):
        return MAP_MONOLITH_ONLY
    if size == 3:
        return MAP_SMALL_ARENA if area <= SMALL_MAP_AREA and len(kinds) / area >= BUSY_ARENA_DENSITY else MAP_STARVED
    if cluster_heavy(side_kinds):
        return MAP_CLUSTER_RICH
    return MAP_NORMAL


def zone_for(ours: int, theirs: int) -> int:
    """Own, middle or enemy third by walking distance from the two spawns (section 3.2)."""
    if ours >= UNREACHED:
        return ZONE_UNREACHABLE
    if theirs >= UNREACHED or ours + theirs == 0:
        return ZONE_OWN
    share = ours / (ours + theirs)
    if share < 1 / 3:
        return ZONE_OWN
    return ZONE_ENEMY if share > 2 / 3 else ZONE_MIDDLE


def flood(roots: cambc.Bitboard, blocked: cambc.Bitboard) -> cambc.DistanceField:
    """Walking distance from ``roots`` to every tile."""
    field = cambc.DistanceField()
    field.compute(blocked, roots, cambc.Bitboard())
    return field


def altar_distance(field: cambc.DistanceField, altar: cambc.Vec2, blocked: cambc.Bitboard) -> int:
    """Walking distance to the nearest free tile next to ``altar``."""
    ring = cambc.Bitboard()
    ring.draw_chebyshev(altar, 1)
    return min((field.get(tile) for tile in (ring & ~blocked).positions()), default=UNREACHED)


def choose_altars(
    ours: cambc.DistanceField, theirs: cambc.DistanceField, blocked: cambc.Bitboard
) -> tuple[Optional[tuple[int, int]], Optional[tuple[int, int]]]:
    """Home and backup altar: the nearest to our spawn that are not closer to the enemy (section 4)."""
    scored = []
    for altar in cambc.game_map.altars().positions():
        to_us, to_them = altar_distance(ours, altar, blocked), altar_distance(theirs, altar, blocked)
        if to_us < UNREACHED:
            scored.append((to_us > to_them, to_us, altar.x, altar.y))
    scored.sort()
    if not scored:
        return None, None
    home = (scored[0][2], scored[0][3])
    backup = (scored[1][2], scored[1][3]) if len(scored) > 1 and not scored[1][0] else None
    return home, backup


def prize_groups(zones: list[int], late: list[bool], group_kinds: list[list[Optional[int]]]) -> set[int]:
    """Groups in the middle third that earn at least PRIZE_SHARE of the map's gems per round (see PRIZE_SHARE)."""
    rates = []
    for i, kinds in enumerate(group_kinds):
        gems = sum(CAMP_REWARDS.get(kind, (0, 0, 0))[1] for kind in kinds)
        respawn = max((RESPAWN_ROUNDS.get(kind, 50) for kind in kinds), default=50)
        rates.append(0.0 if late[i] else gems / respawn)
    total = sum(rates)
    if total <= 0:
        return set()
    return {i for i, rate in enumerate(rates) if zones[i] == ZONE_MIDDLE and rate >= PRIZE_SHARE * total
            and all(kind in PRIZE_KINDS for kind in group_kinds[i])
            and sum(CAMP_REWARDS.get(kind, (0, 0, 0))[0] for kind in group_kinds[i]) <= PRIZE_MAX_HEALTH}


def opening_slots(farmable: list[int], late: list[bool], near: list[int], rich: list[float],
                  group_kinds: list[list[Optional[int]]], size: int, prizes: Optional[set[int]] = None,
                  healths: Optional[list[int]] = None) -> list[int]:
    """The opening group for each pick slot (mite-attack-farming-analysis.md sections 2 and 4): of the few groups
    nearest our spawn, the richest first, a pair of slots on a group with a monster and one on clusters. Picks
    go in draft order, so Vesper Vale and Vendetta open together, then Heart of Ruin and Marcella; Cassi and
    Issac share a slot and so are a pair already.

    ``prizes`` (prize_groups) come first, however far: the first team there holds
    them (Mite on 00anvil). A prize gets enough slots to clear it quickly (prize_party, ``healths`` per group),
    and one slot is always left for the rest."""
    prizes = prizes or set()
    first = [i for i in farmable if i in prizes and not late[i]]
    first.sort(key=lambda i: -rich[i])
    pool = sorted((i for i in farmable if not late[i] and i not in first), key=lambda i: near[i])
    pool = pool[: size + OPENING_EXTRA]
    pool.sort(key=lambda i: -rich[i])
    openings: list[int] = []
    for i in first:
        squad = OPENING_SQUAD if any(kind in MONSTERS for kind in group_kinds[i]) else 1
        if healths is not None and squad == 1:  # clusters only, like the champions' prize parties
            squad = prize_party(healths[i], CAMP_DAMAGE_PER_TURN, size)
        openings += [i] * max(0, min(squad, size - 1 - len(openings)))
        if len(openings) >= size - 1:
            break
    for i in pool:
        squad = OPENING_SQUAD if any(kind in MONSTERS for kind in group_kinds[i]) else 1
        openings += [i] * min(squad, size - len(openings))
        if len(openings) >= size:
            break
    while pool and len(openings) < size:
        openings.append(pool[len(openings) % len(pool)])
    return openings


def analyse_map(size: int) -> dict:
    """Zones, tiers, altars, map type and openings for the plan (mite-analysis.md section 11)."""
    gm = cambc.game_map
    ally_spawn, enemy_spawn = gm.spawn_region(cambc.Team.ALLY), gm.spawn_region(cambc.Team.ENEMY)
    terrain = gm.walls() | gm.holes() | gm.altars()
    ours = flood(ally_spawn, terrain | enemy_spawn)
    theirs = flood(enemy_spawn, terrain | ally_spawn)
    home, backup = choose_altars(ours, theirs, terrain | enemy_spawn)

    zones, scores, late, near, rich, healths = [], [], [], [], [], []
    kinds, side_kinds = [], []
    group_kinds_list: list[list[Optional[int]]] = []  # per group, as plain ints for the plan's extras
    for group in gm.camp_groups():
        camps = group.camps()
        group_kinds = [camp.kind() for camp in camps]
        to_us = min((ours.get(camp.spawn_position()) for camp in camps), default=UNREACHED)
        to_them = min((theirs.get(camp.spawn_position()) for camp in camps), default=UNREACHED)
        zone = zone_for(to_us, to_them)
        health = gems = gold = 0
        for kind in group_kinds:
            camp_health, camp_gems, camp_gold = CAMP_REWARDS.get(kind, (1, 0, 0))
            health, gems, gold = health + camp_health, gems + camp_gems, gold + camp_gold
        zones.append(zone)
        value = gems + gold / GOLD_PER_GEM
        scores.append(value / (to_us + health / CAMP_DAMAGE_PER_TURN + 1))
        # Openings by total reward for the squad that takes it (mite-attack-farming-analysis.md section 4).
        squad = OPENING_SQUAD if any(int(kind) in MONSTERS for kind in group_kinds) else 1
        rich.append(value / (to_us + (health / CAMP_DAMAGE_PER_TURN + CAPTURE_TURNS) / squad + 1))
        late.append(C.MONOLITH in group_kinds)
        near.append(to_us)
        healths.append(health)
        group_kinds_list.append([int(kind) for kind in group_kinds])
        kinds += group_kinds
        if zone in (ZONE_OWN, ZONE_MIDDLE):
            side_kinds += group_kinds

    # Tiers by rank among the groups we would farm: the best eighth is tier 7.
    tiers = [0] * len(zones)
    farmable = [i for i, zone in enumerate(zones) if zone in (ZONE_OWN, ZONE_MIDDLE)]
    for rank, i in enumerate(sorted(farmable, key=lambda i: -scores[i])):
        tiers[i] = 7 - rank * 8 // len(farmable)

    prizes = prize_groups(zones, late, group_kinds_list)
    openings = opening_slots(farmable, late, near, rich, group_kinds_list, size, prizes, healths)

    area = gm.width() * gm.height()
    map_type = map_type_for(size, kinds, area, side_kinds)
    return {
        "map_type": map_type,
        "home": home,
        "backup": backup,
        "openings": openings,
        # Section 5: Prospector when clusters dominate our side, whatever the map type (00anvil is 3-pick
        # "starved" but 80% clusters, and Mite opens Prospector there); Jungle on monster-heavy sides.
        "emblem": map_plan.PROSPECTOR if cluster_heavy(side_kinds, PROSPECTOR_SHARE) else map_plan.JUNGLE,
        "groups": [map_plan.pack_group(zones[i], tiers[i], late[i], i in prizes) for i in range(len(zones))],
        # Extras for the champions' first turn (map_plan docstring): saves them reading every camp's type and
        # a full-map walk. Same walls as their own search: terrain plus the enemy spawn.
        "walks": near,
        "kinds": group_kinds_list,
    }


def analysis() -> dict:
    """The map analysis for this match, worked out once."""
    global _analysis
    if _analysis is None:
        _analysis = analyse_map(cambc.draft.team_size())
    return _analysis


def memory_for(picks: list[int], extras: bool = True) -> bytes:
    """The draft memory for our picks so far. ``extras=False`` leaves out the optional extras section."""
    found = analysis()
    size = cambc.draft.team_size()
    return map_plan.encode(
        size,
        found["map_type"],
        found["home"],
        found["backup"],
        found["openings"],
        [found["emblem"]] * size,
        picks,
        found["groups"],
        found["walks"] if extras else None,
        found["kinds"] if extras else None,
    )


def plan() -> tuple[cambc.ChampionDraft]:
    """The plan for this match, worked out once from the map."""
    global _plan
    if _plan is None:
        area = cambc.game_map.width() * cambc.game_map.height()
        _plan = choose_plan(cambc.draft.team_size(), camp_kinds(), area)
    return _plan


def pick_next(chosen: list[int]) -> Optional[int]:
    """Pick the first planned champion we don't have yet; returns its id, or None if every pick failed."""
    for pick in plan() + FALLBACK:
        if int(pick) in chosen:
            continue
        try:
            cambc.draft.pick(pick)
            return int(pick)
        except cambc.Error as error:
            print(f"draft pick {int(pick)} rejected: {error}", flush=True)
    return None


def play() -> None:
    # The engine shows this turn's pick only from the next draft turn, so add it ourselves.
    chosen = [int(pick) for pick in cambc.draft.current_draft(cambc.Team.ALLY)]
    picked = pick_next(chosen)
    if picked is not None:
        chosen.append(picked)
    submit_plan(chosen)


def submit_plan(chosen: list[int]) -> None:
    """Write the plan to draft memory. If the engine refuses the full plan, fall back to the core plan alone:
    champions then read the extras' facts from the engine, but keep the altars, openings and zones."""
    try:
        cambc.draft_memory.submit(memory_for(chosen))
        return
    except cambc.Error as error:
        print(f"draft memory refused the full plan ({error}); writing the core plan only", flush=True)
    cambc.draft_memory.submit(memory_for(chosen, extras=False))
