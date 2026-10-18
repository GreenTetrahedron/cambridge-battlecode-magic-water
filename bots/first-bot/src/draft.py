"""Draft: fixed pick order by team size, roster written to draft memory.

3 picks: Cassi & Issac, Vendetta, Vesper Vale
4 picks: + Willow
5 picks: + Tavi

Draft memory layout (read by team.roster() during the match):
  byte 0      team size (number of picks)
  bytes 1..5  ChampionDraft value + 1 of each pick, in order (0 = none)
"""
import cambc

_D = cambc.ChampionDraft
PICK_ORDER = (_D.CASSI_AND_ISSAC, _D.VENDETTA, _D.VESPER_VALE, _D.WILLOW, _D.TAVI)


def play():
    size = cambc.draft.team_size()
    chosen = [int(p) for p in cambc.draft.current_draft(cambc.Team.ALLY)]
    order = [int(p) for p in PICK_ORDER]
    order += [p for p in range(11) if p not in order]   # only used if size > 5
    pick = next(p for p in order if p not in chosen)

    picks = chosen + [pick]
    memory = bytearray(6)
    memory[0] = size
    for i, p in enumerate(picks[:5]):
        memory[1 + i] = p + 1
    # Written every draft round so the final round holds the complete roster.
    cambc.draft_memory.submit(bytes(memory))
    cambc.draft.pick(pick)
