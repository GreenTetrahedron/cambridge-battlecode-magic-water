# Cambridge Battlecode – Magic Water

Python bots for Cambridge Battlecode (SDK 5.0.1). Our main bot is **`bots/nautilus-v8`** (started 2026-11-13 as a copy of v7).
`bots/nautilus-v7` is the previous version (live on the platform as submission v7), kept unchanged as the opponent
to beat; `bots/nautilus-v6`, `bots/nautilus-v5` and `bots/nautilus-v4` are older and also kept unchanged. Improvements must copy Mite or
remove an inefficiency seen in our own platform games (wasted turns, free hits given away), not exploit one opponent.

## Game rules (always loaded)

@GameRules.md

## API reference

The full Python bot API is in `BotAPIPython.md` (~170 KB, so it is not auto-loaded).
Search or read the relevant section before writing or changing bot code. Don't guess
method names or signatures.

The strategy we are going to use is in `mite-analysis.md`.
Read the relevant sections to guide you in what the overall goal of the strategy we are going to use is

`mite-attack-farming-analysis.md` goes deeper, from the replays' action logs: how Mite fights camps (in pairs and
trios, one champion takes the reward), who captures, how it walks, goes home and fights, each compared with v5.
Its section 9 lists what v5 is missing, in order. Where the two files disagree, this one is right.

`current-similarity-to-mite.md` is the live status: which bot version ships, its results, what it already does
like Mite, and what it still does differently (the next improvements, in order). Read it before choosing what to
work on: section 9 of the analysis file describes v5 before the squad changes and is partly out of date.

### Keeping `current-similarity-to-mite.md` up to date

This file must never describe a bot that no longer exists. Update it in the same session, before finishing,
whenever any of these happens:

- A change to the shipping bot is kept (measured and not reverted): move what it copies from Mite from "Where v5
  differs" to "What v5 does like Mite", or rewrite the gap if it is only partly closed. Update the results in the
  Version table and the replay folders they come from.
- The code state changes: a commit (put its hash in "Code state"), a new bot version (e.g. `bots/nautilus-v6`:
  update the Version table, the headings that name v5 and the opponent to beat), or a new opponent.
- A behaviour metric in the Scorecard is re-measured, or a change is likely to move one (squads, walking, going
  home, fights): re-run the matching script from "How to re-measure" and update the row. If you can't re-measure,
  mark the row "not re-measured since <change>" rather than leave an old number looking current.
- A suggested improvement is tried and rejected: say so under its gap with the result (wins both sides), so it
  isn't tried again blindly.

Always set "Last updated" to the date. Keep the rule from the user: improvements must copy Mite's strategy, not
exploit v4, so the gaps list only Mite behaviour from the two analysis files.

## Layout

- `bots/nautilus-v8/src/`: the bot that ships. `main.py` is the entry point (draft vs. gameplay dispatch,
  catches every exception and prints `bot error: ...`), `bot.py` holds the gameplay logic, plus `draft.py` and `randomness.py`.
- `bots/nautilus-v8/tests/`: host-side tests (unit / property / integration / contract). They run against a
  **fake `cambc`** in `tests/fakes/cambc`, not the real engine.
- `bots/CB`, `bots/first-bot`: older/reference bots, used as opponents. Not linted.
- `maps/`: map pool (`*.map26a`). `replays/`: match output (git-ignored).
- `sdk/`: engine SDK sources. Don't edit.

## Running matches

