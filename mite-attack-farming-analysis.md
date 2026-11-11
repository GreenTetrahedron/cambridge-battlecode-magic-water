# Mite: how it attacks and farms, and what nautilus-v5 is missing.

`mite-analysis.md` was written from the match summaries (JSON), which only say who received a reward.
This file uses the **action logs inside the replays**: every move, attack, cast, tribute and purchase of
every champion, in 114 Mite wins. It compares them with nautilus-v5 playing the same maps.

## TL;DR: why Mite is so much better

Mite earns **43% more gold and 45% more gems per round** than v5 does against CB (a weak bot), and 1.9
times the gold v5 earns against v4. By round 50 it already has nearly twice our gold. The reasons, largest first:

1. **They kill monster camps in pairs and trios, and one champion takes the whole reward.**
   67% of Mite's attack turns on an elk have a second Mite champion hitting the same group (v5: 28%).
   When the camp dies the helpers walk on and one champion stands on the tile, so the reward is not split.
   `mite-analysis.md` read this as "one champion per camp", and v5 was built on that. It is wrong for fights.
2. **The reward goes to the two champions whose passives multiply it.** Marcella (2 gold per gem she
   tributes) takes the capture 76% of the time when she is in the fight, Vesper Vale (+33% gold) 64%,
   Cassi 5%. Mite turns 100 gold of camp rewards into 161 gold earned; v5 into 127–150.
3. **They open on the richest groups and are back when a camp respawns.** Their first three captures are
   worth 169 gold; ours 97. A camp is re-taken a median of 27 rounds after it respawns; ours 51.
4. **They walk straight.** For the same 18-tile trip from spawn to a camp v5 travels 25–27 tiles and Mite 21.
   Most of our extra walking happens with an enemy in sight: v5 dithers, Mite carries on.
5. **They take a third less damage from camps**, because the camp only hits the nearest champion and a
   pair kills twice as fast. Mite loses 0.8 champions per 1,000 rounds to camps; v5 loses 1.9–2.1.
6. **Gold becomes items early.** By round 200 Mite has completed 4.5 emblems; v5 has 1.2.
7. **In champion fights they have the numbers and use their abilities.** Mite outnumbers the enemy in 62%
   of contact turns (v5: 41–45%) and casts in about 20% of them (v5: 6–12%).

Section 9 lists what to change in v5, in order.

---

## 0. Data and method

| | |
|---|---|
| Mite | 114 wins on 42 maps (`replays/mite-wins`), ranked ladder games, Mite's side only |
| Mite's opponents | the losing side of the same games |
| v5 vs CB | current v5 against CB on the pool (`replays/v5-vs-CB`, 115/128 wins) |
| v5 vs v4 | current v5 against v4 (`replays/v5-final-vs-v4`, 76/128 wins as team A) |

- Every number is an **average over the maps Mite played** (each map counts once, however many games it
  has), so v5 and Mite are compared on the same maps. Maps where a side hardly captures are left out of
  the ratio tables (00reverse-spiral, 03ultrastarvation, 04compass), so a table covers 39 to 42 maps.
- A **capture** is a camp group's reward being collected. A **visit** is a run of attacks on one group.
- **Value** is gold + 5 × gems, the weight v5's scoring uses.
- Positions come from the logged moves, dashes and teleports. Which group a camp belongs to comes from
  where its attackers stood. Health is not in the data; missing health is read from the healing at spawn.
- Scripts: `replays/analysis-tools/farming/` (one per table; see its README).

---

## 1. Size of the gap

| Per 100 rounds, whole team | Mite | Mite's opponents | v5 vs CB | v5 vs v4 |
|---|---|---|---|---|
| Gold earned | 859 | 450 | 599 | 451 |
| Gems collected | 147 | 79 | 102 | 87 |
| Gems banked | 131 | 57 | 87 | 78 |
| Captures | 9.2 | 5.8 | 8.0 | 7.3 |
| Value per champion-turn alive | 3.07 | 1.87 | 2.17 | 1.67 |
| Rounds to finish | 880 | | 1,249 | 1,325 |

The gap is there from the first minute and widens:

