# Current similarity to Mite

How close our shipping bot is to Mite's strategy (`mite-analysis.md`, `mite-attack-farming-analysis.md`), and
what it still does differently. **Keep this file current**: see "Keeping this file up to date" in `CLAUDE.md`.

## Version

| | |
|---|---|
| Bot | **nautilus-v8** (`bots/nautilus-v8`): nautilus-v7 (shipped as submission v7) plus monolith herds, the escort of a monolith's bag, hidden-camp awareness and the herd rally of four (see "v8: v7's zero-gem platform losses", "v8: deaths to camps" and "v8: the herd rally") |
| Code state | v7 is commit `4e81df6` (`bots/nautilus-v7`); v8 is commit `b85540b` (monolith herds `a4ea632`, escort `3ba93a6`, deaths to camps `b85540b`) plus, not committed yet, the herd rally of four and a guard for a champion killed earlier in its own turn (`step_out_of_camp_reach`) |
| Last updated | 2026-11-13 |
| vs nautilus-v7 | **68/128 as team A, 72/128 as team B** (140/256, gem margin +8.7k; the same code before the herd rally, re-run: 64 + 76 = 140, +9.2k; before the camp-death fixes 130, +1.5k; before the escort 126, -1.3k) |
| vs nautilus-v6 | **85/128 as team A, 84/128 as team B** (169/256, gem margin +44.4k; before the herd rally, re-run: 87 + 86 = 173, +42.7k; before the camp-death fixes 176, +48.7k; v7 re-run the same day 80 + 92 = 172, +44.0k). Runs of the same code after no-op changes gave 155-167 for v7: the mirror is that noisy |
| vs nautilus-v5 | not run for v8. v7: **109/128 as team A, 109/128 as team B** (218/256, gem margin +80.4k; v6: 191/256) |
| vs CB | 125/128 as team A (before the herd rally 125; before the camp-death fixes 126; v7 125; v6 124) |
| Out-of-fuel turns | 7.1-7.6 a game over both teams' pools against v6 / v5 (v7 before: 6.7-6.8), 6.7 against CB (6.8) |
| Platform (v8, 2026-11-13) | `01a1d718`, 00stampede, lost 0-1120 to "the uncancelables": see "v8: the herd rally" |
| Platform (v7, 2026-11-11/13) | 27 losses with 0 gems scored (`replays/platform-v7-loss-gems-0`): see "v8: v7's zero-gem platform losses" |
| Platform (v6, 491 games, 2026-11-10/11) | ranked 236 wins, 141 losses; unranked 46 wins, 68 losses (several far stronger teams) |
| Replays | current code: `replays/rally-A-v8-vs-v7`, `rally-A-v7-vs-v8`, `rally-A-v8-vs-v6`, `rally-A-v6-vs-v8`, `rally-A-v8-vs-CB`; before the herd rally: `rally-base-*` (re-run with the guard) and `v8g-*`; before the camp-death fixes: `v8e-*`; before the escort: `v8-final-*`; v7: `replays/v7-fr-v7-vs-v6`, `v7-fr-v6-vs-v7`, `v7-fr-v7-vs-v5`, `v7-fr-v5-vs-v7`, `v7-fr-v7-vs-CB`; v7 before focus fire and the pre-started recall: `v7-final-*` (re-run on 2026-11-11). **Every other replay folder was deleted by mistake on 2026-11-11** (platform games, Mite's wins, all earlier reference runs, the map layouts and most of `replays/analysis-tools/farming`): see "Lost replays" at the end |

## Scorecard

Measured with the scripts in `replays/analysis-tools/farming/` on the replays above, averaged over the 39 Mite
maps where every side captures (same method as `mite-attack-farming-analysis.md`). "v5 vs CB" and "v5 vs v4"
are v5 (squads); Mite's numbers are from its 114 ladder wins. **Not re-measured since the v6 stall fixes, nor for
v7 or v8** (v7 changes the order camps are hit in and how we back off, so "camp damage taken", "deaths to camps" and the
champion-fight rows should have moved; the pre-started recall moves the going-home rows).

| Metric | Mite | v5 vs CB | v5 vs v4 | Verdict |
|---|---|---|---|---|
| Gold earned per 100 rounds (team) | 859 | 609 | 518 | far behind |
| Gems collected per 100 rounds (team) | 147 | 107 | 100 | far behind |
| Team gold by round 200 | 1,170 | 708 | 644 | far behind |
| Captures per 100 rounds (team) | 9.2 | 6.3 | 6.1 | far behind |
| First capture, mean round | 109 | 155 | 133 | behind |
| Walking turns per capture | 41 | 71 | 73 | far behind |
| Camp damage taken per 1,000 dealt | 221 | 375 | 361 | far behind |
| Deaths to camps per 1,000 rounds (v8 locally, all five pools: 0.68-0.90, before the hidden-camp fixes 0.94-1.61; v6 vs v5 locally: 1.34, v5 1.65; v6 vs CB 1.03) | 0.77 | 2.52 | 1.85 | close (v8) |
| Monster fights by 2+ champions, one capturer | 54% | 71% | 74% | ✅ (a little more than Mite) |
| Monster captures shared | 9% | 2% | 3% | ✅ |
| Capturer when in the fight: Marcella / VV / Vendetta / HoR / Issac / Cassi | 76 / 64 / 35 / 30 / 13 / 5% | 84 / 66 / 42 / 34 / 23 / 4% | 87 / 65 / 43 / 34 / 16 / 6% | ✅ |
| Second squad member's first hit after the first's (median rounds) | 3 | 5 | 5 | close |
| Back within 20 rounds of a group's respawn | 39% | 19% | 17% | far behind |
| Spawn visits per 100 champion-rounds | 1.07 | 0.82 | 0.84 | behind |
| Spawn visits with over 55% health missing | 53% | 80% | 79% | behind |
| Walking turns from the last camp to the spawn | 4.9 | 8.5 | 7.6 | behind |
| Turns with an enemy within 5 tiles: we outnumber them (not re-measured since even fights) | 62% | 42% | 44% | behind |
| Outnumbered: attacks a champion (v6 vs v5 locally: 34%) | 39% | 21% | 18% | close |
| Deaths to champions carrying 15+ gems | 17% | 24% | 34% | behind |
| Vesper Vale attack reset on champion-attack turns | 28% | 9% | | behind |
| Dashes on champion-attack turns (VV / Vendetta / Issac) | 16 / 25 / 17% | 0 / 8 / 2% | | far behind |

## What v8 does like Mite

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
  only when ahead, except (v8) when monoliths hold every gem in our own and the middle third: then they are
  whole-team herds from round 800, ahead or not (see "v8: v7's zero-gem platform losses").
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
- When only an awake camp stops the recall (no enemy champion within 6 tiles), step out of its reach first (camps
  don't chase) and recall from there next turn; before, we walked straight home, often through the camp's reach.
  Cassi (600 health) was 79% of our Cassi & Issac deaths to camps, hit every turn on her way out. With an enemy
  near we still walk home (stepping out of camp reach then, towards the nearest free tile, cost 15 wins and more
  deaths to champions). Against v5 locally: deaths to camps 2.01 -> 1.34 per 1,000 rounds (CB 1.77 -> 1.03), all
  v6 deaths 1,789 -> 1,605, Cassi & Issac deaths a game 2.06-2.16 -> 1.64-1.99 (to camps 0.66-0.81 -> 0.36-0.47;
  Mite 1.72 and 0.15).
- Also home to heal and shop with 90+ gold below 75% health.
- **Recall started at the end of every safe turn** (`Bot.start_pre_recall` / `keep_recall`; Mite: every turn ends
  with a recall and the next starts by cancelling it, `mite-attack-farming-analysis.md` section 10). After our
  moves and hits, with no enemy within 6 tiles and no awake camp reaching us, we start a recall; next turn we keep
  it if we want to go home (hurt, shopping trip, idle with gold) and land a turn sooner (4 turns instead of 5, 2
  instead of 3 with Home; the walk-home rule counts one turn less then), otherwise we cancel it and play the turn.
  78% of recalls (37 a game) now start this way (`replays/analysis-tools/v7/prerecall.py`). Alone: 158 + 211 +
  125 (v6 / v5 / CB) against 162 + 222 + 122; with focus fire 174 + 218 + 125.

**Fighting** (`bot.py` fight / fight_casts / passing_casts / retreat_casts, `casting.py`)
- Take even fights, like Mite: engage when we (counting ourselves) and our healthy allies near us are at least as
  many as the enemies within 6 tiles and bring at least their health. v5 left ourselves out of the count, so a 1v1
  or 2v2 was "outnumbered" and we turned our back and got hit all the way home: in v5's platform losses 40% of our
  deaths to champions came when we weren't outnumbered (enemies' 20%), and 56% without hitting back. Heads alone
  were not enough: a lone Issac against a full-health Vendetta is not even (count only: 170/256 against v5; with
  the health check 189/256, and our deaths 2,519 -> 1,857).
- Locally against v5 (both sides): v6 kills 1,488 champions and loses 835 (before: 1,059 and 996); outnumbered it
  hits a champion on 34% of the turns (Mite 39%, v5 22%).
- Only enemies within 6 tiles count, so far enemies don't turn us around. Never chase far or into the enemy
  third. Enemies camping our spawn are fought from the spawn, which heals us.
- Tried and dropped: a ranged champion backing off with a melee enemy next to it shoots instead of stepping away
  (187/256 against 189, more deaths).
- Abilities on cooldown: attack resets after a hit, damage spells and stuns on the target, stuns to cancel enemy
  recalls and tributes, Heart of Ruin's landing dash and shield, dashes along long walks. Casts at enemies we hit
  in passing, and a walk-compatible stun or a shield while backing off.
- **Focus fire** (`focus_order` / `mark_focus`, shared-memory byte 7; Mite: 77% of the rounds where two or more
  of its champions hit champions have them all on one target). The champion that hits an enemy marks it (id and
  round); the others hit it first when it is in their range (an enemy one hit kills comes before it), and aim
  their spells at it. Share of such rounds on one target 67% -> 69% against v6, 68% -> 74% against v5
  (`replays/analysis-tools/v7/focus.py`): most split rounds have the marked enemy out of the others' reach. Alone:
  167 + 209 + 121 (v6 / v5 / CB). Tried and dropped on top: a melee champion two tiles from the marked enemy steps
  next to it before hitting (focus share unchanged at 69%, 170 + 209 + 125 against 174 + 218 + 125).

**Vision**: ward on cooldown, preferring a bush next to the camp we farm.

**Stalls** (v6, from `replays/platform-v5`: 18 of 230 v5 games had a champion standing still 150+ turns)
- Banking: the walk goes to a free tile next to the altar, not to a camp beside it (01shortcut). Camps that ring
  the altar are cleared (`break_through`, 02the-pack); pacing between tiles counts as stuck, and an altar we can't
  reach in 5 turns, or whose awake camps don't sleep within 30, is left alone for 60 rounds while we farm.
- Altar gates: a camp group standing on every free tile next to a home altar (01boss-battle, 02guardians) is a squad
  target from round 300 whatever its toughness or zone, one group per altar. Like Mite, which clears the
  01boss-battle monoliths with its team around rounds 530-600 and then banks.
- Gates no party can clear (`party_size` is None: the monoliths) take the whole team, and each champion waits just
  out of the camps' reach until its squad mates are within 8 tiles, then they go in together (`wait_for_squad`;
  after 20 turns without them it leaves the group for 20 rounds rather than go in alone). Mite's only
  01boss-battle replay: one wave of all six bodies at rounds 489-532, no deaths. v6 before: 484 rounds of hits,
  362 of them by a single champion, 52 deaths to the monoliths, first tribute at round 1,384. Now v6 wins
  01boss-battle and 02guardians in every run (both sides against v5, and 1027-0 / 1153-0 against CB); deaths to
  camps there 110 -> 50 and 69 -> 46. Tried and dropped: the same wait for every group a lone champion can't
  clear (elk packs too): camp deaths fell to 1.39 per 1,000 rounds, but champions stood waiting for mates that
  were coming anyway and wins fell 188 -> 134/256.
