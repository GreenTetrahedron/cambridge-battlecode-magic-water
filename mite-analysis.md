# Mite: how the #2 team wins

Analysis of **115 Mite wins** (all summaries in `replays/mite-wins/`), with the goal of finding
heuristics we can copy into `bots/nautilus` to reach the top 50.

## TL;DR: Mite's game plan

> **Correction (from the replays' action logs, see `mite-attack-farming-analysis.md`):** point 2 below is
> true of who *receives* a reward, not of who fights. Mite fights monster groups in pairs and trios (67% of
> its attack turns on an elk have a second champion on the same group) and then lets one champion, usually
> Marcella or Vesper Vale, take the whole reward. Clusters are farmed alone.

1. **Fixed draft for each team size.** 5 picks: Vesper Vale > Vendetta > Heart of Ruin > Marcella > Cassi & Issac.
   4 picks: the same without Marcella. 3 picks: Heart of Ruin > Vendetta > Marcella.
2. **Split farming, not a deathball.** About 95% of camp captures are made by a single champion. Five
   bodies farm five different camps at the same time. This is the biggest difference from nautilus.
3. **Farm your own third, take the middle, never farm the enemy third.** Camp utilisation is
   0.44 in their own third, 0.26 in the middle (opponents 0.11), and 0.00 in the enemy third.
4. **Prefer cheap, efficient camps:** gem clusters, then elk, gold clusters and wolves. Monoliths are
   almost ignored, and only taken late (median round about 950).
5. **Bank often and small at the home-side altar.** The median tribute is about 23 gems. 85% of gems
   go to the altar nearest their own spawn, and almost none to an altar on the enemy side.
6. **Shop on every spawn visit and spend everything.** Complete one emblem family at a time on the
   main stat: Jungle, Prospector, Treasure or Monster first, then Bruiser of Health and Durability of Health. No Greed or Power.
7. **Go home early (about 45% HP) and almost never die:** the median is 0 deaths per champion per game.
8. **Fight in the middle, near contested camps, with numbers.** 91% of kills have 2 or more Mite
   champions within 8 tiles. The kill rate climbs from 0.4 to 1.6 per 100 rounds as the game goes on.
9. **Wards on cooldown**, usually in a bush next to the camp being farmed.

The edge is economic, and it compounds. At round 100 Mite is level with its opponents (leading in
only 50% of games). By round 400 it leads in 82% of games, because it earns **2.2x the gold**,
does **2x the camp damage per round**, and makes **2.3x the tributes** of the teams it beats.

---

## 0. Data and method

| | |
|---|---|
| Matches | 115 Mite wins (35 ranked, 80 unranked), all played on 2026-11-05 |
| Context | Taken from Mite's 400 most recent matches, of which they won 318 (80%) |
| Maps | 42 different maps (00anvil 14 games, 00interlock 12, 00quarry 11, 00gem-fields 11, 00dunes 10, the rest 1–3 each) |
| Opponents | BBL 28, NEETCoders 18, Trzy Kwaterki 15, policy wonk 10, Pantheon 9, Nyx 8, print dont int 8, others |
| Map layouts | Dumped from the engine for all maps with a throwaway draft bot (camp groups, altars, spawns, walls). **All 115 map hashes match the platform summaries**, so camp and altar positions are exact. |
| Positions | Taken from events: ward placements (every ~14 rounds per champion, within 2 tiles of the champion), camp clears, captures, kills, deaths and assists. There are no per-round positions. |

Note: `replays/mite-wins/` holds 115 win summaries from several scrape runs, but `index.json`
lists only the 35 from the last run. For this report I re-fetched the metadata for all 115 and
verified each one against the summary's `outcome`. Every one is a Mite win.

---

## 1. Draft

| Champion | Picked | Avg pick slot | Opponents pick it |
|---|---|---|---|
| Heart of Ruin | 100% | 2.7 | 73% |
| Vendetta | 94% | 2.0 | 44% |
| Cassi & Issac | 86% | 4.6 | 39% |
| Marcella | 78% | 3.4 | 77% |
| Vesper Vale | 77% | **1.0** (first pick every time she's picked) | 68% |
| Prism | 2% | | 29% |

Mite never picks Ryth, Stellar, Willow, Ren, Varg or Tavi.

Exact drafts:

| Count | Draft | When |
|---|---|---|
| 62 | VV > Vendetta > HoR > Marcella > C&I | every normal 5-pick map |
| 19 | VV > Vendetta > HoR > C&I | 4-pick maps (00interlock, 01shortcut, 04bowls, 04comb, 00reverse-spiral) |
| 12 | Marcella > Vendetta > HoR > C&I | 4-pick, small, cluster-heavy maps (00quarry, 01hooks) |
| 15 | HoR > Vendetta > Marcella | 3-pick, starved maps (00anvil, 03ultrastarvation) |
| 5 | VV > HoR > C&I | 3-pick small arenas (02arena, 02the-pond, 04compass) |
| 2 | includes Prism | maps that have **only monoliths and gold clusters** (00contest, 03homonoliths) |

The draft is a fixed priority list with a few map-based variants. It doesn't react to the
opponent's picks; picks can't be denied anyway.

**For nautilus:** hard-code one list per team size. This matches 96 of Mite's 115 drafts (83%). Nautilus currently drafts at random.

| Picks | Draft |
|---|---|
| 5 | VV, Vendetta, HoR, Marcella, C&I |
| 4 | VV, Vendetta, HoR, C&I (Mite drops Marcella, not C&I) |
| 3 | HoR, Vendetta, Marcella |

Optional extras: on maps that are only monoliths and gold clusters, swap in Prism. On tiny cluster
maps, Mite sometimes opens with Marcella (4 picks) or VV, HoR, C&I (3 picks).

---

## 2. Shape of a win

| Round | Mite median score | Opponent median | Mite leading |
|---|---|---|---|
| 100 | 15 | 9 | 50% |
| 200 | 92 | 58 | 62% |
| 300 | 169 | 100 | 69% |
| 400 | 275 | 144 | 82% |
| 500 | 369 | 175 | 88% |
| 700 | 564 | 231 | 91% |

- The median game ends at **round 869** (interquartile range 692–1067). 112 of 115 ended by reaching 1000 gems; 3 were tiebreaks.
- The median final score is 1019 to 361. The median margin is 654.
- Team totals, Mite vs opponent: **gold earned per 100 rounds 641 vs 289**; **camp damage per round 103 vs 51**;
  **captures per game 61 vs 37**; **tributes per game 31 vs 14**.

The opening isn't special: the first capture comes around round 18 and the score is level at round 100.
The gap comes from more of Mite's champions being busy hitting camps at any moment, and from that gold
turning into items.

---

## 3. Farming

### 3.1 One champion per camp

*(Rewards only. The fights are shared: see the correction in the TL;DR and `mite-attack-farming-analysis.md` section 2.)*

When a camp's reward is captured, every ally standing on it gets a share. Mite almost never shares:

| Camp type | Captures | Captured solo |
|---|---|---|
| wolf | 2358 | 95% |
| gold cluster | 2038 | 99% |
| gem cluster | 1774 | 97% |
| elk | 1188 | 84% |
| golem | 76 | 79% |
| monolith | 26 | 77% |

Champions do stay loosely near each other. The median distance to the nearest ally is 4–5 tiles:
about 35% of position samples have an ally within 2 tiles, and about 25–30% have no ally within 10.
There are **no fixed pairs**. Every pair of champions is within 4 tiles of each other 28–39% of the
time, and even Cassi and Issac sit a median of 7 tiles apart. There is also **no fixed camp
ownership**: the champion that captures a given camp most often only takes about 50% of that camp's
captures. Champions share one home area and pick targets dynamically.

At the start, champions go to different camps. The most common pattern is 5 distinct first targets
across 6 champions. 63% of first clears are one of the 3 camps nearest the spawn.

### 3.2 Where they farm

Camp utilisation is captures ÷ (rounds ÷ (respawn + 8)); 1.0 would mean the camp is taken on every respawn. The map is split into thirds by walking distance from each spawn.

| Zone | Mite | Opponent |
|---|---|---|
| Own third | **0.44** | 0.00 |
| Middle | **0.26** | 0.11 |
| Enemy third | **0.00** | 0.32 |

Mite **never farms in the enemy third**. It owns its third and out-farms the opponent in the middle
by more than 2x. Over the game it slowly pushes forward:

| Phase | Captures in own half | Middle | Enemy half |
|---|---|---|---|
| rounds 0–150 | 87% | 10% | 3% |
| 150–400 | 79% | 15% | 6% |
| 400–800 | 69% | 21% | 10% |
| 800+ | 64% | 16% | 20% |

### 3.3 What they farm

Utilisation by camp type:

| Type | Overall | In own third |
|---|---|---|
| gem cluster | **0.38** | **0.63** |
| elk | 0.28 | 0.55 |
| gold cluster | 0.26 | 0.47 |
| golem | 0.23 | |
| wolf | 0.18 | 0.35 |
| monolith | **0.05** | |

This lines up with gems per HP:

| Camp | Gems | HP | Gems per HP |
|---|---|---|---|
| gem cluster | 7 | 120 | 0.058 |
| monolith | 200 | 20000 | 0.010 |
| golem | 36 | 5000 | 0.007 |
| elk | 15 | 2400 | 0.006 |
| wolf | 4 | 1350 | 0.003 |

Gem clusters are by far the best. Monoliths are skipped because they cost about 20k HP of damage while
standing in range of 200 damage per hit, and they leave the farmer vulnerable.

Where Mite's gems come from: elk 38%, wolf 26%, gem clusters 23%, golem 6%, monolith 5%.
Monoliths exist in 43 of the 115 games. Mite captured one in only 20 of those, first at a median of
**round 955**. It's a late-game, already-winning move.

### 3.4 Roles

| Champion | Share of team tribute | Gems collected | Gold earned | Camp damage | Kills (median / mean) | Deaths (median) |
|---|---|---|---|---|---|---|
| Marcella | **36%** | 394 | 2072 | 13.3k | 3 / 4 | 0 |
| Vesper Vale | **29%** | 302 | **2289** | **30.8k** | 1 / 3 | 0 |
| Vendetta | 20% | 212 | 922 | 22.0k | 2 / 2 | 0 |
| Heart of Ruin | 17% | 187 | 715 | 14.5k (+12k shielding) | 1 / 1 | 0 |
| Issac | 6% | 71 | 340 | 9.9k | 0 / 1 | 1 |
| Cassi | 3% | 44 | 240 | 9.0k | 0 / 1 | 1 |

- **VV and Marcella are the carries.** VV gets +33% gold, so she buys items fastest and kills camps fastest. Marcella earns 2 gold per gem tributed, so she is the main banker, and she is also the top killer.
- VV and Vendetta mostly take wolves and elk. HoR, Cassi and Issac take more clusters: about 60–75% of their captures are gem or gold clusters.
- Cassi & Issac are a weak filler pick that mostly takes cheap clusters.

---

## 4. Tributes

- **Size:** the median tribute is about 23 gems. Per champion, VV 31 (interquartile range 18–47), Marcella 26 (17–56),
  Vendetta 23 (10–38), HoR 21 (14–34). Buckets: under 10 gems 17%, 10–19 22%, 20–39 36%, 40–79 19%, 80 or more 7%.
- **Frequency:** each champion tributes about every **68 rounds** (interquartile range 37–119). The first tribute comes around
  round 140 (Marcella and VV), 187 (Vendetta) and 210 (HoR).
- **Carried bag:** the most a champion carries is 47–89 gems at the median, and over 100 at the 90th percentile.
- **Altar choice:** **85% of gems go to the altar nearest Mite's own spawn** by walking distance, and 7% to the
  second nearest. **Under 1% go to an altar that is closer to the enemy.**
- **Camps next to altars are farmed and banked straight away.** 31% of tributes come right after a capture
  within 3 tiles of the altar (median 23 gems, 3 rounds later). The farther the last capture was from the
  altar, the bigger the trip:

| Last capture's distance from altar | Median gems tributed |
|---|---|
| 0–3 tiles | 23 |
| 4–8 tiles | 32 |
| 9–25 tiles | 17–25 |
| over 40 tiles | 46 |

There's no single fixed threshold. The behaviour fits a rule like "bank when the altar is close, or
when the bag is getting big", with "big" around 40–50 gems.

---

## 5. Items and gold

**Shopping pattern:** they shop on every visit to spawn and spend nearly everything. Gold held before
a visit is a median of 100 (interquartile range 50–173); gold left afterwards is a median of 10. A visit
buys 1–5 shards, so they don't wait to afford a full emblem at once. 95% of purchases happen on spawn;
the rest happen while dead.

**Main stat per champion:**

| Champion | Main stat | Secondary |
|---|---|---|
| Vesper Vale | Strength | Health |
| Vendetta | Strength | Health |
| Marcella | Focus | Health |
| Heart of Ruin | Focus | Health |
| Cassi | Health | |
| Issac | Health | |

**Emblem order.** One family is completed at a time:

| Emblem | Usual choice | Median round (VV / Marcella / Vendetta / HoR) |
|---|---|---|
| 1st | **Jungle** (30% less camp damage) most often, else Prospector, Treasure or Monster, on the main stat | ~160 / 120 / 215 / 250 |
| 2nd | **Bruiser of Health** most often, else Monster | ~195 / 205 / 360 / 400 |
| 3rd | Prospector or Monster (main stat) | |
| 4th–5th | **Durability of Health** | |
| Late | Capture, Treasure, Tribute, Home, Collectors (+1% damage per unique family) | |

- **Greed is never bought, and Power is rare (2%).** They stack many *different* families: every passive counts, and Collectors rewards having many families.
- **The first emblem depends on the map.** When gem and gold clusters make up about 80% or more of the camps on their side,
  they open with Prospector or Treasure. On monster-heavy sides (about 55% clusters) they open with Monster or Jungle.
- **Consumables:** see 5.1.
- Opponents spread across families in a similar way. The difference is the amount of gold, not the build.

### 5.1 Consumables (read from the replays' action logs)

The JSON only lists purchases. The 114 replays also hold every action (decoded by
`replays/analysis-tools/replay_actions.py`), so this is what Mite does with them.

**Altar locks: carried, almost never placed.**

| | Bought | Placed |
|---|---|---|
| Mite, 114 games | 211 (1.9 a game) | 3 |
| Opponents, same games | 575 | 281 |

- **Bought with the change.** After the shards, a champion with 10–29 gold left buys one lock if it has none.
  The gold before the purchase is always 10–29.
- **Only from mid-game.** The lowest opponent score at any purchase is 318 gems (10th percentile 332, median 402).
  Champions of every type buy them (24–44% of champion-games).
- **Placed only to stop a win.** All 3 placements are in one game (00road-of-riches), with the opponent at 931,
  995 and 995 gems and an enemy champion one or two tiles from the altar.
- **An enemy lock on their altar:** they stand next to it and tribute every turn. The engine turns each try
  into a basic attack on the lock (five remove it). With an attack reset they hit twice in a turn, and they
  tribute again straight after the hit that breaks it.

**Teleport crystals: shortcuts through walls and holes.**

- 718 bought and 639 used (5.6 a game), by every champion type. Bought *before* the shards.
- 97% of hops are the full 3 tiles. 72% cross a wall and 28% a hole. No ward is placed first.
- Each hop replaces a walk of at least 9 tiles (median 65). The same few tiles are used again and again
  (00quarry: (25,8)→(22,10) 27 times).
- Very map dependent:

| Hops per game | Maps |
|---|---|
| 25–36 | 01concentrated-wealth, 03twisty, 01shortcut, 00road-of-riches, 02the-pond |
| 10–20 | 00quarry, 00reverse-spiral, 03homonoliths, 04bullseye |
| 1–8 | 00gem-fields, 00dunes, 01corridors, 04bowls, 04canyons |
| 0 | 00anvil, 01starfish, 04comb, 00lanes and most others (00interlock: 3 hops in 12 games) |

- After a hop they attack a camp (35%), tribute (24%) or keep walking (39%).

**Other things the logs show.** Mite ends every turn by starting a recall and cancels it at the start of the
next one, so a decision to go home is already one tick in. They spend about 16% of their turns not moving or
attacking, nearly all of it capturing and tributing.

---

## 6. Health, recall and survival

- Each champion heals at spawn about every **75–100 rounds** (10–13 times per 1000 rounds).
- Health when healing starts (estimated from healing received and estimated max HP): median **about 45%**,
  interquartile range 28%–65%, 10th percentile about 18%. They go home well before they're in danger.
- The median is **0 deaths per champion per game**. Most team deaths are Cassi and Issac, who die together.
  Deaths to camps are 0.9 per game, a cost of farming solo. Mite deaths happen 67% of the time in their own half.

---

## 7. Fighting

- Kills per game: Mite median **10**; the opponents' mean is **3**.
- **Kills ramp up as the lead grows.** Kills per 100 rounds:

| Rounds | Mite | Opponent |
|---|---|---|
| 0–150 | 0.42 | 0.27 |
| 150–400 | 0.97 | 0.28 |
| 400–800 | 1.38 | 0.39 |
| 800+ | 1.64 | 0.34 |

- **Where:** around the middle, a little into the enemy side. Measured along the line from Mite's spawn (0) to
  the enemy spawn (1), the median kill is at 0.53 and 80% of kills are between 0.42 and 0.76. **63% of kills are within 3 tiles
  of a camp**; only 21% are near an altar. They fight over contested camps; they don't hunt tributers.
- **With numbers:** 84% of kills have at least one Mite assist in the same round, and 91% have 2 or more Mite champions
  within 8 tiles. When a fight starts in the middle, nearby farmers join in.
- **Not for the gems:** only 30% of victims were carrying any gems. On average Mite steals 92 gems per game (median 48)
  and loses 46. Kills protect the farming area and deny the middle; they aren't a main source of gems.
- **Top killers:** Marcella 31% of kills (immune to stuns, with a stunning auto-attack), VV 24%, Vendetta 22% (her kills reset her cooldowns), HoR 12%.

---

## 8. Vision

- Each champion re-places its ward every **~14 rounds**, essentially as soon as the charge is back.
  That's 4–4.6 wards per 100 rounds per champion, against 3.3 for opponents.
- 55% of wards go within 3 tiles of a camp, 12% next to an altar, and **62% inside a bush** (bushes
  otherwise hide enemies). 74% are in Mite's own half. Wards protect the farm from ambushes; they aren't used for scouting.

---

## 9. Map by map

The core plan is the same everywhere. What changes:

- **Draft** depends on team size and camp mix (section 1).
- **Cluster-rich maps** (00gem-fields, 00road-of-riches, 04gem-rush, 00lost-world): gem clusters are 60–100% of
  captures, and games end fast (about 520–580 rounds).
- **Big monster maps** (04comb, 04gap, 03reef, 04bridges): mostly wolves and elk, 74–92% of captures in their own third, and fairly few kills (2–9).
- **Small arenas** (02arena, 02the-pond, 00reverse-spiral, 04compass, 01hooks, 01starfish): 70–100% of captures are in the
  middle and kills are high (14–25). On small maps their own third is too small, so they fight for the middle.
- **Monolith-only maps** (00contest, 03homonoliths): they draft Prism, and the game goes to round 2000 and is won on kills or gold
  (00contest: 200–0 with 53 kills; 03homonoliths: 0–0, won on the gold tiebreak).
- **Starved maps** (00anvil, 03ultrastarvation): 3 picks (HoR, Vendetta, Marcella) and long games. On 00anvil they won 1018–87.

Full table: Appendix A.

---

## 10. What nautilus should copy

| Area | Nautilus today | Mite | Change |
|---|---|---|---|
| Draft | random | fixed list for each team size | 5 picks: VV, Ven, HoR, Mar, C&I. 4 picks: VV, Ven, HoR, C&I. 3 picks: HoR, Ven, Mar (section 1) |
| Movement | one squad follows the lowest-ID leader | split farming, about one champion per camp, loosely in the same area | **Drop the leash.** Each champion picks its own camp. Store claims in shared memory (one byte per champion = target group id) so two champions don't take the same camp |
| Target choice | nearest camp tiles | own third first, then the middle, never the enemy third; prefer gem clusters, elk and gold clusters | Score = value ÷ (walk distance + clear time). Skip groups closer to the enemy spawn than ours. Monoliths only after about round 800 when ahead |
| Tribute | at 35 gems to nearest altar, or 5 if an altar is visible | about 23 at the median; home-side altar; bank right after altar-adjacent camps | Altar = nearest to **our spawn** (not to us, if that one is on their side). Tribute if the altar is within ~8 tiles and gems ≥ ~15, or if gems ≥ ~45 |
| Shopping | `buy_items` exists but is never called | spend everything on every spawn visit | Call it whenever on spawn or dead. Order: first emblem (Jungle, or Prospector on cluster-heavy maps) on the main stat → Bruiser of Health → Monster/Prospector → Durability of Health → other families. Never Greed or Power |
| Recall | below 30% HP | starts at about 45% HP; median 0 deaths | Raise the threshold to about 0.45 (and recall when holding 100+ gold with nothing else to do) |
| Fighting | any visible enemy → attack or chase (top priority) | fights in the middle near camps, 2 or more allies nearby, kill rate rises late | Engage only when allies nearby ≥ visible enemies or the target is low. Don't chase into the enemy third. Otherwise keep farming |
| Wards | never placed | on cooldown, in a bush next to the current camp | Place the ward on cooldown, preferring a bush tile next to the camp you're farming |

**Suggested order** (largest gain per unit of work):

1. Turn on shopping.
2. Split farming with camp claims.
3. Fixed draft.
4. Home-side altar and tribute rule.
5. Recall at about 45% HP.
6. Fight only with numbers.
7. Wards.

The first three cover most of where Mite's economic edge comes from: more champions hitting camps
at once, and gold turned straight into items. Our goal is the top 50, not #2, so matching their
economy matters far more than matching their fighting.

---

## 11. Draft memory: what to store (inferred)

> **This section is inference, not evidence.** The summary JSON never records draft memory or shared
> memory, so we can't see what Mite writes. What we *can* see is behaviour that depends on the map
> and is consistent across all of a team's champions. That looks like a plan decided once at the start
> and shared by everyone. Champions can read `game_map` during play, so Mite might compute all of this
> on each champion's first turn instead. For nautilus, the draft is still the best place for it.

**Why use the draft:** the first draft turn gets **100x fuel** and can see the whole map. Expensive work
(walking-distance fields, ranking every camp group) can be done once there. Every champion then gets
the result through the 1024-byte draft memory for free, which keeps their per-turn fuel for decisions.

**Map-dependent behaviour we saw, and what to store for each:**

| Mite behaviour (section) | What to precompute in the draft |
|---|---|
| Never farms the enemy third, farms its own third hardest, contests the middle (3.2) | **A zone for every camp group:** own, middle or enemy, from walking distances to both spawns |
| 85% of gems go to the altar nearest its own spawn (4) | **Home altar position** (plus a backup altar if a map has several on our side) |
| Prefers gem clusters, then elk and gold clusters, and skips monoliths until late (3.3) | **A priority tier for each group:** value ÷ (walking distance + clear time), with monoliths marked "late only" |
| First emblem is Prospector or Treasure on cluster-heavy maps, Monster or Jungle on monster-heavy maps (5) | **An item plan for each pick:** first emblem family and main stat |
| Different draft and play on monolith-only, starved and tiny-arena maps (1, 9) | **A map-type flag:** normal, cluster-rich, small arena, monolith-only or starved |
| Champions open on different nearby camps (3.1) | **An opening target for each pick slot**, so nobody walks to the same first camp |

**A possible layout.** The biggest map in the pool has 58 camp groups, so this fits easily in 1024 bytes:

| Bytes | Contents |
|---|---|
| 0 | Format version |
| 1 | Team size and map-type flag |
| 2–3 | Home altar x, y |
| 4–5 | Backup altar x, y (255, 255 if none) |
| 6–10 | Opening camp group for each pick slot (index into `game_map.camp_groups()`) |
| 11–15 | First emblem family for each pick slot (the main stat comes from the champion type) |
| 16 | Number of camp groups, N |
| 17 … 16+N | One byte per group: 2 bits zone + 3 bits priority tier + 1 bit "late only" |

This layout assumes `game_map.camp_groups()` lists the groups in the same order for the draft bot and
for every champion, so a group's index works as its id everywhere. **Verified with an engine test** on 04gem-rush,
00anvil, 04gap, 03the-front and 01starfish, for both teams. The draft bot and every champion saw the
same groups in the same order, and each group's index equals `int(group)`, the engine handle that the
replay summaries use as the camp group id.

**What stays out of draft memory:** anything that changes during the match. Draft memory is read-only
once play starts. Live coordination, such as which champion has claimed which camp (section 10), goes
in the 8-byte shared memory instead.

---

## 12. Caveats

- **Wins only.** We have no summaries of Mite's 82 recent losses, so we don't know what beats them or how they behave when behind.
- 80 of 115 games are unranked, and 5 maps account for 58 games. Map-specific details on rarely-seen maps rest on 1–3 games.
- Positions are sparse (about every 7–14 rounds per champion, accurate to ±2 tiles for wards). Grouping distances are approximate.
- `campClear` credits the last hit, not everyone who fought. "Captured solo" means one champion stood on the camp at completion.
- Health on returning to spawn is estimated from healing received and estimated max HP from shards bought.
- Not visible in the JSON: draft and shared memory (section 11 is inference). Recalls, altar-lock placement, teleport use and priority settings are in the replays' action logs (section 5.1).

---

## Appendix A: per-map summary

Draft abbreviations: VV = Vesper Vale, Ven = Vendetta, HoR = Heart of Ruin, Mar = Marcella, C&I = Cassi & Issac, Pri = Prism.
"cl." means cluster. Captures own/mid/enemy uses thirds of walking distance between the two spawns. Medians across games on that map.

| map | games | size | picks | altars | Mite draft | rounds | Mite / opp gems | Mite kills | captures own/mid/enemy % | most-captured camps | camps on map |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 00anvil | 14 | 37x31 | 3 | 1 | HoR Ven Mar | 1138 | 1018 / 87 | 14 | 56/42/1 | gem cl. 41%, gold cl. 32%, wolf 25% | 14 gold cl., 6 gem cl., 4 wolf, 1 monolith |
| 00interlock | 12 | 40x40 | 4 | 4 | VV Ven HoR C&I | 954 | 1025 / 324 | 10 | 52/48/0 | wolf 39%, elk 31%, gold cl. 30% | 12 gold cl., 8 elk, 8 gem cl., 6 wolf |
| 00quarry | 11 | 35x29 | 4 | 2 | Mar Ven HoR C&I | 923 | 1020 / 472 | 11 | 39/61/0 | gold cl. 52%, wolf 26%, gem cl. 21% | 18 gold cl., 14 gem cl., 4 wolf |
| 00gem-fields | 11 | 50x40 | 5 | 4 | VV Ven HoR Mar C&I | 517 | 1007 / 600 | 10 | 55/45/0 | gem cl. 68%, elk 19%, wolf 13% | 40 gem cl., 6 wolf, 4 elk |
| 00dunes | 10 | 79x79 | 5 | 2 | VV Ven HoR Mar C&I | 828 | 1011 / 434 | 12 | 39/61/0 | wolf 54%, elk 31%, golem 16% | 20 gem cl., 8 wolf, 6 gold cl., 2 elk, 1 golem |
| 04comb | 3 | 95x85 | 4 | 1 | VV Ven HoR C&I | 795 | 1092 / 269 | 4 | 90/9/1 | wolf 55%, elk 39%, gold cl. 6% | 76 gold cl., 44 wolf, 20 gem cl., 10 elk, 1 monolith |
| 01concentrated-wealth | 3 | 61x61 | 5 | 2 | VV Ven HoR Mar C&I | 1024 | 1002 / 162 | 22 | 50/50/0 | wolf 61%, elk 39% | 18 gold cl., 12 gem cl., 12 wolf, 3 elk |
| 01starfish | 3 | 50x50 | 5 | 2 | VV Ven HoR Mar C&I | 939 | 1025 / 104 | 20 | 22/78/0 | wolf 77%, elk 23% | 18 wolf, 16 gem cl., 12 gold cl., 10 elk |
| 00road-of-riches | 3 | 40x40 | 5 | 2 | VV Ven HoR Mar C&I | 532 | 1021 / 198 | 10 | 80/20/0 | gem cl. 60%, gold cl. 22%, elk 10% | 74 gem cl., 34 gold cl., 12 wolf, 8 elk, 2 monolith, 2 golem |
| 03twisty | 3 | 90x70 | 5 | 2 | VV Ven HoR Mar C&I | 1288 | 1036 / 422 | 5 | 78/22/0 | gem cl. 38%, gold cl. 33%, golem 12% | 28 gem cl., 20 gold cl., 10 wolf, 4 elk, 2 golem, 2 monolith |
| 00lanes | 2 | 90x30 | 5 | 18 | VV Ven HoR Mar C&I | 771 | 1027 / 610 | 4 | 49/50/1 | wolf 67%, gold cl. 17%, elk 16% | 36 gold cl., 30 wolf, 12 gem cl., 6 elk |
| 04compass | 2 | 35x37 | 3 | 1 | VV HoR C&I | 794 | 1012 / 2 | 14 | 0/100/0 | wolf 76%, elk 24% | 16 gold cl., 15 wolf, 14 gem cl., 2 elk |
| 00corners | 2 | 71x71 | 5 | 5 | VV Ven HoR Mar C&I | 712 | 1019 / 518 | 2 | 63/37/0 | elk 58%, wolf 22%, gold cl. 16% | 32 gold cl., 18 elk, 14 wolf, 10 gem cl. |
| 02arena | 2 | 30x30 | 3 | 2 | VV HoR C&I | 956 | 1005 / 123 | 14 | 28/71/1 | gem cl. 43%, wolf 36%, elk 22% | 16 gold cl., 8 gem cl., 4 wolf, 2 elk |
| 03the-front | 2 | 61x41 | 5 | 34 | VV Ven HoR Mar C&I | 464 | 1021 / 358 | 1 | 89/8/4 | gem cl. 42%, wolf 32%, elk 25% | 52 gold cl., 48 wolf, 48 gem cl., 10 monolith, 8 elk |
| 01corridors | 2 | 51x40 | 5 | 2 | VV Ven HoR Mar C&I | 1339 | 1028 / 799 | 8 | 0/100/0 | elk 59%, wolf 28%, elk+wolf 14% | 22 wolf, 20 gold cl., 12 gem cl., 12 elk, 2 monolith |
| 00monolith | 2 | 50x50 | 5 | 6 | VV Ven HoR Mar C&I | 673 | 1004 / 270 | 7 | 61/39/0 | wolf 55%, gold cl. 30%, elk 11% | 24 gem cl., 22 gold cl., 18 wolf, 2 monolith, 2 elk |
| 01shortcut | 2 | 40x40 | 4 | 2 | VV Ven HoR C&I | 791 | 1021 / 431 | 8 | 58/42/0 | elk 43%, gem cl. 28%, gold cl. 21% | 38 gem cl., 20 elk, 20 gold cl., 6 wolf, 2 monolith |
| 03colosseum | 2 | 51x51 | 5 | 1 | VV Ven HoR Mar C&I | 582 | 1022 / 168 | 6 | 56/44/0 | wolf 41%, gem cl. 37%, gold cl. 22% | 74 gold cl., 28 gem cl., 18 wolf |
| 01boss-battle | 2 | 50x41 | 5 | 1 | VV Ven HoR Mar C&I | 926 | 1148 / 76 | 6 | 96/3/1 | elk+wolf 36%, elk 34%, gold cl. 18% | 82 gold cl., 44 elk, 30 wolf, 2 monolith |
| 00contest | 1 | 50x50 | 5 | 2 | VV Pri HoR Mar C&I | 2000 | 200 / 0 | 53 | 27/72/1 | gold cl. 100% | 32 gold cl., 2 monolith |
| 04bullseye | 1 | 50x50 | 5 | 2 | VV Ven HoR Mar C&I | 684 | 1085 / 994 | 4 | 46/54/0 | wolf 66%, elk 29%, golem 5% | 40 gem cl., 16 gold cl., 14 wolf, 6 elk, 2 golem, 2 monolith |
| 03ultrastarvation | 1 | 67x73 | 3 | 1 | HoR Ven Mar | 2000 | 533 / 320 | 12 | 37/63/0 | gem cl. 63%, wolf 37% | 4 gem cl., 2 wolf |
| 04atoll | 1 | 81x75 | 5 | 2 | VV Ven HoR Mar C&I | 534 | 1016 / 488 | 3 | 47/53/0 | gem cl. 44%, wolf 38%, elk 12% | 44 gem cl., 10 wolf, 2 golem, 2 elk |
| 01hooks | 1 | 31x31 | 4 | 1 | Mar Ven HoR C&I | 1033 | 1002 / 0 | 25 | 12/81/7 | gold cl. 69%, elk 31% | 20 gold cl., 4 elk, 4 gem cl. |
| 04keyhole | 1 | 90x41 | 5 | 2 | VV Ven HoR Mar C&I | 634 | 1073 / 272 | 9 | 50/50/0 | wolf 58%, elk 38%, golem 4% | 32 gold cl., 22 gem cl., 17 wolf, 10 elk, 2 monolith, 2 golem |
| 04bowls | 1 | 45x41 | 4 | 3 | VV Ven HoR C&I | 831 | 1022 / 499 | 6 | 53/47/0 | wolf 59%, gold cl. 24%, elk 13% | 28 gold cl., 16 wolf, 8 gem cl., 3 golem, 2 elk |
| 00reverse-spiral | 1 | 30x30 | 4 | 2 | VV Ven HoR C&I | 1115 | 1076 / 264 | 15 | 22/78/0 | gem cl. 65%, wolf 22%, elk 9% | 22 gem cl., 12 wolf, 6 gold cl., 4 elk, 2 golem |
| 04bridges | 1 | 91x30 | 5 | 2 | VV Ven HoR Mar C&I | 1019 | 1012 / 982 | 9 | 92/8/0 | wolf 63%, elk 23%, gem cl. 14% | 20 wolf, 18 gem cl., 16 gold cl., 4 elk |
| 03homonoliths | 1 | 36x36 | 3 | 2 | VV HoR Pri | 2000 | 0 / 0 | 3 | 65/34/1 | gold cl. 100% | 26 gold cl., 6 monolith |
| 04canyons | 1 | 61x71 | 5 | 4 | VV Ven HoR Mar C&I | 667 | 1023 / 969 | 3 | 57/43/0 | wolf 40%, elk 40%, elk+wolf 11% | 38 gold cl., 26 gem cl., 20 wolf, 12 elk, 2 monolith |
| 02the-pond | 1 | 30x30 | 3 | 2 | VV HoR C&I | 1418 | 1003 / 745 | 19 | 25/72/3 | wolf 72%, elk 28% | 18 gold cl., 12 wolf, 10 gem cl., 2 elk |
| 00lost-world | 1 | 35x31 | 5 | 3 | VV Ven HoR Mar C&I | 579 | 1021 / 485 | 16 | 0/100/0 | gem cl. 84%, gold cl. 15%, elk 1% | 42 gem cl., 24 gold cl., 8 wolf, 2 elk, 1 golem, 1 monolith |
| 04gem-rush | 1 | 80x81 | 5 | 1 | VV Ven HoR Mar C&I | 516 | 1029 / 552 | 0 | 77/23/0 | gem cl. 100% | 58 gem cl. |
| 04wilds | 1 | 95x95 | 5 | 5 | VV Ven HoR Mar C&I | 854 | 1009 / 554 | 8 | 36/64/0 | wolf 59%, elk 41% | 34 gold cl., 26 gem cl., 22 wolf, 8 elk, 2 monolith |
| 03membrane | 1 | 37x29 | 5 | 2 | VV Ven HoR Mar C&I | 613 | 1032 / 239 | 11 | 73/21/6 | wolf 51%, gem cl. 25%, gold cl. 24% | 48 gold cl., 24 gem cl., 14 wolf |
| 00happy-halloween | 1 | 60x60 | 5 | 2 | VV Ven HoR Mar C&I | 692 | 1024 / 570 | 5 | 67/33/0 | elk 52%, wolf 44%, golem 4% | 30 gem cl., 16 gold cl., 12 wolf, 6 elk, 2 golem, 2 monolith |
| 04dunes | 1 | 61x45 | 5 | 1 | VV Ven HoR Mar C&I | 561 | 1029 / 110 | 7 | 73/27/0 | wolf 52%, elk 24%, gem cl. 24% | 39 gem cl., 12 wolf, 8 gold cl., 4 elk |
| 00eight | 1 | 41x30 | 5 | 1 | VV Ven HoR Mar C&I | 775 | 1054 / 179 | 13 | 73/23/3 | wolf 53%, elk 47% | 10 elk, 8 gem cl., 8 gold cl., 6 wolf |
| 03reef | 1 | 80x64 | 5 | 2 | VV Ven HoR Mar C&I | 515 | 1053 / 638 | 2 | 85/15/0 | wolf 49%, elk 46%, elk+wolf 2% | 58 gem cl., 14 wolf, 12 elk, 8 gold cl., 2 golem |
| 04crossroads | 1 | 50x50 | 5 | 2 | VV Ven HoR Mar C&I | 761 | 1024 / 777 | 2 | 30/70/0 | wolf 60%, gem cl. 20%, elk 13% | 16 gem cl., 14 gold cl., 12 wolf, 4 golem, 2 elk, 2 monolith |
| 04gap | 1 | 100x90 | 5 | 2 | VV Ven HoR Mar C&I | 1069 | 1008 / 681 | 4 | 74/26/0 | wolf 81%, elk 17%, monolith 1% | 12 wolf, 12 gem cl., 10 gold cl., 2 elk, 2 monolith |
