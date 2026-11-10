# Current similarity to Mite

How close our shipping bot is to Mite's strategy (`mite-analysis.md`, `mite-attack-farming-analysis.md`), and
what it still does differently. **Keep this file current**: see "Keeping this file up to date" in `CLAUDE.md`.

## Version

| | |
|---|---|
| Bot | **nautilus-v6** (`bots/nautilus-v6`): nautilus-v5 plus the stall fixes of 2026-11-10 (see "Stalls") |
| Code state | commit `4e58424` (v5) plus the v6 stall fixes (not yet committed) |
| Last updated | 2026-11-10 |
| vs nautilus-v5 | **64/128 as team A, 69/128 as team B** (133/256; median v6 win 1,107 rounds, 1,182 before walking home; mirror noise is about +-6 a side). On the 13 stall maps v6 never stands still 100+ turns (v5: 30 times) |
| vs nautilus-v4 | **106/128 as team A, 104/128 as team B** (210/256). Goal: 100+ on each side ✅ |
| vs CB | 121/128 as team A, median game 1,122 rounds |
| Replays | v6: `replays/walkhome-v6-vs-v5`, `replays/walkhome-v5-vs-v6` (full pool), `replays/stallmaps-v6-vs-v5`, `replays/stallmaps-v5-vs-v6` (stall maps). v5: `replays/v5-squads-vs-v4`, `replays/v4-vs-v5-squads`, `replays/v5-squads-vs-CB` |

## Scorecard

Measured with the scripts in `replays/analysis-tools/farming/` on the replays above, averaged over the 39 Mite
maps where every side captures (same method as `mite-attack-farming-analysis.md`). "v5 vs CB" and "v5 vs v4"
are v5 (squads); Mite's numbers are from its 114 ladder wins. **Not re-measured since the v6 stall fixes**: they
change play only where v5 stood still (about 18 of 230 platform games), so most rows should barely move.

| Metric | Mite | v5 vs CB | v5 vs v4 | Verdict |
|---|---|---|---|---|
| Gold earned per 100 rounds (team) | 859 | 609 | 518 | far behind |
| Gems collected per 100 rounds (team) | 147 | 107 | 100 | far behind |
| Team gold by round 200 | 1,170 | 708 | 644 | far behind |
| Captures per 100 rounds (team) | 9.2 | 6.3 | 6.1 | far behind |
| First capture, mean round | 109 | 155 | 133 | behind |
| Walking turns per capture | 41 | 71 | 73 | far behind |
| Camp damage taken per 1,000 dealt | 221 | 375 | 361 | far behind |
| Deaths to camps per 1,000 rounds | 0.77 | 2.52 | 1.85 | behind |
| Monster fights by 2+ champions, one capturer | 54% | 71% | 74% | ✅ (a little more than Mite) |
| Monster captures shared | 9% | 2% | 3% | ✅ |
| Capturer when in the fight: Marcella / VV / Vendetta / HoR / Issac / Cassi | 76 / 64 / 35 / 30 / 13 / 5% | 84 / 66 / 42 / 34 / 23 / 4% | 87 / 65 / 43 / 34 / 16 / 6% | ✅ |
| Second squad member's first hit after the first's (median rounds) | 3 | 5 | 5 | close |
| Back within 20 rounds of a group's respawn | 39% | 19% | 17% | far behind |
| Spawn visits per 100 champion-rounds | 1.07 | 0.82 | 0.84 | behind |
| Spawn visits with over 55% health missing | 53% | 80% | 79% | behind |
| Walking turns from the last camp to the spawn | 4.9 | 8.5 | 7.6 | behind |
| Turns with an enemy within 5 tiles: we outnumber them | 62% | 42% | 44% | behind |
| Outnumbered: attacks a champion | 39% | 21% | 18% | behind |
| Deaths to champions carrying 15+ gems | 17% | 24% | 34% | behind |
| Vesper Vale attack reset on champion-attack turns | 28% | 9% | | behind |
| Dashes on champion-attack turns (VV / Vendetta / Issac) | 16 / 25 / 17% | 0 / 8 / 2% | | far behind |

## What v6 does like Mite

