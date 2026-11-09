# Cambridge Battlecode – Magic Water

Python bots for Cambridge Battlecode (SDK 5.0.1). Our main bot is **`bots/nautilus`**.

## Game rules (always loaded)

@GameRules.md

## API reference

The full Python bot API is in `BotAPIPython.md` (~170 KB, so it is not auto-loaded).
Search or read the relevant section before writing or changing bot code. Don't guess
method names or signatures.

The strategy we are going to use is in `mite-analysis.md`.
Read the relevant sections to guide you in what the overall goal of the strategy we are going to use is

## Layout

- `bots/nautilus/src/`: the bot that ships. `main.py` is the entry point (draft vs. gameplay dispatch,
  catches every exception and prints `bot error: ...`), `bot.py` holds the gameplay logic, plus `draft.py` and `randomness.py`.
- `bots/nautilus/tests/`: host-side tests (unit / property / integration / contract). They run against a
  **fake `cambc`** in `tests/fakes/cambc`, not the real engine.
- `bots/CB`, `bots/first-bot`: older/reference bots, used as opponents. Not linted.
- `maps/`: map pool (`*.map26a`). `replays/`: match output (git-ignored).
- `sdk/`: engine SDK sources. Don't edit.

## Running matches

The `cambc` CLI lives in the venv (it's not on PATH): `.venv/bin/cambc`. Run from the repo root.

```bash
.venv/bin/cambc run nautilus CB --map 00expanse            # full match, replay goes to replays/
.venv/bin/cambc run nautilus CB --map 00expanse --rounds 300 --release   # platform-like build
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

- `scripts/run_matches.py`: plays nautilus vs CB on maps; saves `<map>.json`, `.repl26a`, `results.csv` (map, rounds,
  winner, gems, `bot_errors`) and `batch.log`. Options: `--maps a b`, `--jobs` (default 8), `--out replays/<name>`,
  `--bot`, `--opponent`, `--rounds`. It runs everything through one `cambc run-batch` call with a compiled-bot cache
  (`CAMBC_WASMTIME_CACHE`, default `.cambc/wasmtime-cache`): the full pool takes about 1 minute. A match's cost is
  almost all startup (build + compile), and `cambc run` rebuilds both bots every time; parallel `cambc run`s also
  race on `bots/<name>/.cambc/build/bot.wasm` ("expected at least one module field"). Our bot is always team A.
- `replays/analysis-tools/` (git-ignored):
  - `fuel_compare.py BEFORE_DIR AFTER_DIR`: wins, gems, bot errors, out-of-fuel turns, maps that flipped.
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
  infer them from per-round `monsterDamageDone` / `shieldingDone` jumps in `championTimelines`.