The `cambc` CLI lives in the venv (it's not on PATH): `.venv/bin/cambc`. Run from the repo root.

```bash
.venv/bin/cambc run nautilus-v8 CB --map 00expanse         # full match, replay goes to replays/
.venv/bin/cambc run nautilus-v8 CB --map 00expanse --rounds 300 --release   # platform-like build
.venv/bin/cambc view                                        # open the most recent replay
.venv/bin/cambc bundle / submit                             # package / upload a bot
```

`--release` matches the platform: `debug_block` is skipped. Bot crashes don't stop a match.
Look for `bot error:` lines in the team stdout instead.

## Tests and tooling

```bash
.venv/bin/python -m pytest                                  # fast suite (fake engine only)
.venv/bin/python -m pytest --engine                         # also run real-engine tests (smoke over map pool, contract)
.venv/bin/python -m pytest --cov --cov-report=term-missing  # with coverage
HYPOTHESIS_PROFILE=ci .venv/bin/python -m pytest            # thorough property tests
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pyright
```

- Engine-backed tests are marked `@pytest.mark.engine` and are skipped without `--engine`.
- When the bot uses a new engine API, mirror it in the fake (`tests/fakes/cambc`) so tests keep working.

## Conventions and gotchas

- Python 3.13, line length 120, ruff rules E/F/I/UP/B/SIM. The bot uses `Optional[...]` on purpose.
- `cambc bundle` zips **everything** under `src/`, so never leave `__pycache__`/`.pyc` files there
  (the test conftest disables bytecode writing for this reason).
- Keep per-turn work cheap: bots run under a fuel (compute) budget per turn.

## Match tools and reference runs

- `scripts/run_matches.py`: plays `--bot` vs `--opponent` on maps (pass both: the defaults name the old `nautilus`); saves `<map>.json`, `.repl26a`, `results.csv` (map, rounds,
  winner, gems, `bot_errors`) and `batch.log`. Options: `--maps a b`, `--jobs` (default 8), `--out replays/<name>`,
  `--bot`, `--opponent`, `--rounds`. It runs everything through one `cambc run-batch` call with a compiled-bot cache
  (`CAMBC_WASMTIME_CACHE`, default `.cambc/wasmtime-cache`): the full pool takes about 1 minute. A match's cost is
  almost all startup (build + compile), and `cambc run` rebuilds both bots every time; parallel `cambc run`s also
  race on `bots/<name>/.cambc/build/bot.wasm` ("expected at least one module field"). Our bot is always team A.
- `scripts/scrape_version.py --version N`: downloads every platform match one of our submitted versions played (the
  platform doesn't tag matches with a version, so it takes the matches created while that version was live, from
  `cambc submissions list`; `--since`/`--until` override). Saves each match's summary JSON, replay and our bot's
  stdout to `replays/platform-v<N>/` (with filters: `platform-v<N>-win`, `-loss-tiebreak`, `-tiebreak-gold`...; files
  already downloaded for that version are hard-linked, not fetched again), plus `index.json` / `matches.csv` (result, side, opponent, drafts, gems,
  deaths to champions / camps, kills, out-of-fuel turns, bot errors) and prints win rates by side, map, opponent and
  champion. `--outcome win|loss` and `--tiebreak [gems gold kills side]` (games that reached round 2,000; with no kind,
  any tiebreak) download and report only those games; `--gems-scored-exactly N` / `--gems-scored-less-than N` keep
  only games where we ended on exactly N / fewer than N tributed gems (folders `-gems-N` / `-gems-under-N`; the match
  list has no score, so it reads each summary, caching new ones in `platform-v<N>-summaries`). The index keeps every match saved so far. The platform
  never records a draw: games level on gems are decided on gold, kills, then team B. The `tiebreak` column says
  which tiebreak decided a game (empty when a team reached 1,000 gems); matches with status `error` are listed. Re-runs only fetch new matches (~5 s each). Needs `cambc login`. The first match group after a switch
  can still be played by the previous submission (v5's first group crashed with v4's altar-lock bug), so each
  traceback is checked against `bots/nautilus-v<N>/src` and flagged when it doesn't fit (`code_matches`).
- `replays/analysis-tools/` (git-ignored):
  - `fuel_compare.py BEFORE_DIR AFTER_DIR`: wins, gems, bot errors, out-of-fuel turns, maps that flipped.
  - `replay_actions.py turns|items|dump ...`: reads the action log inside `.repl26a` replays (every move, attack,
    cast, purchase, tribute, consumable use, per champion and round). `turns DIR TEAM` gives the share of turns
    spent walking, attacking, capturing, idle...; `items` counts consumables; `dump X.repl26a FROM TO` lists
    actions. The format is described at the top of the file.
  - `farming/`: the scripts behind `mite-attack-farming-analysis.md` (per-turn tracker, map layouts, one script
    per table; see its README). They compare `replays/mite-wins` with `replays/v5-vs-CB` and `replays/v5-final-vs-v4`.
  - `compare.py <tools dir> <repo root>`: nautilus vs Mite metrics on 00anvil, 00interlock, 00quarry, 00gem-fields,
    00dunes (reads `replays/nautilus-vs-CB-mite-maps/`, `mite_files.json` and map layouts in `dump/`).
- Reference runs in `replays/` (all vs CB):
  - `pool-baseline`: before the Mite fixes, 50/128 wins
  - `pool-after-six-fixes`: commit 6901cef, 75/128
  - `pool-after-fuel-fix`: fuel optimisations, 76/128
  - `pool-after-party-fix`: party farming and safe banking, 83/128
  - `pool-after-fuel-fix-2`: cheaper rescoring (cached party sizes, inlined scoring loop), 84/128, 6 out-of-fuel
    turns per game
  - `pool-after-caching`: cached static walls and home altars, 83/128, 5 out-of-fuel turns per game
  - `pool-after-casting`: abilities cast like Mite (`casting.py`), 117/128, median gems 1010, 10 out-of-fuel turns
    per game
  - `pool-after-draft-extras`: the draft passes camp types and spawn walks to the champions (map_plan extras),
    117/128, 9 out-of-fuel turns per game; first-turn run-outs 328 -> 181
  - `pool-after-fuel-guards`: camps read by tile (`camps_on`), optional casts skipped when fuel is low, rescoring split
    over two turns by measured cost, no full-map fields for wards; 115/128 (wins move 115-117 between near-identical
    variants), 3.5 out-of-fuel turns per game (1,189 -> 445 in all; after the first turn 997 -> 276)
  - v5 against v4 (mirror matches are noisy, about +-6 wins per 128, so play both sides: `--bot nautilus-v5
    --opponent nautilus-v4` and the reverse): `v5-base-vs-v4` (v5 as committed in db1b485) 61/128 as A, 124/256
    both sides; `v5-final-vs-v4` + `v4-vs-v5-final` (altar locks, banking next to awake camps, fewer idle turns)
    76/128 as A, 158/256 both sides; `v5-teleports-vs-v4` (teleport hops switched on) 67/128 as A, 140/256;
    `v5-c427862-vs-v4` + `v4-vs-v5-c427862` (c427862 re-run) 76 as A, 82 as B, 158/256
  - Squads (mite-attack-farming-analysis.md section 9, items 1-7), `<name>-v5-vs-v4` / `-v4-vs-v5` pairs, wins as A + as B:
    `sq1` squads on monster groups, one capturer by CAPTURE_ORDER 85 + 92; `sq2` + squad openings in the draft and
    respawn memory for helpers 87 + 96; `ws1` + only enemies within 6 tiles count for fights 94 + 99; `rc1` + recall
    unless something can reach us 95 + 100; `gt2` + home to heal and shop at 90 gold below 75% health 96 + 100
    (home at 150 gold alone, `gt1`, 89 + 102); final `v5-squads-vs-v4` + `v4-vs-v5-squads` (+ casts at enemies in
    range and while backing off) 106 + 104 = 210/256; `v5-squads-vs-CB` 121/128 (median 1,122 rounds)
  - `v5-vs-CB`: v5 as committed in c427862 against CB, 115/128
  - v6 stall fixes (altar walks, break-through, altar gates, trapped and contested captures): `stall-v6-vs-v5` +
    `stall-v5-vs-v6` 64 + 71 = 135/256 against v5; `stallmaps-*` the 13 stall maps (03fan, 02the-pack,
    01boss-battle, 01shortcut, 04standing-stones, ...), where v6 never stands still 100+ turns and v5 does 30 times.
    00reverse-spiral and 00rushbait-v2: the two spawns are one tile apart, and v5 (and CB) stand on their spawns
    hitting the enemy next door for 2,000 rounds (spawn healing: no deaths, no farming, 0-0). v6 doesn't count an
    enemy on its own spawn as camping ours and leaves a spawn it is hit on every turn: `spawnfix-pool-v6-vs-v5` +
    `spawnfix-pool-v5-vs-v6` 63 + 70 = 133/256 against v5; v6 beats CB there 1007-133 and 1015-0.
  - v6 walks home instead of recalling when the spawn is no more steps away than the recall takes turns (5; 3 with
    Home): `walkhome-v6-vs-v5` + `walkhome-v5-vs-v6` (the current code) 64 + 69 = 133/256 against v5, median v6 win
    1,107 rounds (1,182 before); recalls started within 5 steps of the spawn ~50 a side over the pool (v5 ~700).
  - v6 prizes (rich, quick groups in the middle third, held like Mite; `draft.prize_groups`):
    `prize-final-v6-vs-v5` + `prize-final-v5-vs-v6` 67 + 70 = 137/256 against v5 (gem margin +8.9k over both
    sides, +5.1k before); on the 17 prize maps v6 takes the prizes 487 times to v5's 299 (355 to 367 before);
    `prize-final-v6-vs-CB` 119/128
  - v6 takes even fights (counts itself, needs at least the enemies' health between us and our allies):
    `fight-final-v6-vs-v5` + `fight-final-v5-vs-v6` 99 + 89 = 188/256 against v5 (inflated: v5 runs from even
    fights), `fight-final-v6-vs-CB` 123/128; v6 kills 1,488 champions and loses 835 against v5 (1,059 / 996 before)
  - v6 sends the whole team at an altar gate no party can clear and waits for the squad before going in:
    `squad-final-v6-vs-v5` + `squad-final-v5-vs-v6` 107 + 86 = 193/256 against v5, `squad-final-v6-vs-CB` 124/128;
    deaths to camps 2.26 -> 2.01 per 1,000 rounds (01boss-battle 110 -> 50)
  - v6 steps out of awake camps' reach before recalling when no enemy is near: `retreat-final-v6-vs-v5` +
    `retreat-final-v5-vs-v6` 95 + 96 = 191/256 (gem margin +58k), `retreat-final-v6-vs-CB` 124/128; deaths to camps
    2.01 -> 1.34 per 1,000 rounds (CB 1.03); Cassi & Issac deaths to camps 0.66-0.81 -> 0.36-0.47 a game
  - v7 (melee swings before stepping back, walks home around enemies, monsters before clusters, herds as
    whole-team targets, banking before round 2,000, ranged gap-close): `v7-final-v7-vs-v6` + `v7-final-v6-vs-v7`
    84 + 78 = 162/256 against v6, `v7-final-v7-vs-v5` + `v7-final-v5-vs-v7` 115 + 107 = 222/256 against v5
    (v6: 191), `v7-final-v7-vs-CB` 122/128. v6 against itself: team A wins 77/128.
  - v7 + focus fire (shared-memory byte 7) + recall started at the end of every safe turn (v7 as shipped):
    `v7-fr-v7-vs-v6` + `v7-fr-v6-vs-v7` 81 + 93 = 174/256 against v6, `v7-fr-v7-vs-v5` + `v7-fr-v5-vs-v7`
    109 + 109 = 218/256 against v5, `v7-fr-v7-vs-CB` 125/128. Each part alone: `zzfocus-*` 167 + 209 + 121,
    `zzprerec-*` 158 + 211 + 125; `zzboth2-*` (+ melee step to the focus target, dropped) 170 + 209 + 125.
  - Chasing the enemy we hit as far as we see it (Mite's long chases), dropped: `zzchase-*` (into the enemy third
    too) 174 + 208 + 125 (v6 / v5 / CB), `zzchase2-*` (not into the enemy third) 179 + 200 + 125, `zzchase3-*`
    (back off when any other enemy is within 8 tiles unless the enemies' health is below ours) 136 + 198 + 121.
  - Cassi & Issac gold, all dropped (`ci-*`, details in `current-similarity-to-mite.md`; wins vs v7 / v6 / CB,
    baseline `v8g-*` 138 / 170 / 125): pairing 107 / 162 / 126, higher recall / fight lines 133 / 164 / 124, both
    114 / 143 / 125, catch-up captures 114 / 146 / 123, own cluster groups 122 / 165 / 124, catch-up + clusters
    130 / 157 / 125.
  - v8 + hidden-camp awareness (a hit nothing in sight explains blocks recalls for 3 rounds and steps out of the
    unseen camp tiles' reach; retreats and back-offs go around awake camps' reach):
    `v8g-v8-vs-v7` + `v8g-v7-vs-v8` 64 + 74 = 138/256 against v7, `v8g-v8-vs-v6` + `v8g-v6-vs-v8` 86 + 84 =
    170/256, `v8g-v8-vs-CB` 125/128; deaths to camps 959 -> 610 over the five pools. Dropped: hurt champions
    walking around other groups' reach (`v8s3-*`, 141 / 170 / 124, camp deaths 615).
  - v8 + herd rally of four (a herd no party can clear goes in once four bodies are within 8 tiles, not the whole
    team; from platform match `01a1d718`, 00stampede 0-1120, where the whole-team wait never gathered in 670
    rounds; the current code): `rally-A-v8-vs-v7` + `rally-A-v7-vs-v8` 68 + 72 = 140/256, `rally-A-v8-vs-v6` +
    `rally-A-v6-vs-v8` 85 + 84 = 169/256, `rally-A-v8-vs-CB` 125/128; the code before, re-run with the dead-champion
    guard (`rally-base-*`): 140 / 173 / 125. On 00stampede, 00pilgrimage and 01starvation herd captures 40-27 ->
    53-15. Dropped: + a wounded herd needs only a pair (`rally-AB-*`, 139 / 171 / 124, herd captures 54-19).
  - v8 + escort (on those maps the champion carrying a monolith's bag marks itself in shared-memory byte 6 bits
    1-7 and the others guard it): `v8e-v8-vs-v7` + `v8e-v7-vs-v8` 69 + 61 = 130/256 against v7
    (gem margin +1.5k), `v8e-v8-vs-v6` + `v8e-v6-vs-v8` 83 + 93 = 176/256 (+48.7k), `v8e-v8-vs-CB` 126/128.
    00contest: 3 of 4 mirror games won (before the escort 0 of 4). Monolith herds from an earlier round, dropped
    (`zzmh-*`, the two monolith-only maps against v7 / v6 / v5 / CB, both sides): from round 400 / 500 / 600 / 700
    / 800 / 900 won 9 / 11 / 10 / 11 / 13 / 13 of 16.
  - v8 before the escort (monoliths holding every gem in reach are whole-team herds from round 800, ahead or not):
    `v8-final-v8-vs-v7` + `v8-final-v7-vs-v8` 65 + 61 = 126/256 against v7 (gem margin -1.3k: even),
    `v8-final-v8-vs-v6` + `v8-final-v6-vs-v8` 83 + 91 = 174/256 against v6 (v7 re-run the same day: `v8base-*` 80 +
    92 = 172), `v8-final-v8-vs-CB` 125/128. 03homonoliths 1200-0 in all four mirror games (v7: 0-0). Dropped:
    `v8a-*` (+ herds kept as whole-team targets after `lone_risk` clears) 122 / 149 / 121 (v7 / v6 / CB);
    `v8m-*` (the monolith fix through a per-scoring herd set: more fuel each rescore, so ~100 of 128 games
    differ from v7) 136 / 149 / 124.
  - **Only the `v7-final-*`, `v7-fr-*`, `v8*`, `ci-*`, `rally-*`, `platform-v7-*` and `zz*` folders exist.** `replays/` was deleted by mistake on 2026-11-11: every other run
    listed here, `platform-v5`, `platform-v6-*`, `mite-wins`, the layouts and most of `analysis-tools/farming`
    are gone until re-downloaded / re-run (see "Lost replays" in `current-similarity-to-mite.md`).
    `replays/analysis-tools/v7/` holds the scripts and cached results of the v7 analysis.
  - `nautilus-vs-CB-mite-maps`: the 5 Mite maps; `error-maps-*`: crash investigations
- `replays/mite-wins/*.json`: 115 Mite wins, named by match id. Match to a map by `match.mapHash`; Mite's team is
  `match.outcome`.
- Reading output: `.repl26a` is a zip; use `unzip -p X.repl26a team-a.stdout | tr -d '\000'` (lines split at about
  1018 characters, so print one record per line). The JSON summary (`--statistics FILE --json`) has `events[]`
  (gemCollection, gemSubmission, death, kill, buyItem, itemCombination, wardPlacement, campClear, fuelExhausted),
  `championTimelines`, `teamTimelines`, `roster` and `match` (outcome, roundsCompleted, mapHash).
- Profiling fuel: copy the bot to a throwaway `bots/zz_x`, wrap functions to record `cambc.fuel_remaining()` before
  and after each call, print heavy turns. If fuel *rises* during a call, the turn ran out and resumed. Delete the
  copy afterwards.

## Engine facts learned the hard way

- Fuel: 2.5M per turn for Python (about 4.2M on the first play turn). Rough costs on a 60x60 map: list/buffer lookup
  ~1k, `field.get()` ~4k, full-map `field.compute` ~150k, `export_linear_buffer()` ~30k, `cambc.champions()` ~50k,
  `is_alive()` ~14k each, `camp.camp_group()` ~40k, `vision.camps()` ~70k. Cache anything that never changes.
- Running out of fuel pauses the bot and resumes it next round (a lost turn), shown as a `fuelExhausted` event.
- Games are deterministic but chaotic: any change flips roughly 10 maps each way. Judge changes on the full pool
  (wins, median gems, median margin), not single maps.
- Reading a unit that died or left sight this turn (often to our own attack) raises "Unit is not in vision" even
  when `is_visible()` returned True. Read once, guarded.
- A dead champion has position (-1, -1); `ward_placement_tiles()` can raise "Invalid metadata" (guard it).
- Camps stand on their group's spawn tiles and never move. Camps don't appear to heal between visits.
- `DistanceField.export_linear_buffer()` returns a `memoryview` of format `"H"`, row-major (`y*width + x`); don't
  cast it again. A `compute` with no walls gives exact Chebyshev distance.
- `cambc.champions(team)` returns all handles, including dead and out of sight.
- Draft: our own pick shows in `cambc.draft.current_draft()` only from the next draft turn. `game_map.camp_groups()`
  order is the same in draft and play.
- Moving onto a known occupied tile raises (use `try_move`). A stunned champion can't act: check `buffs().has_stun()`.
- 02guardians: every tile next to the only altar is a wall, hole or monolith, so banking needs a monolith killed.
- `vision.camp_at(tile)` reads one camp; far cheaper than `vision.camps()` (builds every visible camp) when only the
  few camps in reach matter. A full-map `DistanceField.compute` on a 100x100 map costs ~1-2M, not ~150k.
- A champion on its own spawn tile but inside an awake camp's range got **no spawn healing** for 60+ rounds and kept
  the camp awake (04plaza: a golem by our altar reaches part of our spawn). Step out of reach, don't wait.
- CB stalls 04lines after ~round 1,000 (thousands of out-of-fuel turns, both teams stop scoring): a game that hasn't
  reached 1,000 gems by then ends at round 2,000 with whatever was banked.
- Draft memory: champions read it back **zero-padded to 1,024 bytes**, whatever length the draft submitted. The
  champions' first turn starts in round 1 with ~4.55M fuel and is tight: pure-Python loops cost thousands of fuel
  per item, so first-turn work (decoding the plan, per-group setup) must use slices / one-call conversions.
- Abilities: `ability.use(target)`; one successful cast per turn. A dash moves up to 2 tiles **without** using the
  walk, and raises "Destination is unreachable within movement range" for an illegal tile. A spell with
  `exclusive_with_movement` ends the walk for the turn (attacking is still allowed). An attack reset gives the attack
  back. `valid_tiles()` raises ValueError for an attack reset (no casting range). Replay summaries don't log casts;
  infer them from per-round `monsterDamageDone` / `shieldingDone` jumps in `championTimelines`, or read them from
  the replay's action log (`replay_actions.py`).
- Altar locks: `submit_gems` at an altar with an enemy lock is a basic attack on the lock and raises "Altar is
  locked and champion cannot attack it" when our attack is used up (a hit earlier in the turn, or a ranged
  champion that walked). Five hits remove it; `vision.altar_lock_tiles(Team.ENEMY)` shows it. Placing a lock:
  `me.consumables()[int(ConsumableType.ALTAR_LOCK)].use(altar)`, within 2 tiles.
- Teleport crystals: `.use(tile)` within 3 tiles works through walls with no vision of the landing tile; then
  `is_teleporting()` for three turns, when every action raises. A draft bot can't call `camp.position()`.
- Camps only reach their own attack range (`camp.attack_range()`: wolf 3, elk 4, golem 4, monolith 5). An awake
  camp near an altar is no reason to wait if an altar tile is out of its reach (04horseshoes).
- Mirror matches between near-equal bots snowball: the same map can end 1000-300 either way. The same logic
  scored 167 and then 155 of 256 against v6 after a change that only moved fuel use: judge a change on several
  opponents (v6, v5 and CB, about 6 minutes for the five pools) and on what it was built to change.
- `cancel_recall()` at the start of a turn leaves the whole turn free (move, attack, cast), and a new recall can
  be started at its end (one start and one cancel per turn). A recall started after our actions ticks at that
  turn's end, so keeping it next turn lands a turn sooner. Shared-memory byte 7 is the focus target (`bot.py`).
- A cast can kill us in our own turn (a damaging stun on a Ren retaliates): afterwards `me.position()` is
  (-1, -1) and `Bitboard.set` / `is_set` on it raise "Invalid metadata". Check before going on with the turn.
- A ranged champion's walk uses its basic attack, but a dash is not a walk (dash, then attack works) and an
  attack reset after the walk gives the attack back (walk, reset, attack works): `Bot.close_in`.
- Shell: zsh does not split `$var` into words. A loop like `set -- $pair; rm -rf dir/$2` runs `rm -rf dir/`.
  Never build an `rm -rf` path from a variable without checking it is non-empty.
- `vision.camp_tiles()` holds live camps only; a dead camp leaves its tile free until the group is captured.
- Never special-case a map by name: find the map *type* from features the draft can see (camp types, walks from
  both spawns, rewards) so unseen maps get the same behaviour. Map names in comments are evidence only.
- `vision.champions(team)` can raise "No visible entity of this kind occupies the tile" when a champion on a
  visible tile died this turn; a champion killed earlier in its own turn reads position (-1, -1).
- Camps see through bushes, we don't: a camp in a bush hits us while `vision.awake_camp_tiles()` shows nothing
  (02fields). A hit nothing in sight explains is a hidden camp (`Bot.note_hit`); the static camp tiles
  (`camp_layout[0]`) tell where it can be.
- Walks only see camps in sight: a ring of camps looks open where we can't see it (02the-pack), and a champion
  walking there paces between two tiles for ever. A live camp's tile seeds a walk field, so a walk "to the altar"
  stops next to a camp on the altar's ring (01shortcut). A champion can be boxed in by the tiles of the group it
  stands in (a group three wide, or a corner).
