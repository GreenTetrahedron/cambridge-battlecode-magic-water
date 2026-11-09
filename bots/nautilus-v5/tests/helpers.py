"""Independent reference implementations used to check the bot's answers.

Kept deliberately simple (sets of tuples, plain BFS) so they are obviously
correct and share no code with either the bot or the fake engine.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable

Tile = tuple[int, int]
INF = float("inf")


def bfs_distances(free: set[Tile], sources: Iterable[Tile]) -> dict[Tile, int]:
    """8-way walking distance from the nearest source, moving only through ``free`` tiles."""
    dist: dict[Tile, int] = {}
    queue: deque[Tile] = deque()
    for s in sources:
        if s in free and s not in dist:
            dist[s] = 0
            queue.append(s)
    while queue:
        x, y = queue.popleft()
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (x + dx, y + dy)
                if n in free and n not in dist:
                    dist[n] = dist[(x, y)] + 1
                    queue.append(n)
    return dist


def tiles(board) -> set[Tile]:
    """Bitboard -> set of (x, y)."""
    return {(p.x, p.y) for p in board.positions()}


def chebyshev(a: Tile, b: Tile) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))