| Team total by round | 50 | 100 | 200 | 300 |
|---|---|---|---|---|
| Gold earned, Mite | 207 | 468 | 1,125 | 1,826 |
| Gold earned, v5 vs CB | 110 | 256 | 635 | 1,031 |
| Gold spent, Mite | | 300 | 917 | 1,614 |
| Gold spent, v5 vs CB | | 107 | 365 | 721 |
| Emblems completed, Mite / v5 | | | 4.5 / 1.2 | |

How a champion's turns are spent (share of turns alive):

| | Mite | v5 vs CB | v5 vs v4 |
|---|---|---|---|
| Attacking camps | 24.5% | 20.1% | 18.9% |
| Attacking champions | 3.0% | 2.8% | 2.1% |
| Walking | 54.2% | 55.1% | 59.0% |
| Standing (capture, tribute, recall, waiting) | 18.2% | 22.0% | 20.0% |

Both teams walk more than half the time. Mite gets more out of the same walking: **41 walking turns per
capture against our 48–56** (section 5), and more value per capture (sections 2–4).

---

## 2. Camps are fought in pairs and trios

Share of a team's camp-attack turns in which **another champion of the team hits the same group that round**:

| Group | Mite | v5 vs CB | v5 vs v4 |
|---|---|---|---|
| Gold clusters | 12% | 4% | 5% |
| Gem clusters | 22% | 5% | 5% |
| One wolf (with or without clusters) | 38% | 9% | 11% |
| Two or more wolves | 59% | 23% | 22% |
| One elk | 67% | 28% | 28% |
| Elk pack | 64% | 39% | 34% |
| Golem | 68% | 18% | 39% |
| Monolith | 91% | 33% | 15% |

Clusters are taken alone. Anything that fights back is usually taken together, a third of the time by
three or more (elk: 35% of attack turns have three Mite champions on it; v5: 4%).

**They arrive together.** In a party fight the second champion's first hit comes a median of 3 rounds
after the first (v5: 7). Off the spawn, a Mite champion has a teammate within 3 tiles 51% of the time; a v5
champion 32%. The commonest pairs are Cassi with Issac, and Heart of Ruin with Vendetta, Issac or Marcella.

**One champion takes the reward.** For captures of monster groups:

| | Mite | v5 vs CB |
|---|---|---|
| Fought by 2+ champions, reward to one | 54% | 21% |
| Fought by 2+ champions, reward shared | 9% | 12% |
| Fought by one champion | 37% | 67% |

Champions who had hit an elk in the 40 rounds before its capture: one 22%, two 28%, three 22%, four or
more 27% (v5: 47 / 35 / 12 / 3). Yet the elk's reward is shared in only 13% of Mite's captures (v5: 24%;
elk packs 23% against 48%). The rules split a reward among the allies standing on the group's tiles when
the capture finishes, so Mite's helpers simply are not there: after their last hit, a helper's first hit
on another group comes a median of 15 rounds later.

This is where `mite-analysis.md` went wrong. "95% of captures are made by a single champion" is true of
who *receives* the reward, and v5's one-claim-per-group farming was built on it. The fights are shared.

**Why it pays.**
- Two champions kill in half the time, and the capturer's five turns on the tile overlap with the helper
  already walking to the next camp.
- A camp hits only the nearest champion, so the damage per champion halves (section 7).
- Nothing is lost: the reward is not split.

---

## 3. The reward goes to Marcella and Vesper Vale

In party fights with one capturer, the chance each champion is that capturer when it took part:

| Marcella | Vesper Vale | Vendetta | Heart of Ruin | Issac | Cassi |
|---|---|---|---|---|---|
| 76% | 64% | 35% | 30% | 13% | 5% |

It is not the champion that landed the kill (52%), arrived first (40%) or hit it most (46%). It is a fixed
order by champion:

- **Marcella** gains 2 gold per gem she tributes, so a gem in her bag is worth more. She tributes 25% of
  Mite's gems (v5: 12–14%) and captures half of the golems.
- **Vesper Vale** gains 33% more gold. She captures 30% of the table gold Mite takes (v5: 17%), and 46%
  of the elk packs.
- **Cassi and Issac** die together and lose both bags, so they almost never carry the reward.

Gold earned per game by champion (Mite's games are 911 rounds on average, v5's 1,279):