- Farming: camps that wall off our target are cleared (03fan); a champion boxed in by a respawning group's own tiles
  walks across them (04standing-stones); a capture that hasn't finished in 12 turns is contested and given up
  (01yellow-brick-road); a champion with nothing it can clear joins a group a teammate claimed.
- Spawns that touch (00reverse-spiral, 00rushbait-v2): an enemy on its own spawn isn't a camper or a fight (it heals
  every turn and we can't step there), and a champion hit on our spawn every turn steps out of reach on the spawn or,
  above 45% health, goes out. v5 stood on its spawn trading hits for 2,000 rounds (0-0); v6 farms.
- Tried and reverted: monoliths "when not behind" instead of "when ahead". At 0-0 it sent v6 at the 03homonoliths
  monoliths (68-143k camp damage, no gems) and lost the gold tiebreak; Mite also leaves them (0-0 there). v8 sends
  the whole team there instead, rallying out of reach first (herd machinery), and only on maps where monoliths
  are the only gems: 03homonoliths 1200-0 in all four mirror games against v6 and v7.

**Prizes** (v6; `draft.prize_groups`, from the analysis of v5's 146 platform losses)
- A prize is a group in the middle third (walk from both spawns) that earns at least 15% of the map's gems per
  round (gems over respawn time, monoliths left out), has nothing tougher than a wolf and at most 6,000 health.
  Found from camp types and walks only, so it works on unseen maps; 17 of the 128 pool maps have one (00anvil,
  00vault, 00the-line, 00quarry, 01starvation, adgato-gemcombat5...). In 33 of v5's 45 platform losses by 500+
  gems, one or two groups gave the opponent half its gems; we took them 0-4 times.
- Like Mite (00anvil: both gem groups by rounds 16 and 25, then 13-23 captures each a game): the draft opens on
  prizes first however far (a big cluster prize gets enough openers to clear it in ~20 turns, one slot always left
  for the rest), prizes score 2x, a prize of clusters takes a party sized the same way (00vault: 4), and a
  champion holds a prize it took: it waits next to it (not on it) when it respawns within 60 rounds, or takes a
  quick solo group in between if it can be back in time (Mite's gold clusters between the gem respawns).
- On the 17 prize maps, both sides against v5: prize captures 487 against v5's 299 (before: 355 against 367),
  median first prize capture round 56 (113), wins 17/34 (13/34). Full pool 137/256 (133).
- Tried and dropped: the same rules for every rich middle group, elk and golem groups included (41 maps). v6
  took more of them but lost gold (-15%) and lives, and wins went 41/82 -> 36/82 on those maps. Prize weight off
  (openings and holding only): no change from before.

## v7: inefficiencies from v6's platform games

From `replays/platform-v6-*` (491 games). What the losses have in common is fights, not farming: at round 200 both
sides have collected the same gems (121 against 124), but over a lost game v6 takes 3,084 champion damage per 100
rounds and deals 1,607, dies to champions 10.9 times per 1,000 rounds (opponents 4.4) and is dead 14% of the time.
42% of its deaths to champions came without one hit back in the last 8 turns (opponents 29%), 28% when it was not
even outnumbered. Kept in v7 (each is wasteful against any opponent, none is aimed at a map or a team):

- **A melee champion backing off swings first, then steps** (`Bot.back_off`). v6 stepped first, so the enemy next
  to it was out of reach: our melee hit on 62% of their turns next to an enemy, the opponents' on 72%. On the
  platform a champion that stepped home with an enemy within two tiles took as much damage over the next 12 rounds
  as one that hit it (411 against 487) and dealt 137 against 468.
- **The walk home goes around enemies, not through them**: tiles next to an enemy are walls for it, then the step
  that gets furthest from them, then the plain walk. v6 took the shortest walk to the spawn, through the enemy
  team when it stood in between (02arena: Vesper Vale dashed into three enemies).
- **Monsters before clusters** (`Bot.camp_key`, `Bot.fighters`, `farming.damage_taken`). v6 hit the weakest camp
  first, i.e. a mixed group's 120-health clusters, while its wolves and elk kept hitting us; its damage spells went
  on clusters too. Now the monsters die first, we walk up to a monster and leave sleeping clusters alone on the
  way, and the scoring counts the damage that way.
- **Herds** (`farming.jackpots`, `Bot.herds`): a group holding 30% or more of the gems we can reach that no party
  of three can clear, and whose camps together hit for at most 360, is a whole-team target from round 500, with
  the altar-gate machinery (rally out of reach, go in together). 00stampede: one herd is every gem on the map;
  v6 took it once or never before round 1,400 (0-354 gems in three platform losses, opponents from round
  711-864). v7 locally: 4-6 times a game from round 617-1254; 00pilgrimage 7-8 times from round 566-784. v8: four bodies near
  are enough (the whole-team wait never gathered on the platform: see "v8: the herd rally").
- **The last rounds** (`choose_altar`): any bag goes to the altar while the trip still fits before round 2,000.
  Two of v6's 22 tiebreak losses had more gems in our bags than the gap (04wheel 912-924 with 23 carried).
- **Ranged gap-close** (`Bot.close_in`, from 20 Mite games read turn by turn, see
  `mite-attack-farming-analysis.md` section 10): a ranged champion with its target one or two tiles out of range
  steps in and resets (the reset gives back the attack the walk used) or dashes in (a dash is no walk), and
  shoots in the same turn, at champions and at camps. Mite's Vesper Vale does it on 28% of her turns hitting a
  champion and deals 71 damage per turn near an enemy; v7's dealt 40 and never closed a gap, now 52 with 18% of
  such turns. 162/256 against v6 (159), 222/256 against v5 (204), deaths to champions 1,141 -> 950 against v5.
- **Dead in our own turn**: a damaging stun on a Ren can kill us before the rest of the turn; `blocked_tiles`,
  `farm_camps` and `deposit` no longer raise on a champion at (-1, -1) (one "bot error" turn in two pools).
- `wait_for_squad` never waits for dead squad mates.

Tried and dropped (v6 + CB + v5 wins over the five pools; the build before the gap-close scored 159 + 123 + 204 = 486,
with it 162 + 122 + 222 = 506):
- Fighting on below the recall line when the fight looked ours by health times damage: 125/256 against v6, deaths
  to champions 1,723 -> 2,481. Fighting when the walk home looked hopeless: 85% of retreats on the platform
  survive, so nearly every retreat became a last stand. With the engage rule by health times damage as well:
  96/256.
- Engage by summed health times summed damage instead of heads and health: 139/256 against v6 (152 without).
- Idle champions helping a teammate's full group (no claim, no capture): 162/256 against 167, and it only
  triggers on a handful of maps. adgato-gemcombat4 has three reachable groups for six champions: the idle time
  there (30-56% of turns) is waiting for respawns, and helping did not raise the capture count.
- Counting every 30% group more (1 + 3 x share), with a party as big as its share of the team: no gain over 512
  games (41 -> 41 and 57 -> 55 wins on the 34 maps it touches), and wild swings (00vault 1092-367 became 12-1126).
- Shop: the top platform teams buy 58% Strength shards (mostly Bruiser of Strength), we buy 48% Health (Mite's
  build). Locally a Strength stack for Vesper Vale, Vendetta and Issac after the build order scores 156 + 122 +
  211 = 489 (no change), and the top teams' short order (first emblem, Bruiser of the main stat, Durability of
  Health, Monster, then Bruiser of Strength) 153 + 121 + 191 = 465 with more deaths to camps. Left as it was.

Checked and fine:
- **Map types.** The draft's picks match Mite's own draft on all 42 maps where we have a Mite win; both sides
  always get the same type, emblem and a home altar; the biggest plan is 595 of 1,024 bytes (04gem-caverns).
  The one rule resting on little evidence is the 3-pick "busy arena" (Vesper Vale, Heart of Ruin, Cassi & Issac):
  Mite did it on three maps, the rule picks eleven, and it is our weakest draft on the platform (21-20, the pair
  dies 4.7 times a game there; 0-4 on 04plaza and 01broken_curve).
- Cassi & Issac die as often for the opponents who draft them (2.4 pair deaths a game against our 2.4).
- Walking back and forth: we step back onto the tile we just left on 1.5% of turns, opponents on 3.2%.
- How grouped a team walks does not tell who beats us (the teams that beat us every time are alone on 22% to
  54% of their turns; we are on 40%).

Still open, from the same games:
- The fights themselves. Next to an enemy, opponents deal 77 damage a turn and take 52; we deal 59 and take 69.
- 33% of our deaths to champions in lost games are within 10 tiles of our own spawn (opponents' 10%): champions
  walking home hurt into enemies waiting there, and leaving one at a time.
- Contested jackpots (01elk-arena, 00fragment, 00vault, 00the-line: one or two middle groups hold 40-100% of
  the gems): whoever wins the first fights there holds them all game.
- Groups reachable only by a dash or a teleport crystal (adgato-gemcombat4's pocket: one opponent took it 11
  times; 01islands has 38 such groups). Hops are still switched off.

## v8: v7's zero-gem platform losses

From `replays/platform-v7-loss-gems-0` (27 losses, made with `scripts/scrape_version.py --version 7 --outcome loss
--gems-scored-exactly 0`). On every one of those maps the gems sit in one or two groups and the rest is gold
clusters; opponents commit their whole team to those groups, we farmed the gold.

- **Monolith deadlock (8 games: 00contest x6, 03homonoliths x2), fixed in v8.** `score_groups` allowed monoliths
  only when ahead; with monoliths as the only gems we can never get ahead (two games ended 0-0, lost on gold).
  We cleared 84-239 gold groups a game; 03homonoliths' own three monoliths (600 gems) stand 1 step from our spawn.
  Opponents took them with the whole team from round 720-870. v8: `farming.monolith_jackpots` (monoliths, when
  no other group in our own or the middle third gives gems) are added to the herds from MONOLITH_ROUND
  (`Bot.score_groups`, `Bot.party_for`). On 00contest that alone lost all four mirror games: the team left the
  capturer alone with 200 gems at the shared centre altar, where its 20-turn tribute was cancelled by stuns and it
  was killed (v6 and v7 then led and took the monoliths themselves).
- **Escort of a monolith's bag (v8, "protect the president")**: on those maps a champion carrying 100+ gems marks
  itself in shared memory (byte 6 bits 1-7: claim rank and round; bit 0 stays the hop flag) every turn, channels
  included (`Bot.mark_carrier`). Every other champion above FIGHT_HEALTH drops its target, keeps within 2 tiles of
  it (or heads for our altar when it is out of sight) and hits the enemies nearest to it first (`Bot.escort`). With
  enemies within 8 tiles of it or the altar and fewer than two escorts within 3, the carrier holds back for up to
  15 turns (`Bot.await_escort`). 00contest: 3 of 4 mirror games won (before 0 of 4); in a logged game against v6,
  4 of our 5 monolith bags were banked. Our first monolith there comes around round 1,000-1,500, opponents' on
  the platform from round 747-871. Tried and dropped: starting the monolith herds earlier (`zzmh-*`, 00contest
  and 03homonoliths against v7, v6, v5 and CB, 16 games each): rounds 400 / 500 / 600 / 700 / 800 / 900 won
  9 / 11 / 10 / 11 / 13 / 13 (gem margin +6.9k / +7.8k / +7.6k / +7.2k / +10.0k / +10.6k). Going in before the
  team has its items doesn't make the first 00contest monolith come sooner (rounds 1,358-1,868 or never from round
  400; 994-1,682 from 800): the platform opponents' earlier captures come from more damage, not an earlier start.
- **00stampede herd (9 games), partly fixed (see "v8: the herd rally").** Opponents hold the herd from round
  ~700-900 and take it 3-8 times a game; we took it once in 2 games and lost both bags on the way home (177 gems
  each), and had well under one champion on it on average. The cause: the whole-team rally never gathered. Tried and dropped: keeping the herd a whole-team target after `lone_risk` clears (party = the
  whole team): 122/256 against v7 (gem margin -3.9k), 149 against v6, 121 against CB (`v8a-*`).
- **01elk-arena centre group (2 games), open.** The only gem group (2 elk, 6 gem clusters) is 8 steps from both
  spawns; the opponent captured it on every respawn from round 47-99 and we died there 19 times in one game.
- **Altar gates (5 games: 01boss-battle x3, 02guardians x2), open.** Against Team 1 we died to the 01boss-battle
  monoliths 38 times (rounds 329-884) without killing them; opponents clear them around round 910 and bank
  700-900 at once. Once we cleared the gate (round 1,066) carrying 462 gems and never tributed: the enemy held the
  only free altar tile.
- **Short games (3: 00the-line, 04sanctum, 00vault)**: outplayed. 00the-line: Cassi died carrying 161 gems and
  Issac 165 (killed 7 turns into a 17-turn tribute).

## v8: deaths to camps

From platform match `01a1d68d` (02fields, lost 543-1024): 8 of our 25 deaths were to camps. Over v8's local pool
against v6 (128 games), 192 deaths to camps: 76 to a camp the champion hadn't hit in 20 rounds (walking, retreating
or waiting in its reach), 46 to a camp only allies fought, 32 fighting one alone, 38 with allies.