**Draft** (`draft.py`)
- Mite's fixed pick list per team size: 5 picks VV, Vendetta, HoR, Marcella, Cassi & Issac; 4 picks without
  Marcella; 3 picks HoR, Vendetta, Marcella. Map variants: Prism on monolith-only maps, Marcella first on small
  cluster-heavy 4-pick maps, VV/HoR/C&I on busy 3-pick arenas.
- The draft writes a map plan to draft memory: zone per camp group, home and backup altar, first emblem, openings.

**Farming** (`farming.py`, `bot.py` farm_camps / choose_target / yield_capture)
- Squads: a group with a monster may take a pair (lone wolf) or trio (anything bigger), never more than all
  champions but one; clusters are farmed alone. Claims live in shared memory.
- One capturer: when a squad's group dies, the claimant first in Mite's order (Marcella, VV, Vendetta, HoR,
  others, Issac, Cassi) within 6 tiles captures it alone; the others step off and walk on, remembering when the
  group respawns.
- The draft opens the first picks in pairs on the richest monster groups near our spawn (VV with Vendetta, HoR
  with Marcella; C&I share a slot) and one champion on cluster groups.
- Own third first, the middle as the game goes on, never the enemy third. Monoliths only after round 800 and
  only when ahead.
- Scoring counts the five capture turns, the squad sharing the clear, and extra trips home for tough groups.

**Tributes** (`bot.py` deposit / choose_altar)
- Bank at the home-side altar (nearest our spawn, never one closer to the enemy). Small and often: 45 gems from
  anywhere, 25 within 20 tiles of the altar, 15 within 8, or while our camp respawns if the trip fits.
- An enemy lock on our altar: tribute every turn to hit it, with an attack reset for a second hit.

**Items** (`shopping.py`, `consumables.py`)
- Shop on every spawn visit and when dead, spend nearly everything, one emblem family at a time: first emblem
  (Jungle, or Prospector on cluster-heavy sides) on the main stat, then Bruiser of Health, Monster or Prospector,
  Durability of Health, then the late families. Never Greed.
- Altar locks bought with the change from mid-game and placed only to stop an enemy about to win.

**Going home** (`bot.py` retreat / shopping_trip / is_safe_to_recall)
- Recall at 45% health, from where we stand unless an enemy within 6 tiles or an awake camp that can reach our
  tile would cancel it. Walk instead when the spawn is no more steps away than the recall takes turns (5, or 3 with
  a Home emblem): v6 starts ~50 recalls within 5 steps of its spawn over the pool, v5 ~700 (04horseshoes: 1-2 a
  game against 30-45).
- Also home to heal and shop with 90+ gold below 75% health.

**Fighting** (`bot.py` fight / fight_casts / passing_casts / retreat_casts, `casting.py`)
- Fight with numbers; only enemies within 6 tiles count, so far enemies don't turn us around. Never chase far or
  into the enemy third. Enemies camping our spawn are fought from the spawn, which heals us.
- Abilities on cooldown: attack resets after a hit, damage spells and stuns on the target, stuns to cancel enemy
  recalls and tributes, Heart of Ruin's landing dash and shield, dashes along long walks. Casts at enemies we hit
  in passing, and a walk-compatible stun or a shield while backing off.

**Vision**: ward on cooldown, preferring a bush next to the camp we farm.

**Stalls** (v6, from `replays/platform-v5`: 18 of 230 v5 games had a champion standing still 150+ turns)
- Banking: the walk goes to a free tile next to the altar, not to a camp beside it (01shortcut). Camps that ring
  the altar are cleared (`break_through`, 02the-pack); pacing between tiles counts as stuck, and an altar we can't
  reach in 5 turns, or whose awake camps don't sleep within 30, is left alone for 60 rounds while we farm.
- Altar gates: a camp group standing on every free tile next to a home altar (01boss-battle, 02guardians) is a squad
  target from round 300 whatever its toughness or zone, one group per altar. Like Mite, which clears the
  01boss-battle monoliths with its team around rounds 530-600 and then banks.
- Farming: camps that wall off our target are cleared (03fan); a champion boxed in by a respawning group's own tiles
  walks across them (04standing-stones); a capture that hasn't finished in 12 turns is contested and given up
  (01yellow-brick-road); a champion with nothing it can clear joins a group a teammate claimed.
