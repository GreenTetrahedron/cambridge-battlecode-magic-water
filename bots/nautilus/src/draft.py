"""Draft: Mite's fixed priority list per team size, with a few map-based variants (mite-analysis.md section 1).

Picks are not exclusive between teams and the list ignores the opponent, so each call just takes the
first planned champion our own team does not have yet.
"""

from typing import Optional

import cambc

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
BUSY_ARENA_DENSITY = 0.028  # camps per tile: 02arena 0.033, 04compass 0.036 vs 00anvil 0.022

CLUSTERS = (C.GEM_CLUSTER, C.GOLD_CLUSTER)
MONSTERS_FOR_PRISM_CHECK = (C.WOLF, C.ELK, C.GOLEM, C.GEM_CLUSTER)  # any of these and Prism is not needed

_plan: Optional[tuple] = None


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


def plan() -> tuple[cambc.ChampionDraft]:
    """The plan for this match, worked out once from the map."""
    global _plan
    if _plan is None:
        area = cambc.game_map.width() * cambc.game_map.height()
        _plan = choose_plan(cambc.draft.team_size(), camp_kinds(), area)
    return _plan


def play() -> None:
    chosen = {int(pick) for pick in cambc.draft.current_draft(cambc.Team.ALLY)}
    picks: tuple[cambc.ChampionDraft] = plan()
    cambc.draft_memory.submit(bytes(int(pick) for pick in picks))  # the plan, for the champion bots
    for pick in picks + FALLBACK:
        if int(pick) in chosen:
            continue
        try:
            cambc.draft.pick(pick)
            return
        except cambc.Error as error:
            print(f"draft pick {int(pick)} rejected: {error}", flush=True)