- **Hidden camps** (`Bot.note_hit`, `hidden_reach`, `recall_safe`, `step_out_of_hidden_reach`). Camps see
  through bushes and we don't. A camp in a bush hit us while `is_safe_to_recall()` saw nothing, so the champion
  started a recall, the next hit cancelled it, and it started again until it died standing still. A logging run
  showed the camp tiles hitting us were never in sight. Now a health loss that nothing in sight explains (no enemy
  champion within 6, no awake camp we see reaching us) blocks recalls for 3 rounds. The champion steps out of
  reach of the live camp tiles it can't see, using each group's longest range: wolf 3, elk and golem 4,
  monolith 5. Stand-still recalls under camp fire went from 2,765 to 207 over five pools.
- **Escape routes** (`Bot.camp_reach`): `back_off` and `retreat`'s walk home go around the reach of awake camps
  (seen, plus hidden ones after an unexplained hit) when a way exists, else the old way.
- Together: deaths to camps 959 -> 610 over the five pools (v7, v6 both sides, CB), 0.68-0.90 per 1,000 rounds
  (Mite 0.77). Wins: 138/256 against v7 (+8.9k), 170/256 against v6 (+44.3k), 125/128 against CB (before:
  130, 176, 126; within the noise). Deaths to champions unchanged (3,964 -> 3,927).