| | Vesper Vale | Marcella | Vendetta | Heart of Ruin | Issac | Cassi |
|---|---|---|---|---|---|---|
| Mite | 2,694 | 2,310 | 1,167 | 858 | 425 | 281 |
| v5 vs CB | 2,102 | 1,199 | 1,432 | 1,469 | 734 | 693 |

The team total grows with it. Gold actually earned for every 100 gold of table rewards captured:
**Mite 161, v5 vs CB 150, v5 vs v4 127** (the rest is Vesper Vale's bonus, Marcella's tribute gold, emblem
bonuses and 100 gold per champion kill). The gold also lands on two champions that hit harder for it: against
wolves Mite's Vesper Vale deals 137 damage per attack turn and ours 85; Marcella 108 against 72.

---

## 4. What they farm, and when

**Richest groups first.** The same number of captures is worth far more in Mite's opening:

| By round | Groups captured (Mite / v5) | Camps in them | Table gold in them | Table gold per group |
|---|---|---|---|---|
| 50 | 3.0 / 2.6 | 7.4 / 5.5 | 169 / 97 | 72 / 35 |
| 100 | 7.0 / 5.5 | 18.0 / 12.4 | 368 / 206 | 66 / 50 |
| 200 | 15.3 / 11.7 | 40.4 / 28.0 | 852 / 489 | 69 / 53 |

Mite starts on groups with several camps (a wolf with gold clusters, a row of clusters). v5 starts on
whatever scores best per turn for one champion, which is often a single cluster.

**Back when it respawns.** Rounds between one capture of a group and the next, beyond its respawn time
(this includes killing and capturing it again):

| Group | Mite, median | v5 vs CB, median | Back within 20 rounds of the respawn (Mite / v5) |
|---|---|---|---|
| Gold clusters | 20 | 29 | 51% / 39% |
| Gem clusters | 16 | 34 | 56% / 30% |
| One wolf | 36 | 67 | 26% / 4% |
| One elk | 29 | 72 | 29% / 8% |
| Elk pack | 44 | 98 | 13% / 2% |
| All groups | 27 | 51 | 39% / 20% |

On 00anvil a Mite game starts on the three gold-cluster groups at rounds 4, 5 and 13 and again at 64, 68
and 76 (respawn is 50 rounds). The v5 game starts on two of them at rounds 5 and 8, and on the first again
at round 98.

**Per visit, by group** (Mite / v5 vs CB):

| Group | Share of captures | Share of value | Attack turns per visit | Damage taken per 1,000 dealt | Visits ending in death |
|---|---|---|---|---|---|
| Gold clusters | 24% / 23% | 6% / 7% | 2.5 / 3.3 | 13 / 35 | 0.6% / 0.4% |
| Gem clusters | 16% / 15% | 7% / 8% | 2.6 / 3.7 | 69 / 16 | 1.2% / 0.9% |
| One wolf | 24% / 28% | 16% / 20% | 8.4 / 12.5 | 131 / 193 | 1.5% / 1.7% |
| Wolf pack | 11% / 12% | 13% / 14% | 11.0 / 14.3 | 147 / 220 | 2.5% / 2.4% |
| One elk | 17% / 16% | 27% / 27% | 9.4 / 10.2 | 253 / 463 | 0.6% / 2.2% |
| Elk pack | 7% / 6% | 20% / 18% | 11.4 / 10.8 | 287 / 525 | 2.7% / 5.0% |
| Golem | 1% / 1% | 5% / 3% | 10.9 / 7.1 | 476 / 799 | 2.1% / 7.0% |
| Monolith | 1% / 0% | 6% / 2% | 15.7 / 8.1 | 302 / 557 | 4.0% / 12.7% |

The mix of camps is the same as ours. The difference is how many visits fit in a game (Mite makes about
50% more visits per round) and what each one costs in health.

---

## 5. Walking

Walking turns per capture, by leg (39 maps):

| Leg | Mite | v5 vs CB | v5 vs v4 |
|---|---|---|---|
| Spawn to camp | 14.4 | 17.7 | 18.5 |
| Camp to camp | 12.7 | 10.0 | 14.1 |
| Camp to altar and back | 6.5 | 9.6 | 11.5 |
| Camp to spawn (before a recall lands) | 3.8 | 5.6 | 5.9 |
| Other (to a death, spawn to altar) | 3.8 | 5.4 | 5.9 |
| **All** | **41.2** | **48.3** | **55.9** |

