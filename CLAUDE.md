# Cambridge Battlecode – Magic Water

Python bots for Cambridge Battlecode (SDK 5.0.0). Our main bot is **`bots/nautilus`**.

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