- Tried and dropped: a hurt champion (below FIGHT_HEALTH) walking to its target around other groups' awake reach
  (`v8s3-*`): camp deaths 615, no better; wins 141 / 170 / 124.
- Not touched: fighting golems and elk alone (about 1 in 6 camp deaths); squads for every tough group cost wins
  before (188 -> 134/256).

## v8: Cassi & Issac gold (all tried and dropped, 2026-11-13)

Cassi & Issac earn 287 / 377 gold per 1,000 rounds in v8's pools (`v8g-*`), against Marcella 1,531 and VV 1,842.
They attack camps on 15-16% of their turns and land as many last hits as Vendetta, but capture half as often
(last in the capture order). They die 1.96 times per 1,000 rounds (the others 0.5-0.8), 89% to champions, a
median 10 tiles apart. Mite's pair is as poor (240 / 340 a game). Tried in order, each over the five pools
(v7 and v6 both sides, CB), against the baseline of 138 / 170 / 125 wins and team gold 5,614 per 1,000 rounds:

| Try | Cassi / Issac gold per 1,000 rounds | C&I deaths per 1,000 rounds | Wins vs v7 / v6 / CB | Team gold |
|---|---|---|---|---|
| 1a, Cassi takes Issac's target (`ci-ci1a-*`) | 155 / 386 | 1.84 | 107 / 162 / 126 | 5,350 |
| 1b, recall at 60% and fight from 65% (`ci-ci1b-*`) | 285 / 363 | 1.63 | 133 / 164 / 124 | 5,574 |
| 1a + 1b (`ci-ci1ab-*`) | 148 / 366 | 1.53 | 114 / 143 / 125 | 5,308 |
| 2, catch-up captures: a C&I 300 gold of items behind the richest squad mate keeps the capture (`ci-ci2-*`) | 568 / 706 | 1.84 | 114 / 146 / 123 | 5,260 |
| 3, a C&I that far behind scores cluster groups x2 and joins no party (`ci-ci3-*`) | 358 / 428 | 1.97 | 122 / 165 / 124 | 5,625 |
| 4, steps 2 + 3 (`ci-ci4-*`) | 526 / 614 | 1.87 | 130 / 157 / 125 | 5,456 |