Mite's camps are no closer than ours. Its champions get there in fewer steps:

| | Shortest walk (tiles) | Tiles travelled | Travelled / shortest | Walking turns | Standing turns on the way |
|---|---|---|---|---|---|
| Spawn to camp, Mite | 18.4 | 20.8 | 1.13 | 18.0 | 2.3 |
| Spawn to camp, v5 vs CB | 18.5 | 25.3 | 1.37 | 21.4 | 4.1 |
| Spawn to camp, v5 vs v4 | 18.3 | 26.6 | 1.46 | 22.2 | 3.8 |
| Camp to camp, Mite | 14.3 | 13.6 | 0.95 | 11.7 | 2.5 |
| Camp to camp, v5 vs CB | 14.4 | 17.9 | 1.25 | 15.5 | 5.2 |
| Camp to camp, v5 vs v4 | 14.6 | 21.7 | 1.49 | 18.6 | 5.2 |

Dashes are not the reason: both teams dash on about 14% of walking turns. The extra tiles are detours.
Tiles travelled divided by the shortest walk, by what happened on the way:

| On the way | Share of legs (Mite / v5 vs v4) | Mite | v5 vs CB | v5 vs v4 |
|---|---|---|---|---|
| Nobody near | 43% / 32% | 0.90 | 1.19 | 1.22 |
| Hit by a camp | 16% / 15% | 0.94 | 1.14 | 1.14 |
| An enemy within 8 tiles, no damage either way | 29% / 40% | 1.06 | 1.33 | 1.45 |
| Fought or was hit by a champion | 12% / 13% | 1.81 | 2.13 | 2.75 |

(A ratio under 1 is possible: ranged champions stop three tiles short of the camp, and a teleport skips tiles.)

- **With an enemy in sight Mite keeps walking** (1.06). v5 backs off, steps in again and loses a third to a
  half of the trip. Against v4 this is 40% of our legs.
- **With nobody near v5 still walks 20% further** and stands one to two turns longer per leg: targets change on
  the way, and champions wait next to camps that have not respawned.

---

## 6. Going home

| | Mite | v5 vs CB | v5 vs v4 |
|---|---|---|---|
| Spawn visits per 100 champion-rounds | 1.07 | 0.71 | 0.72 |
| Rounds between visits, median | 67 | 79 | 84 |
| Missing health on arrival, quartiles | 31% / 58% / 76% | 60% / 68% / 84% | 58% / 65% / 78% |
| Visits with under 10% health missing | 10% | 1% | 2% |
| Walking turns from the last camp until home | 4.9 | 10.2 | 10.8 |
| First shop visit, mean round | 160 | 219 | 238 |

- **Mite goes home 50% more often and in every state of health.** A quarter of its visits are with less
  than a third of its health missing, and one in ten is a pure shopping trip. v5 goes home only when it is
  below 45% health, so 86–90% of its visits are with more than 55% missing.
- **It gets home sooner.** Mite ends every turn by starting a recall and cancels it at the start of the
  next one, so a decision to go home is already one tick in. It recalls from where it stands; v5 walks
  ten turns first, because any awake camp or visible enemy within reach blocks our recall.
- **More trips, but each one is short.** A Mite champion is back at a camp 13.5 walking turns after
  leaving the spawn; ours takes 20.8.

---

## 7. Why they rarely die to camps

Deaths per 1,000 rounds, whole team:

| | Mite | Mite's opponents | v5 vs CB | v5 vs v4 |
|---|---|---|---|---|
| To camps | 0.77 | 1.21 | 1.87 | 2.14 |
| To champions | 5.75 | 12.55 | 5.26 | 2.70 |
| Camp damage taken per 1,000 dealt | 221 | 246 | 349 | 366 |

v5 does not die more often than Mite overall. It dies **2.5 times as often to camps**, and takes 60% more
camp damage for the same damage dealt. The party is the reason:

| Attack turns on which the attacker was hit | Mite | v5 vs CB |
|---|---|---|
| One wolf | 62% | 81% |
| One elk | 43% | 70% |
| Golem | 41% | 73% |
| Vesper Vale on an elk | 31% | 65% |
| Cassi on an elk | 18% | 46% |

