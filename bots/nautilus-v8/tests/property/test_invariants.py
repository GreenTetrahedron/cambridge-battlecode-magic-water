"""Hypothesis property tests: invariants that must hold on *any* map.

Answers are checked against the independent reference code in ``helpers.py``
(plain BFS over tuple sets), never against the fake engine's own algorithms.
Run thoroughly with ``HYPOTHESIS_PROFILE=ci``.
"""

from __future__ import annotations

from dataclasses import dataclass

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

import bot
import farming
import randomness
from bot import Bot
from cambc import Vec2, World
from helpers import INF, bfs_distances, chebyshev, tiles

# Every test builds its own World, so the autouse fixtures in conftest.py are harmless here.
fixtures_ok = settings(suppress_health_check=[HealthCheck.function_scoped_fixture])

Tile = tuple[int, int]


@dataclass
class Layout:
    width: int
    height: int
    walls: set[Tile]
    holes: set[Tile]
    floor: list[Tile]  # free tiles in row-major order


@st.composite
def layouts(draw, min_size: int = 4, max_size: int = 10, min_floor: int = 6) -> Layout:
    width = draw(st.integers(min_size, max_size))
    height = draw(st.integers(min_size, max_size))
    cells = draw(st.lists(st.sampled_from("....#o"), min_size=width * height, max_size=width * height))
    walls = {(i % width, i // width) for i, c in enumerate(cells) if c == "#"}
    holes = {(i % width, i // width) for i, c in enumerate(cells) if c == "o"}
    floor = [(i % width, i // width) for i, c in enumerate(cells) if c == "."]
    assume(len(floor) >= min_floor)
    return Layout(width, height, walls, holes, floor)


def build(layout: Layout) -> World:
    world = World(width=layout.width, height=layout.height, vision_radius=max(layout.width, layout.height))
    for x, y in layout.walls:
        world.walls.set(Vec2(x, y))
    for x, y in layout.holes:
        world.holes.set(Vec2(x, y))
    return world


def distinct(draw, pool: list[Tile], n: int) -> list[Tile]:
    return draw(st.lists(st.sampled_from(pool), min_size=n, max_size=n, unique=True)) if n else []


# ----------------------------------------------------------------- move_towards_closest


@fixtures_ok
@given(data=st.data(), layout=layouts())
def test_move_towards_closest_steps_down_the_reference_distance(data: st.DataObject, layout: Layout) -> None:
    n_allies = data.draw(st.integers(0, min(3, len(layout.floor) - 2)))
    me_at, *ally_at = distinct(data.draw, layout.floor, 1 + n_allies)
    all_tiles = [(x, y) for y in range(layout.height) for x in range(layout.width)]
    goals = set(data.draw(st.lists(st.sampled_from(all_tiles), min_size=1, max_size=6)))

    world = build(layout)
    me = world.act_as(world.add_ally(me_at))
    for a in ally_at:
        world.add_ally(a)

    board = bot.tiles_around(Vec2(0, 0), 0)
    board.clear()
    for g in goals:
        board.set(Vec2(*g))

    moved = bot.move_towards_closest(board)
    new = (me.pos.x, me.pos.y)

    free = set(layout.floor) - set(ally_at)
    dist = bfs_distances(free, goals & free)

    assert new in free, "stepped onto a blocked tile"
    assert moved == (new != me_at)
    assert chebyshev(me_at, new) <= 1
    if me_at in goals:
        assert not moved, "already on a goal"
    elif dist.get(me_at, INF) == INF:
        assert not moved, "no goal reachable, so it should hold"
    else:
        assert moved, "a goal is reachable, so it should step"
        assert dist[new] == dist[me_at] - 1


# ----------------------------------------------------------------- nearest_altar


@fixtures_ok
@given(data=st.data(), layout=layouts(min_floor=4))
def test_nearest_altar_is_a_candidate_with_the_cheapest_walk(data: st.DataObject, layout: Layout) -> None:
    n_altars = data.draw(st.integers(1, min(4, len(layout.floor) - 1)))
    me_at, *altar_at = distinct(data.draw, layout.floor, 1 + n_altars)
    candidates = set(data.draw(st.lists(st.sampled_from(altar_at), min_size=1, unique=True)))

    world = build(layout)
    world.act_as(world.add_ally(me_at))
    for a in altar_at:
        world.altars.set(Vec2(*a))
    altars_before = world.altars.copy()

    subset = world.altars.copy()
    subset.clear()
    for a in candidates:
        subset.set(Vec2(*a))

    best = bot.nearest_altar(subset)
    assert best is not None
    assert (best.x, best.y) in candidates
    assert world.altars == altars_before

    if len(candidates) > 1:
        walkable = set(layout.floor) - set(altar_at)
        dist = bfs_distances(walkable, [me_at])

        def cost(altar: Tile) -> float:
            ring = [t for t in walkable if chebyshev(t, altar) <= 1]
            return min((dist.get(t, INF) for t in ring), default=INF)

        costs = {a: cost(a) for a in candidates}
        cheapest = min(costs.values())
        if cheapest < INF:
            assert costs[(best.x, best.y)] == cheapest
        else:  # nothing walkable: Chebyshev fallback
            assert chebyshev(me_at, (best.x, best.y)) == min(chebyshev(me_at, a) for a in candidates)


def test_nearest_altar_of_nothing_is_none(world: World) -> None:
    world.act_as(world.add_ally((1, 1)))
    assert bot.nearest_altar(world.altars.copy()) is None


# ----------------------------------------------------------------- shared memory claims


@fixtures_ok
@given(group=st.none() | st.integers(0, 300), allies=st.integers(1, 6))
def test_claims_round_trip_and_stay_in_their_byte(group: int | None, allies: int) -> None:
    world = World(width=4, height=4)
    team = [world.add_ally((i % 4, i // 4)) for i in range(allies)]
    me = world.act_as(team[-1])
    rank = farming.ally_rank(me)
    assert rank == allies - 1
    farming.write_claim(rank, group)
    expected = 0 if group is None or group >= 255 else group + 1
    assert world.shared[rank] == expected
    assert sum(1 for i, value in enumerate(world.shared) if value and i != rank) == 0
    world.act_as(team[0])
    claims = farming.other_claims(team[0])
    assert claims == ({} if expected == 0 or allies == 1 else {expected - 1: [rank]})


# ----------------------------------------------------------------- whole turns


@fixtures_ok
@given(data=st.data(), layout=layouts(min_size=6, max_size=12, min_floor=14))
def test_random_turns_never_crash_or_mutate_cached_boards(data: st.DataObject, layout: Layout) -> None:
    n_altars = data.draw(st.integers(0, 2))
    n_camps = data.draw(st.integers(0, 4))
    n_enemies = data.draw(st.integers(0, 2))
    me_at, *rest = distinct(data.draw, layout.floor, 1 + n_altars + n_camps + n_enemies)
    altar_at, rest = rest[:n_altars], rest[n_altars:]
    camp_at, enemy_at = rest[:n_camps], rest[n_camps:]

    world = build(layout)
    world.vision_radius = data.draw(st.integers(2, 6))
    me = world.act_as(world.add_ally(me_at, gems=data.draw(st.integers(0, 60))))
    for a in altar_at:
        world.altars.set(Vec2(*a))
    if camp_at:
        split = data.draw(st.integers(1, len(camp_at)))
        world.add_camp_group(camp_at[:split], hp=data.draw(st.integers(1, 30)))
        if camp_at[split:]:
            group = world.add_camp_group(camp_at[split:])
            if data.draw(st.booleans()):
                group.set_respawning(data.draw(st.integers(1, 20)))
    for e in enemy_at:
        world.add_enemy(e, hp=data.draw(st.integers(1, 30)))

    cached = [world.walls, world.holes, world.altars, *world.spawns, *(g.spawn_tiles() for g in world.groups)]
    snapshot = [b.copy() for b in cached]

    randomness._state = None
    b = Bot()
    for _ in range(data.draw(st.integers(1, 8))):
        world.round += 1
        world.act_as(me)
        me.submitting = False  # the fake never finishes a channel on its own
        b.take_turn()  # any cambc.Error here is a crash the real engine would log as "bot error"

    assert all(
        after is before
        for after, before in zip(
            [world.walls, world.holes, world.altars, *world.spawns, *(g.spawn_tiles() for g in world.groups)],
            cached,
            strict=True,
        )
    )
    assert [tiles(c) for c in cached] == [tiles(s) for s in snapshot], "a cached engine board was mutated"
    assert (me.pos.x, me.pos.y) in set(layout.floor) - set(altar_at)