- Pairing makes Issac take every shared capture, so Cassi's gold halves.
- Moving rewards off Marcella and VV costs more team gold than the pair gains (their passives multiply it), and
  wins fall.
- The linked caution (1b) cuts C&I deaths 17% without costing wins, but doesn't raise their gold.
- Allies' `item_count()` is readable in the real engine when in sight (checked on 00expanse / 02fields).
- v8 stays as committed in `b85540b`.

## v8: the herd rally (platform match 01a1d718, 2026-11-13)

Lost 0-1120 on 00stampede (v8 live) to "the uncancelables" (HoR, Marcella, VV, Vendetta, Ryth). Every gem there
is in one herd (6 elk, 10 gem clusters, 4 gold clusters: 160 gems, respawn 60) in the east middle; the rest is
gold clusters (each side's row of 40-gold pairs, two contested 80-gold groups in the west middle).

**Why we scored 0 (fixed).** From round 500 the herd rule sends the whole team, and `wait_for_squad` holds each
champion out of reach until every living body (six: Cassi and Issac are two) is within 8 tiles and in sight. That
never happened: in rounds 500-1,169, 994 of our turns within 10 tiles of the herd and not one hit, at most 5 bodies
there at once (3 rounds). Nobody touched the herd before round 1,172; then the opponent took it 7 times out of 7.
The same locally: `v8g-v8-vs-v7` / `v8g-v7-vs-v8` had 0 herd hits and ~800 waiting turns in rounds 500-1,099.
v8 now goes in at a herd with four bodies near (`RALLY_SQUAD`; altar gates and monolith herds still wait for the
whole team, and the herd stays the whole team's target, so the rest join as they come).

| Five pools (wins vs v7 / v6 / CB, gem margin) | Herd maps (00stampede, 00pilgrimage, 01starvation, 15 games) |
|---|---|
| before (`rally-base-*`): 140 / 173 / 125, +148.9k | won 10, herd captures 40-27, gem margin +3.6k, 8,130 turns waiting by the herd in rounds 500-1,099 |
| four bodies (`rally-A-*`, kept): 140 / 169 / 125, +150.8k | won 11, herd captures 53-15, +6.5k, 7,057 turns waiting |
| + a wounded herd needs a pair (`rally-AB-*`, dropped) | won 11, herd captures 54-19, +4.7k, 6,961 turns waiting |

On 00stampede the first herd hit came at rounds 541-715 (before 557-1,188) and the first capture at 688-1,054 in
four of five games (before 828-1,395). Deaths to camps over the five pools: 626 (before 620).

**How the opponent played** (not copied, recorded for later):
- Opening: Ryth alone cleared their row; the other four held the two contested gold groups (48% of their turns,
  standing by them between respawns) and won the fights there: 38 captures before round 1,170, ours 0.
- Gold 1,184 / 586 at round 200, 8,002 / 2,991 at round 1,170 (before any gems), 17.3k / 5.6k at the end. Items:
  Treasure, Jungle (all five by round 415), Monster, Durability, then Bruiser stacking (their VV: 28 Bruiser of
  Strength). Per hit their VV did 220 before round 1,170 and 425 after (ours 67 / 135), their Vendetta 125 / 281
  (ours 65 / 139); the others hit about the same. Their fights are not better played, they have three times the
  stats.
- Herd: first VV and Ryth alone (39 rounds), then 3-4 champions on the respawn round (5 of 6 times), ~25 rounds to
  clear; VV or Marcella carried each bag 25 tiles to the centre altar, never intercepted.
- Their VV hunted alone in our farming row: 10 kills, 0 deaths, 908 damage taken all game; dash in, then attack,
  reset, attack (425-650 a hit). Our victims were alone, mid-recall, and never hit back.
- Considered and not chosen (2026-11-13): holding the herd for its respawn like a prize, Jungle as the first
  emblem on herd maps, holding the contested middle gold groups in the opening.

## Where v8 differs from Mite (next suggested improvements)

In rough order of expected gain. Each one is Mite behaviour from the analysis files, not a tweak aimed at v4.

1. **Too few captures and too much walking.** 6.3 captures per 100 rounds against 9.2; 71 walking turns per
   capture against 41. Spawn to camp legs take 23 turns against 13.5, and champions stand at camps for 15.6 turns
   per capture against 7.3 (waiting for respawns, or for a squad mate). The first capture comes at round 155
   against 109: later than the old one-claim v5 (106), so the paired openings are slow to start. Look at where
   the standing and walking go (`legs.py`, `waste.py`) before changing anything; Mite's squads form without
   costing it captures.
   Re-measured on v6 (`table1.py` / `legs.py` / `legdist.py` on `retreat-final`, Mite's 42 maps; Mite / v6 vs CB /
   v6 vs v5): captures per 100 rounds 9.0 / 6.5 / 5.8; walking turns per capture 41.6 / 64.2 / 71.6; camp-attack
   turns per capture 17.4 / 22.3 / 22.4; standing at camps per capture 7.3 / 10.9 / 11.7, on our spawn 1.1 / 3.0
   / 2.9. The biggest single piece is the walk from the spawn to a camp: 14.2 / 27.8 / 31.2 walking turns per
   capture. The groups are not further away (shortest walk quartiles 10/16/24 tiles for both), but a v6 leg takes
   26-28 turns against 15.8, and 17-21% of v6's legs stop for 4+ turns and then walk on somewhere else (Mite 4%).
   Instrumented (a debug copy over the pool): the main standing is next to a target that is still respawning
   (3.8% of alive turns; 60% of the time we knew when we chose it, 40% we found out on arrival); after 5 such
   turns `farm_camps` counts the champion as stuck, bans the group for 20 rounds and it walks elsewhere.
   `choose_target` also drops such a target every turn and re-scores (31,000 drops over the pool, 12,000 onto
   another group).
   Tried and dropped (wins both sides against v5, before: 191/256, gem margin +58k, CB 124/128):
   - keep the target unless its respawn turns out later than we knew: 183/256, +49k; walking per capture unchanged.
   - wait next to any respawning target (respawn within 60 rounds) instead of giving up after 5 turns: 139/256.
   - the same plus quick side trips while it respawns: 147/256.
   - never pick a group we would have to wait more than 4 turns at (prizes excepted): 186/256, +52k, CB 123.
   So the 5-turn give-up is not the problem to fix on its own. Untried: sharing captures between teammates (2 spare
   shared-memory bytes) so nobody walks to a group a teammate just took (the 40% found out on arrival, about 1.6%
   of alive turns); Mite's own rule for which group to visit next is not known from the replays.
2. **Squads don't cut camp damage yet.** 375 damage taken per 1,000 dealt against Mite's 221, and 2.5 deaths to
   camps per 1,000 rounds against 0.77 (v6 now: 1.34 against v5 locally, 1.03 against CB, after stepping out of
   camp reach to recall, see "Going home"). Mite's ranged champions stand behind a melee one (section 7: Cassi is hit
   on 18% of elk attack turns, ours 46%); v5 has no squad roles (section 9 item 3). Melee in front, ranged at
   range 3 behind it; Cassi and Issac kept together. (The 46% is v5 before squads; not re-measured.)
   Re-measured (v6 against v5 locally / Mite's 42 distinct replays): camp damage taken per 1,000 dealt 357 / 214,
   and it is every champion, not the ranged ones: Vendetta 327-343 / 172, Marcella 452 / 240, Vesper Vale 247 /
   121, Cassi 231 / 144. Ranged champions already hit from 2-3 tiles like Mite's (87% / 79% of their camp attack
   turns) and are hit on 33% of their attack turns in a party (Mite 22%); melee on 75-81% (Mite 65-73%).
   Tried and dropped: a ranged champion in a squad waits (up to 8 turns) for a melee mate to stand next to a
   sleeping group before waking it. Ranged hits in a party 33% -> 28%, but camp damage per damage dealt barely
   moved (357 -> 354) and wins went 193 -> 189/256 (gem margin +55k -> +46k). The gap is more likely kill speed
   and items (Mite has 4.5 emblems by round 200, Jungle among them; we have far less gold by then, item 4).

3. **Back late when a camp respawns.** (Prize groups are now held, see "Prizes"; the rest is unchanged and not
   re-measured.) Only 17-19% of returns are within 20 rounds of the respawn (Mite 39%), and
   we take 41% of the possible captures of the groups we farm (Mite 53%). Respawn times are known only by the
   champion that saw them, and targets are re-scored every 25 rounds. Keep a schedule of respawns and be there,
   clusters first (section 9 item 4).
4. **Gold turns into items late.** 708 gold by round 200 against 1,170 follows from items 1-3, but trips home are
   also fewer (0.82 against 1.07 per 100 champion-rounds) and later (80% with over 55% health missing, Mite 53%).
   Mite's trick of starting a recall at the end of every turn and cancelling it at the start of the next is now
   done (see "Going home"). (Going home for gold alone at 150 measured no better and was left out.)
   Re-measured on v6 (per champion, median game; Mite / v6 against v5 / v6 against CB): gold earned by round 200
   175 / 113-121 / 125, spent 151 / 66-75 / 78; emblems by round 200 0.80 / 0.29-0.32 / 0.37; first emblem round
   210 / 308-333 / 283. On Mite's maps Mite comes home with a median 53 gold and 10-21% of its visits healthy
   (<25% missing) with 60+ gold; v6 with 20 gold and 1-3% such visits. So most of the gap is gold earned (about
   70% of Mite's: item 1), the rest is shopping later.
   Tried and dropped: also go home when the gold on hand finishes the emblem being built (Mite: "home when the gold
   finishes an emblem", section 9 item 6). Spending by round 200 rose to 90-106, emblems to 0.44-0.52, the first
   emblem came 35-45 rounds sooner, but wins went 191 -> 188/256 (gem margin +58k -> +55k) and CB 124 -> 123: no
   gain worth leaving the current behaviour for.
5. **Champion fights.** (Even fights are now taken, see "Fighting".) We outnumber the enemy in 42-44% of contact
   turns (Mite 62%; v6 against v5 locally 49%): numbers come from squads, not the fight rule. Half our deaths to
   champions are still without hitting back, most of them Cassi and Issac (linked deaths, the two farm apart; Mite
   keeps them only a little closer, median 8 tiles against our 12). Locally v6's pair now dies to champions about
   as often as Mite's (1.29-1.52 a game against 1.56), and collects and banks a little more than Mite's.
   Focus fire is in (see "Fighting") but only reaches 69-74% of rounds on one target against Mite's 77%; Mite also
   chases one enemy for as long as it takes (00quarry: eight rounds), where we never chase more than 4 tiles or
   into the enemy third. Tried and dropped (wins v6 / v5 / CB, both sides, against the current 174 / 218 / 125):
   following the enemy we hit in the last 3 rounds as far as we see it (8 tiles) and into the enemy third, as long
   as the fight stays even, 174 / 208 / 125 (gem margin against v6 +44.4k -> +38.8k); more kills (v5 pools 1,450
   -> 1,731) but more deaths to champions (v6 pools 1,553 -> 1,756). The same without entering the enemy third,
   179 / 200 / 125. The full chase, but given up (backing off) as soon as any other enemy is within 8 tiles of us,
   unless the chased enemy and the newcomers together have less health than we do (allies not counted): 136 / 198
   / 121, gem margin against v6 +3.6k; kills against v6 1,518 -> 1,079, deaths to champions 1,553 -> 1,750. It
   overrides the even-fight rule in most fights (two enemies nearly always outweigh one champion), so we turn our
   back on 2v2s and get hit on the way out. Replays `zzchase-*`, `zzchase2-*`, `zzchase3-*`; kills and deaths from
   `replays/analysis-tools/v7/kd.py`. Dashes are almost never used on champions (0-8% against 16-25%) and VV's reset only
   on 9% (28%). Section 9 item 7 is only partly done.
6. **Bank before contested areas** (section 9 item 8): measured after the even-fights change and no longer a gap,
   so not built. Against v5 locally (both sides) 21-22% of v6's deaths to champions carry 15+ gems (Mite 23% in
   the 42 distinct Mite replays; 17% in the analysis), v6 loses 37-51 gems a game to champions (3.6-5.0% of what it
   collects; Mite 46, 4.4%), and only 9-16 a game walking a 15+ bag towards an altar. v6 even enters the middle
   with smaller bags than Mite (15+ gems on 25% of entries, Mite 38%). The platform's 24-34% was v5 losing fights.
   Letting Marcella carry gems home is also not done.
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

## Lost replays (2026-11-11)

A mistyped shell loop deleted `replays/` (git-ignored, no backup). Gone: `platform-v5`, `platform-v6-*`,
`mite-wins`, every reference run listed in `CLAUDE.md` before v7, the map layouts and the per-table scripts of
`replays/analysis-tools/farming` (`table1.py`, `legs.py`, `visits.py`, `respawn.py`, `pvp.py`, `casts.py`,
`capturer.py`, `party.py`, `waste.py`, `compare.py`...). The numbers quoted in this file and in the analysis files
were measured before that and stand; they can't be re-derived until the data is back.

Restored or re-made: `replay_actions.py`, `farming/track.py`, `farming/campmap.py` (from the session transcript),
the v7 reference pools, and `replays/analysis-tools/v7/` (the scripts and cached results behind the v7 analysis:
`feat7.py`, `deathwin.py`, `contact.py`, `flee.py`, `mite20.py`, `m1.py`-`m8.py`, `ev.py`, `*.pkl`).

To get the rest back: `scripts/scrape_version.py --version 6` (and `5`) and
`scripts/scrape_wins.py --team ee83f5e5-bcad-4923-86b4-b79ea6083d2e --out replays/mite-wins` download the
platform games again if the platform still serves them; the local runs are deterministic and can be re-run with
`scripts/run_matches.py`; the layouts need the throwaway draft bot that prints `ROW` / `CAMP` lines
(see `farming/track.py`).
