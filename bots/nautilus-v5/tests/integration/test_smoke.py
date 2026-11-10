"""Real-engine smoke test: nautilus must play every pool map without a single ``bot error``.

``main.py`` catches every exception and prints ``bot error: ...``, so crashes never stop a
match; this test digs them out of the replay's stdout instead. ``--release`` matches the
platform build. Skipped unless pytest is run with ``--engine``.
"""

from __future__ import annotations

import re
import subprocess
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[4]
CAMBC = REPO_ROOT / ".venv" / "bin" / "cambc"
POOL = ["00collision", "00corners", "00elkring", "00expanse", "00interlock", "00lanes", "00monolith", "00packs"]
ROUNDS = 300

pytestmark = pytest.mark.engine


def team_stdout(replay: Path, team: str = "a") -> list[str]:
    """Readable lines of a team's stdout (the log is padded with NUL runs)."""
    data = zipfile.ZipFile(replay).read(f"team-{team}.stdout")
    text = b"\n".join(m.group() for m in re.finditer(rb"[^\x00]+", data)).decode("utf-8", "replace")
    return [line for line in text.splitlines() if line.strip()]


def run_match(map_name: str, out_dir: Path, bot_a: str = "nautilus-v5", bot_b: str = "CB",
              rounds: int = ROUNDS) -> Path:
    if not CAMBC.exists():
        pytest.skip(f"cambc CLI not found at {CAMBC}")
    cmd = [str(CAMBC), "run", bot_a, bot_b, "--map", map_name, "--rounds", str(rounds), "--release",
           "-o", str(out_dir)]
    proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, f"cambc run failed:\n{proc.stdout}\n{proc.stderr}"
    replays = sorted(out_dir.glob("*.repl26a"), key=lambda p: p.stat().st_mtime)
    assert replays, f"no replay written:\n{proc.stdout}\n{proc.stderr}"
    return replays[-1]


@pytest.mark.parametrize("map_name", POOL)
def test_no_bot_errors(map_name: str, tmp_path: Path) -> None:
    replay = run_match(map_name, tmp_path)
    errors = [line for line in team_stdout(replay) if "bot error" in line]
    assert not errors, f"{len(errors)} bot error line(s) on {map_name}, first ones:\n" + "\n".join(errors[:10])