Mite's damage taken per attack turn on an elk is 36 alone and 16 in a party. The ranged champions stand
behind a melee one and are hit less than half as often as ours. Earlier items help too: Jungle (30% less camp
damage) is usually among the 4.5 emblems Mite has by round 200.

Ability use on camps is about the same as ours (attack resets on 17–22% of attack turns, Heart of Ruin's
stunning dash on 15%). That is not where the difference is.

---

## 8. Champion fights

Turns with an enemy champion within 5 tiles:

| | Mite | Mite's opponents | v5 vs CB | v5 vs v4 |
|---|---|---|---|---|
| More of us than of them (within 5 tiles) | 62% | 52% | 45% | 41% |
| Even | 28% | 32% | 45% | 50% |
| Outnumbered | 10% | 15% | 9% | 9% |
| Turns with a cast | 19–23% | 17–19% | 6–12% | 8–15% |
| Outnumbered: attacks / steps away | 39% / 29% | 31% / 40% | 22% / 37% | 18% / 41% |
| Dies within 10 rounds when outnumbered | 11.6% | 29.5% | 13.0% | 9.7% |
| Deaths while carrying 15+ gems | 17% | 12% | 30% | 32% |

- **Numbers come from the squads.** Mite does not gather to fight; it is already in pairs and trios.
- **Abilities are used in fights.** Share of champion-attack turns with a cast, Mite / v5 vs CB:

| | Mite | v5 vs CB |
|---|---|---|
| Vesper Vale: attack reset / dash | 28% / 16% | 8% / 0% |
| Vendetta: attack reset / dash | 26% / 25% | 25% / 9% |
| Heart of Ruin: shield / stunning dash | 14% / 23% | 3% / 5% |
| Cassi: damage / stun | 21% / 12% | 5% / 3% |
| Issac: attack reset / dash | 24% / 17% | 7% / 1% |

- **They bank before they fight.** A Mite champion that dies to a champion is carrying 15 or more gems
  17% of the time; ours 30%.
- Mite kills 10.4 champions a game and loses 4.2 to champions. 34% of its kills are within 10 tiles of the
  enemy spawn, 13% within 10 of its own.

---

## 9. What v5 should change, in order

What v5 does today is in brackets.

1. **Fight monster groups as a squad, capture alone.** [One claim per group; a second champion joins
   only when the group is too tough for one; everyone on the tile shares.] Send two or three champions to
   any group with a wolf, elk, golem or monolith, keep clusters solo, and when the group dies have one
   champion capture while the others leave for the next group.
2. **A fixed capture order: Marcella, Vesper Vale, Vendetta, Heart of Ruin, Issac, Cassi.** [Whoever
   stands there.] The highest in the order that is in the fight stays; the rest step off the group's
   tiles before the capture finishes.
3. **Squads by role.** Pair a melee champion with a ranged one, with the melee one nearer the camp.
   Cassi and Issac stay together.
4. **Score groups by total reward, and schedule respawns.** [Value per turn for one champion, re-scored
   every 25 rounds.] Open on the richest groups in reach. Keep each farmed group's respawn round and be
   there when it comes back, clusters first (they cost two or three hits and no health).
5. **Walk straight.** [Backs off whenever outnumbered with an enemy within 5 tiles; a champion that
   sees an enemy re-decides every turn.] Only react to an enemy that can actually reach us this turn or
   next, and keep the target until it is taken or gone.
6. **Go home on gold as well as on health, and recall sooner.** [Home at 45% health; home for gold only
   when there is nothing to farm.] Go home when the gold on hand finishes an emblem or buys several
   shards, especially before round 200. Start a recall at the end of every turn and cancel it at the
   start of the next, as Mite does.
7. **Cast in champion fights.** [Resets and dashes are used on camps and while walking, rarely on
   champions.] Use the attack reset, dash, shield and stun whenever a champion is the target.
8. **Bank before walking into a contested area**, and let Marcella carry the gems home when she is near.

Items 1–3 are one change and the largest one: it is behind the faster kills, the lower damage, the
numbers in fights and the gold funnel. Items 4 and 5 are independent of it and smaller.

---

## 10. Caveats

- Mite's games are wins against ladder teams; ours are against CB and v4. Mite's rates against a
  stronger field are still higher than ours against a weaker one, so the direction is safe, but the size
  of each gap would change against the same opponents.