- Spawns that touch (00reverse-spiral, 00rushbait-v2): an enemy on its own spawn isn't a camper or a fight (it heals
  every turn and we can't step there), and a champion hit on our spawn every turn steps out of reach on the spawn or,
  above 45% health, goes out. v5 stood on its spawn trading hits for 2,000 rounds (0-0); v6 farms.
- Tried and reverted: monoliths "when not behind" instead of "when ahead". At 0-0 it sent v6 at the 03homonoliths
  monoliths (68-143k camp damage, no gems) and lost the gold tiebreak; Mite also leaves them (0-0 there).

## Where v6 differs from Mite (next suggested improvements)

In rough order of expected gain. Each one is Mite behaviour from the analysis files, not a tweak aimed at v4.

1. **Too few captures and too much walking.** 6.3 captures per 100 rounds against 9.2; 71 walking turns per
   capture against 41. Spawn to camp legs take 23 turns against 13.5, and champions stand at camps for 15.6 turns
   per capture against 7.3 (waiting for respawns, or for a squad mate). The first capture comes at round 155
   against 109: later than the old one-claim v5 (106), so the paired openings are slow to start. Look at where
   the standing and walking go (`legs.py`, `waste.py`) before changing anything; Mite's squads form without
   costing it captures.
2. **Squads don't cut camp damage yet.** 375 damage taken per 1,000 dealt against Mite's 221, and 2.5 deaths to
   camps per 1,000 rounds against 0.77. Mite's ranged champions stand behind a melee one (section 7: Cassi is hit
   on 18% of elk attack turns, ours 46%); v5 has no squad roles (section 9 item 3). Melee in front, ranged at
   range 3 behind it; Cassi and Issac kept together. (The 46% is v5 before squads; not re-measured.)
3. **Back late when a camp respawns.** Only 17-19% of returns are within 20 rounds of the respawn (Mite 39%), and
   we take 41% of the possible captures of the groups we farm (Mite 53%). Respawn times are known only by the
   champion that saw them, and targets are re-scored every 25 rounds. Keep a schedule of respawns and be there,
   clusters first (section 9 item 4).
4. **Gold turns into items late.** 708 gold by round 200 against 1,170 follows from items 1-3, but trips home are
   also fewer (0.82 against 1.07 per 100 champion-rounds) and later (80% with over 55% health missing, Mite 53%).
   Not done from section 9 item 6: Mite's trick of starting a recall at the end of every turn and cancelling it
   at the start of the next. (Going home for gold alone at 150 measured no better and was left out.)
5. **Champion fights.** We outnumber the enemy in 42-44% of contact turns (Mite 62%); outnumbered we attack 18-21%
   of the time (Mite 39%). Dashes are almost never used on champions (0-8% against 16-25%) and VV's reset only
   on 9% (28%). Section 9 item 7 is only partly done.
6. **Bank before contested areas** (section 9 item 8): 24-34% of our deaths to champions carry 15+ gems (Mite
   17%). Not done, nor letting Marcella carry gems home when she is near.
7. **Teleport crystals are switched off** (`consumables.HOPS_ENABLED = False`). Mite hops 5.6 times a game on
   maps with walls to cross. It works in v5 but measured no gain against v4 before squads; worth re-measuring.
8. **Smaller differences.** Mite sets a turn priority many times a game (what it encodes is unknown; v5 never
   does). After its build order v5 stacks Power for non-Focus champions; Mite buys Power in 2% of games. 34% of
   Mite's kills are within 10 tiles of the enemy spawn, ours 12-13%.

## How to re-measure

- Wins: `scripts/run_matches.py` both sides against v4 (`--bot nautilus-v5 --opponent nautilus-v4` and the
  reverse) and as team A against CB. Out-of-fuel turns and bot errors are in each match's JSON and replay.
- Behaviour: the scripts in `replays/analysis-tools/farming/` (`table1.py`, `legs.py`, `visits.py`,
  `respawn.py`, `pvp.py`, `casts.py`, `capturer.py`, `party.py`). Point the folder names at the new replays and
  use new cache names (they cache `*.pkl` next to the scripts).
