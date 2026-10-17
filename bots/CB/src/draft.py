"""Draft: Cassi & Issac, Stellar, Ren, Varg, Tavi (in that priority order).

Team size is 3-5 depending on the map, so earlier entries are the most important.
Picks are not exclusive between teams, so the plan only fails if *we* already took one.
"""
import cambc

D = cambc.ChampionDraft

PLAN = (D.CASSI_AND_ISSAC, D.STELLAR, D.REN, D.VARG, D.TAVI)
# Only used if a planned pick is somehow rejected (e.g. unreleased champion).
FALLBACK = (D.MARCELLA, D.RYTH, D.WILLOW, D.PRISM, D.VENDETTA, D.VESPER_VALE)


def play():
    chosen = {int(pick) for pick in cambc.draft.current_draft(cambc.Team.ALLY)}
    for pick in PLAN + FALLBACK:
        if int(pick) in chosen:
            continue
        try:
            cambc.draft.pick(pick)
            return
        except cambc.Error as error:
            print(f"draft pick {int(pick)} rejected: {error}", flush=True)
