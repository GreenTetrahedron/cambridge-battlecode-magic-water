"""Consumables, used the way Mite uses them (mite-analysis.md section 5.1; read from 114 Mite replays).

Altar lock (10 gold, carry one):
- Bought with the change left after the shards (10-29 gold), and only once the opponent has banked about a third
  of the gems it needs. Mite's lowest opponent score at a purchase is 318.
- Almost never placed (3 of 211 bought): only when the opponent is about to win and one of its champions is at an
  altar in reach. All three were at an opponent score of 931 or more, with an enemy next to the altar.
- An enemy lock on our altar: stand next to it and tribute every turn. The engine turns each try into a basic
  attack on the lock; five remove it (see Bot.tribute).

Teleport crystal (10 gold, carry one; three tiles in any direction through anything, after a three-turn channel):
- A shortcut through walls (72% of Mite's hops) and holes (28%), nearly always the full three tiles, and only where
  it replaces a walk of at least nine tiles (the median is 65). No ward is needed to see the landing tile.
- Map dependent: none on 00anvil, 36 a game on 01concentrated-wealth and 03twisty. Mite buys it before the shards,
  so each trip from the spawn carries one.
- We find the hops as we walk (see bot.hop_spot): the walk field we already compute shows when a tile in reach is
  much closer to the goal than we are. The first champion to see one sets a shared-memory byte, and from then on
  everyone buys a crystal on each spawn visit.
- Switched off (HOPS_ENABLED): it works (about 850 hops over the pool, 92% of them replacing a walk of nine tiles
  or more, no errors), but did not pay against nautilus-v4 over 256 games (the pool from both sides): 153 wins
  without hops, 140 with them, 142 with hops on banking trips only, 150 with hops only for walks of 20 or more.
  On maps with five or more hops a game our captures stayed the same and our deaths went from 6.5 to 8.4.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import cambc

if TYPE_CHECKING:
    from cambc import Champion

LOCK = cambc.ConsumableType.ALTAR_LOCK
CRYSTAL = cambc.ConsumableType.TP_CRYSTAL

HOPS_ENABLED: bool = False  # see above: measured, no gain yet
HOP_RANGE: int = 3  # a crystal reaches three tiles (Chebyshev), ignoring terrain
HOP_MIN_WALK: int = 9  # only hop to a tile this many steps closer to the goal (the channel alone costs three)
HOPS_BYTE: int = 6  # shared memory: bit 0 set once a hop like that was seen on this map (bits 1-7: bot.ESCORT_BYTE)

WIN_SCORE: int = 1000  # gems that win the game
LOCK_BUY_SCORE: int = 300  # opponent's banked gems from which we carry a lock
LOCK_USE_SCORE: int = 900  # opponent's banked gems from which any enemy at an altar gets it locked
LOCK_WATCH_SCORE: int = 700  # below this no bag wins the game: don't even look (a bag over 300 gems is unheard of)
LOCK_RANGE: int = 2  # a lock is placed on an altar within two tiles
LOCK_ENEMY_RANGE: int = 2  # an enemy this close to the altar is tributing or will be next turn


def carried(me: Champion, kind: cambc.ConsumableType) -> int:
    """How many of ``kind`` we hold (0 if the engine can't tell us)."""
    try:
        return me.consumables()[int(kind)].count()
    except (cambc.Error, IndexError):
        return 0


def hops_pay() -> bool:
    """A champion has seen a hop worth a crystal on this map."""
    return cambc.shared_memory[HOPS_BYTE] & 1 != 0


def note_hop() -> None:
    """Tell the team crystals pay off here."""
    value: int = cambc.shared_memory[HOPS_BYTE]
    if not value & 1:
        cambc.shared_memory[HOPS_BYTE] = value | 1


def wants_lock(gold: int, enemy_score: int, cost: int) -> bool:
    """Buy a lock with what the shards left over, once the opponent is a third of the way there."""
    return enemy_score >= LOCK_BUY_SCORE and gold >= cost


def must_lock(enemy_score: int, enemy_gems: int) -> bool:
    """An enemy at the altar with ``enemy_gems`` in its bag: lock when its tribute would win, or it is that close."""
    return enemy_score >= LOCK_USE_SCORE or enemy_score + enemy_gems >= WIN_SCORE
