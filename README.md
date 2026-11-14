# Team Magic Water — Cambridge Battlecode 2026

Our team's bot for **Cambridge Battlecode 2026** (`cambc2026a`), written in Python on SDK 5.0.1.
The bot is called **nautilus**. We saw the biggest rise in elo after releasing v6 (236 W / 141 L in ranked platform games)


## Strategy

The plan is to win the economy: earn more gold and gems than the other team, die as little as possible, and
fight only when we have the numbers.

- **Draft.** Each team size has a fixed pick order, with a few changes for some map types. The draft can see the
  whole map, so it also writes a map plan to draft memory. The plan holds each camp group's zone, the home altar,
  the first emblem and which champions open on which groups.
- **Farming.** Camps are fought in pairs or trios, and then one champion captures the whole reward while the
  others move on. We farm our own third first and the middle later, and never the enemy's third. Rich middle
  groups are held through their respawns. Groups too tough for a squad get the whole team at once.
- **Banking.** We bank small amounts often, at the altar nearest our spawn. On monolith maps the champion
  carrying the 200-gem bag gets an escort.
- **Shopping.** We spend nearly all our gold on every spawn visit and finish one emblem family at a time.
- **Going home.** Champions recall at 45% health, and only from somewhere safe. They walk home instead when walking
  is quicker, and step out of a camp's reach first, including camps hidden in bushes. A recall starts at the end
  of every safe turn, so it lands a turn sooner when we need it and costs nothing when we don't.
- **Fighting.** We take even fights and back off from losing ones. All our champions hit the same target, and
  abilities are used as soon as they're ready.

We never special-case a map by name. Map types are detected from what the draft can see, so maps we've never seen
get the same behaviour.

## Versions

Every version is kept in `bots/` and has to beat the one before it. Mirror results add up wins from both sides.

| Version | Main change | Result |
|---|---|---|
| v4 | Split farming, home-side banking, shopping, ability casting | 117/128 vs CB |
| v5 | Squads with one capturer, altar locks | 210/256 vs v4 |
| v6 | Holding rich middle groups, even fights, stall fixes | 191/256 vs v5 |
| v7 | Focus fire, a recall started every safe turn, ranged gap-close | 174/256 vs v6 |
| v8 | Monolith herds and escorts, awareness of hidden camps | 140/256 vs v7, 125/128 vs CB |

## Running it

The `cambc` CLI is in `.venv`, so run commands from the repo root.

```bash
.venv/bin/cambc run nautilus-v8 CB --map 00expanse
```

```bash
.venv/bin/python scripts/run_matches.py --bot nautilus-v8 --opponent nautilus-v7 --out replays/my-run
```

```bash
.venv/bin/python -m pytest
```

`scripts/run_matches.py` plays the full 128-map pool in about a minute. However it doesn't work anymore as there are no maps to play in since the competition ended.

`scripts/scrape_version.py` downloads our platform games for analysis. 

## Layout

```
bots/nautilus-v8/src/   the bot: main.py, bot.py, draft.py, map_plan.py, farming.py, casting.py, shopping.py
bots/nautilus-v8/tests/ unit, property, integration and contract tests, run against a fake engine
bots/nautilus-v4..v7/   older versions which were kept as opponents to verse against each newer version
bots/CB/                our reference opponent
scripts/                match runner and platform scraper
```
