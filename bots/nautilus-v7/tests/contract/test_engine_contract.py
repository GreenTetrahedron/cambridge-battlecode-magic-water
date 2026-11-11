"""Contract between the real engine and the fake in ``tests/fakes/cambc``.

``probe_bot/src/main.py`` defines ``facts()``: a list of engine behaviours the fake copies
(DistanceField rules, vision errors, cached boards, error messages, shard cost, ...).

* ``test_fake_matches_measured_facts`` runs ``facts()`` against the **fake** (fast, always on).
* ``test_engine_matches_measured_facts`` runs the probe bot in the **real engine** for one
  round (``--engine`` only) and checks every champion reported the same facts.

Both compare against ``MEASURED`` below, so an engine upgrade that changes a rule fails the
engine test; fix the fake first, then ``MEASURED``, then any bot tests that relied on it
(see the ``_fake.py`` docstring).
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import zipfile
from pathlib import Path
from typing import Any

import pytest

from cambc import Vec2, World

PROBE_SRC = Path(__file__).resolve().parent / "probe_bot" / "src" / "main.py"
REPO_ROOT = Path(__file__).resolve().parents[4]
CAMBC = REPO_ROOT / ".venv" / "bin" / "cambc"

# Measured on 00expanse (80x80) with cambc 5.0.0. Map-independent facts only.
MEASURED: dict[str, Any] = {
    # DistanceField.compute_to / compute on an 80x80 board
    "any_or_all_near": 2,  # destination 2 away
    "any_or_all_far": 5,  # stops only once *all* destinations are reached
    "vis": 121,  # ...after finishing whole layers (11x11)
    "unreach_dest_vis": 6391,  # an unreachable destination explores everything reachable
    "near_with_unreach": 2,
    "visited_cleared": True,  # `visited` is cleared before the search
    "dest_is_root_vis": 1,  # destination == root: only layer 0
    "compute_vis": 6391,
    "compute_far": 77,
    "compute_max3": 49,  # max_distance=3 -> 7x7
    "compute_max3_4": 65535,  # unvisited tiles read 65535
    "dest_in_wall_vis": 6399,  # a destination inside walls is unreachable
    "two_roots": 4,
    # unseen enemy champion
    "unseen_health": "raise Error",
    "unseen_is_alive": "True",
    "unseen_team": "1",
    "unseen_attack_range": "raise Error",
    "unseen_max_health": "raise Error",
    # own champion on round 1
    "can_attack": True,
    "can_move": True,
    "gems": 0,
    "gold": 0,
    "is_sub": False,
    "submit_far": "Error:No gems to submit.",  # gem check comes before altar validation
    "unseen_group_state": "Error",
    # cached vs fresh boards
    "spawn_tiles_cached": True,
    "walls_cached": True,
    "altars_cached": True,
    "vt_cached": False,
    "ct_cached": False,
    # shop
    "s1": "30",
}

# Facts whose value depends on where the champion stands; any listed value is fine.
MAP_DEPENDENT: dict[str, set[Any]] = {
    "move_far": {"Error:Known occupied destination.", "Error:Destination is unreachable within movement range."},
    "move_onto_ally": {"notadj", "Error:Known occupied destination."},
}
IGNORED = {"camps_seen"}


def load_facts():
    """Compile only the imports and ``facts()`` from the probe (its module body runs an infinite loop)."""
    tree = ast.parse(PROBE_SRC.read_text())
    keep = [
        n
        for n in tree.body
        if isinstance(n, (ast.Import, ast.ImportFrom)) or (isinstance(n, ast.FunctionDef) and n.name == "facts")
    ]
    namespace: dict[str, Any] = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(PROBE_SRC), "exec"), namespace)
    return namespace["facts"]


def check(facts: dict[str, Any]) -> None:
    unknown = set(facts) - set(MEASURED) - set(MAP_DEPENDENT) - IGNORED
    assert not unknown, f"probe reports facts this test does not know about: {sorted(unknown)}"
    missing = set(MEASURED) - set(facts)
    assert not missing, f"probe no longer reports: {sorted(missing)}"
    diffs = {k: (facts[k], v) for k, v in MEASURED.items() if facts[k] != v}
    assert not diffs, "facts differ (got, expected): " + json.dumps(diffs, indent=1)
    for key, allowed in MAP_DEPENDENT.items():
        if key in facts:
            assert facts[key] in allowed, f"{key}={facts[key]!r} not in {allowed}"


def test_fake_matches_measured_facts() -> None:
    world = World(width=80, height=80)
    me = world.act_as(world.add_ally((40, 40)))
    world.add_ally((41, 40))  # adjacent ally for move_onto_ally
    world.add_enemy((70, 70))  # out of vision
    world.altars.set(Vec2(10, 70))
    world.add_camp_group([(5, 75)])  # out of vision
    facts = load_facts()()
    check(facts)
    assert facts["move_onto_ally"] == "Error:Known occupied destination."
    assert me.pos == Vec2(40, 40)


def probe_lines(replay: Path) -> list[str]:
    data = zipfile.ZipFile(replay).read("team-a.stdout")
    return [m.group().decode("utf-8", "replace") for m in re.finditer(rb"[^\x00]+", data)]


@pytest.mark.engine
def test_engine_matches_measured_facts(tmp_path: Path) -> None:
    if not CAMBC.exists():
        pytest.skip(f"cambc CLI not found at {CAMBC}")
    cmd = [
        str(CAMBC),
        "run",
        "nautilus-v7/tests/contract/probe_bot",
        "CB",
        "--map",
        "00expanse",
        "--rounds",
        "1",
        "-o",
        str(tmp_path),
    ]
    proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, f"cambc run failed:\n{proc.stdout}\n{proc.stderr}"
    replay = max(tmp_path.glob("*.repl26a"), key=lambda p: p.stat().st_mtime)

    text = "\n".join(probe_lines(replay))
    assert "PROBE_ERR" not in text, text
    reports = [json.loads(line[len("PROBE ") :]) for line in text.splitlines() if line.startswith("PROBE {")]
    assert reports, f"no PROBE lines in team-a.stdout:\n{text[:2000]}"
    for facts in reports:  # one per champion
        check(facts)