- v5 has one game per map per opponent, and games are chaotic. The tables average 39–42 maps.
- The capture order in section 3 is what the data shows; the rule Mite actually uses is not visible.
- Why Mite's champions end up together is not visible either (a shared target, a leader, or the draft
  plan). The logs show that they do, not how it is decided.
- Mite sets a turn priority for its champions many times a game. What it encodes was not worked out.


## 10. Twenty games turn by turn: the order of actions inside a turn (2026-11-11)

Twenty Mite wins on twenty maps (00dunes, 00eight, 00lost-world, 00quarry, 00reverse-spiral, 00road-of-riches,
01concentrated-wealth, 01hooks, 01starfish, 02arena, 02the-pond, 03colosseum, 03membrane, 04bridges, 04compass,
04wilds, 01corridors, 00anvil, 04keyhole, 01shortcut), every turn's actions in order, against v7 on the same
maps. `m` walk, `A` hit a champion, `a` hit a camp, `d` dash, `s` attack reset or shield, `c` targeted spell.

**Every turn ends with a recall and starts by cancelling it** (`x ... r`), fights included. The gain: a recall
started after the turn's moves and hits ticks at that turn's end, so when the champion does want to go home next
turn it keeps the recall and lands a turn sooner, having lost no action. v7 now does it when no enemy is within 6
tiles and no awake camp reaches it (`Bot.start_pre_recall`): 78% of its recalls start this way.

**Vesper Vale closes the gap and still shoots.** A ranged champion's walk uses its attack, but a dash is not a walk
and an attack reset gives the attack back:

| Vesper Vale, turns hitting a champion | Mite | v7 before | v7 with `close_in` |
|---|---|---|---|
| stand and shoot (`A`) | 58% | 75% | 66% |
| shoot, reset, shoot (`AsA`) | 12% | 24% | 16% |
| dash in, shoot (`dA`: from 5 or 4 tiles to 3) | 14% | 0% | 11% |
| walk in, reset, shoot (`msA`: from 4 tiles to 3) | 14% | 0% | 7% |
| damage dealt / taken per turn with an enemy within 5 tiles | 71 / 26 | 40 / 31 | 52 / 20 |

Against camps the same: `msa` 6% and `da` 4% of her camp-attack turns (v7 before: 0 and 0; now 5% and 3%). With an
enemy at exactly 4 tiles Mite's Vesper Vale hits on 21% of turns, v7's did on 2%. With an enemy next to her she
stands and shoots on 49% of turns and steps away on 24% (v7: 40% and 41%); Cassi is the opposite (steps away 52%).

**Melee: hit, then step.** With an enemy next to them Mite's melee champions hit on 85-89% of turns: `A` 24%,
walk-then-hit 20%, hit-then-walk 17% (the step is away: distance 1 to 2 on 75-85% of them), `mAsA` 8-14%. They
chase for as long as it takes: on 00quarry Vendetta follows a Marcella for eight rounds along the map edge, `mA`
or `mAsA` every turn, kills her and turns on the next enemy. v7 (after `back_off`) is close: 80-84%.

**Heart of Ruin** opens with the dash onto the target (`dA`, `mdA` from 4-5 tiles) and uses `Ad` to land on
another tile next to the same target for the landing damage; one landing did 590-603 damage in the 00quarry fight
(focus items and the missing-health bonus).

**Focus fire.** In rounds where two or more Mite champions hit champions, 77% of the rounds have them all on one
target (v7: 62%; 67-68% on the full local pools). v7 now marks the enemy it hits in shared memory and the others
hit it first when in range: 69% against v6, 74% against v5 (`replays/analysis-tools/v7/focus.py`).

**Camps.** Melee always at distance 1, ranged at 3 on 81-86% of hits (v7 the same). In mixed groups Mite does
*not* clear monsters first: 21% of its hits there are on clusters while a monster is still being fought (v6 6%,
v7 15%): squad mates split, one on the clusters. After hitting a monster a melee champion's step most often keeps
it next to the monster (1 -> 1) or goes onto a dead camp's tile (1 -> 0).

Scripts: `replays/analysis-tools/v7/mite20.py` and `m1.py`-`m8.py` (they need `replays/mite-wins` and the map
layouts, both lost on 2026-11-11: see `current-similarity-to-mite.md`).
