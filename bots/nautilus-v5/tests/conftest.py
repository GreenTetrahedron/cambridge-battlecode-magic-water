"""Shared pytest setup for the nautilus bot.

* Puts the fake ``cambc`` (tests/fakes) and the bot sources (src/) on sys.path,
  so ``import bot`` works on a normal Python and talks to the fake engine.
* Gives every test a fresh ``World`` (no state leaks between tests).
* Engine-backed tests (marked ``engine``) are skipped unless ``--engine`` is given.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings

# Importing the bot must not drop host-compiled .pyc files into src/__pycache__:
# `cambc bundle` zips everything under src/, so they would ship with the submission.
sys.dont_write_bytecode = True

TESTS_DIR = Path(__file__).resolve().parent
BOT_DIR = TESTS_DIR.parent
REPO_ROOT = BOT_DIR.parent.parent

for path in (TESTS_DIR, TESTS_DIR / "fakes", BOT_DIR / "src"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import cambc  # noqa: E402  (the fake, thanks to the path setup above)

assert Path(cambc.__file__).is_relative_to(TESTS_DIR / "fakes"), "tests must run against the fake cambc"

# Hypothesis profiles: quick by default, thorough in CI (HYPOTHESIS_PROFILE=ci).
settings.register_profile(
    "dev", max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow]
)
settings.register_profile(
    "ci", max_examples=400, deadline=None, suppress_health_check=[HealthCheck.too_slow], print_blob=True
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--engine", action="store_true", help="also run tests that start the real cambc engine")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--engine"):
        return
    skip = pytest.mark.skip(reason="needs the real engine; run with --engine")
    for item in items:
        if "engine" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def world() -> cambc.World:
    """An empty 20x20 world with no champions (draft phase until you add one)."""
    return cambc.World(width=20, height=20)


@pytest.fixture(autouse=True)
def _fresh_bot_state():
    """Reset module-level state in the bot between tests."""
    import draft
    import map_plan
    import randomness

    def reset() -> None:
        randomness._state = None
        draft._plan = draft._analysis = None
        map_plan._loaded, map_plan._tried = None, False

    reset()
    yield
    reset()
