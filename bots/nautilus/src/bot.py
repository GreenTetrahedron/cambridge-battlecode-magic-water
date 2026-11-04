"""Champion decisions. main.py dispatches here after the draft.

Type cheat-sheet
* Vec2          - a map tile / position with integer `.x` and `.y` (north is +y).

* Bitboard      - a map-sized grid of booleans (one bit per tile). Supports
                      `& | ~ ^` plus `is_set(pos)`, `set(pos, val)`, `count()`,
                      `positions() -> list[Vec2]` and `is_empty()`.
                      NOTE: `a &= b` / `a |= b` modify `a` IN PLACE.

* DistanceField - a map-sized grid of ints (path distances), read with ``get(pos)``.

* Unit          - base class of `Champion` and `Camp` (`position()`,
                      `health() -> float`, `is_visible() -> bool`).

* Camp          - one neutral monster (wolf, elk, gem/gold cluster, monolith).
* CampGroup     - cardinally connected camps that are captured / respawn together.

* ItemType      - a shop item (an `int` subclass with `.cost()`).
"""

from __future__ import annotations  # annotations are never evaluated -> zero fuel cost

import struct
from typing import TYPE_CHECKING, Optional

from randomness import below

import cambc
from cambc import game_map

if TYPE_CHECKING:  # only seen by editors / type checkers, never run in the sandbox
    from cambc import Bitboard, Camp, Champion, ItemType, Unit, Vec2
    from cambc.game_map import CampGroup, CampGroupState

    # Cached result of the one-off camp scan:
    # (union of every spawn tile, [(group, that group's spawn tiles), ...])
    CampLayout = tuple[Bitboard, list[tuple[CampGroup, Bitboard]]]

Team, Item = cambc.Team, cambc.ItemType
DEPOSIT_THRESHOLD: int = 35            # carrying this many. so walk to the nearest altar anywhere
VISIBLE_ALTAR_THRESHOLD: int = 5       # carrying this many and an altar is in vision so tribute there


def distance(a: Vec2, b: Vec2) -> int:
    """Chebyshev distance: diagonals count as one step (same metric as ranges)."""
    return a.chebyshev_distance(b)


def tiles_around(position: Vec2, radius: float) -> Bitboard:
    """Bitboard of every tile within Chebyshev ``radius`` of ``position``."""
    tiles: Bitboard = cambc.Bitboard()
    tiles.draw_chebyshev(position, radius)
    return tiles


def blocked_tiles() -> Bitboard:
    """Tiles we cannot step onto right now (our own tile is left free)."""
    # Combine terrain and visible occupants using native bitboard operations.
    blocked: Bitboard = (game_map.walls() | game_map.holes() | game_map.altars()
                         | game_map.spawn_region(Team.ENEMY) | cambc.vision.champion_tiles()
                         | cambc.vision.camp_tiles() | cambc.vision.teleport_tiles())
    blocked.set(cambc.me().position(), False)
    return blocked


def move_towards_closest(goals: Bitboard) -> bool:
    """Take one step towards the nearest set tile in ``goals``.

    Returns True if we actually moved. ``goals`` is masked in place.
    """
    me: Champion = cambc.me()
    origin: Vec2 = me.position()

    # If cannot move or already on a target tile
    if not me.can_move() or goals.is_set(origin):
        return False

    # Only free goals or occupied camp tiles can seed the field.
    blocked: Bitboard = blocked_tiles()
    goals &= (~blocked | cambc.vision.camp_tiles())
    if goals.is_empty():
        return False
    if goals.count() == 1 and not blocked.is_set(goals.positions()[0]):
        return me.move_towards(goals.positions()[0])

    # Expand from the goals until our current tile is reached.
    # compute_to(walls, roots, destinations, visited)
    field: cambc.DistanceField = cambc.DistanceField()
    field.compute_to(blocked & ~goals, goals, tiles_around(origin, 0), cambc.Bitboard())

    # Choose a reachable step with a smaller distance to the goal.
    reachable: Bitboard = blocked.reachable_tiles(origin, me.base_stats().base_move_speed)
    step: Vec2 = min([origin, *reachable.positions()], key=field.get)
    return step != origin and me.move_absolute(step)


def static_blocked_tiles() -> Bitboard:
    """Terrain we can never walk on: walls, holes, altars and the enemy spawn."""
    return (game_map.walls() | game_map.holes() | game_map.altars()
            | game_map.spawn_region(Team.ENEMY))


def nearest_altar(altars: Bitboard) -> Optional[Vec2]:
    """Altar in ``altars`` with the shortest walking route to a tile next to it.

    Uses terrain only (units move, so they are ignored here). Falls back to the
    Chebyshev-nearest altar if none can be reached by walking.
    """
    candidates: list[Vec2] = altars.positions()
    if not candidates:
        return None

    origin: Vec2 = cambc.me().position()
    if len(candidates) == 1:
        return candidates[0]

    # Tiles we could stand on to tribute: the ring of radius 1 around every altar.
    walls: Bitboard = static_blocked_tiles()
    approach: Bitboard = cambc.Bitboard()
    altar: Vec2
    for altar in candidates:
        approach |= tiles_around(altar, 1)
    approach &= ~walls

    # One search outward from us; it stops once the approach ring is reached.
    field: cambc.DistanceField = cambc.DistanceField()
    visited: Bitboard = cambc.Bitboard()
    field.compute_to(walls, tiles_around(origin, 0), approach, visited)
    approach &= visited

    best: Optional[Vec2] = None
    best_cost: int = 1 << 30
    for altar in candidates:
        ring: list[Vec2] = (tiles_around(altar, 1) & approach).positions()
        if ring:
            cost: int = min(field.get(tile) for tile in ring)
            if cost < best_cost:
                best, best_cost = altar, cost

    if best is None:  # nothing reachable on foot: just pick the closest as the crow flies
        best = min(candidates, key=lambda a: distance(origin, a))
    return best


def get_visible_enemies() -> list[Champion]:
    """Find out which team is the enemy team that is in the vision of current champion"""

    enemy_team = Team.opponent(cambc.me().team())
    
    # Return a list of only the visible champions on that team
    return cambc.vision.champions(enemy_team)


def attack_first_in_range(targets: list[Camp] | list[Champion]) -> bool:
    """Basic-attack the weakest visible target in range. Returns True if we attacked.

    ``targets`` is sorted in place.
    """
    # Compute the attack mask once, rather than once per visible target.
    me: Champion = cambc.me()
    if not targets or not me.can_attack():
        return False
    attack_tiles: Bitboard = me.attack_tiles()

    # Target weakest opponent first, make actual priority later
    targets.sort(key=lambda x: x.health())

    target: Unit
    for target in targets:
        if target.is_visible() and attack_tiles.is_set(target.position()) and target.health() > 0:
            me.attack(target)
            return True

    return False


def attack_enemies(enemies: list[Champion]) -> None:
    me: Champion = cambc.me()
    
    # check if we were able to attack them
    if attack_first_in_range(enemies):
        return
    # enemy out of attack reach so move towards them
    if me.can_move():
        # Find the closest enemy
        closest_enemy = min(enemies, key=lambda e: me.position().chebyshev_distance(e.position()))

        if move_towards_closest(tiles_around(closest_enemy.position(), 1)):
            # since we moved, check if the enemy is now in range
            attack_first_in_range(enemies)
    return


class Bot:
    # Per-champion state survives between turns.
    chosen_stat: Optional[int]          # index into the shard tuple in buy_items (0=STR, 1=FOCUS, 2=HP)
    camp_layout: Optional[CampLayout]   # filled once by farm_camps, see CampLayout above
    respawn_at: dict[int, int]          # camp group index -> round number it respawns
    focused_altar: Optional[Vec2]       # altar we are heading to / tributing at. None when not depositing

    def __init__(self) -> None:
        # Pick one stat and keep buying it.
        self.chosen_stat = None
        self.camp_layout = None
        self.respawn_at = {}
        self.focused_altar = None

    def play_turn(self) -> None:
        me: Champion = cambc.me()

        # A tribute channel blocks actions so just let it finish
        # focused_altar is cleared by deposit() once the bag is empty.
        if me.is_submitting_gems():     # NOTE try to implement some sort of "can I finish this tribute before die?"
            return                      # will allow the bot to decide whether to commit or flee or attack

        # group up logic
        

        # Priority 1: enemies in vision attack or chase
        enemies: list[Champion] = get_visible_enemies()
        if enemies:
            attack_enemies(enemies)
            return

        # Priority 2: deposit gems if either deposit condition holds
        if self.deposit():
            return

        # Priority 3: default to farming
        self.farm_camps()

    def buy_items(self) -> None:
        # Spend only on power shards of the randomly chosen stat.
        me: Champion = cambc.me()
        item: ItemType = (Item.POWER_SHARD_OF_STRENGTH, Item.POWER_SHARD_OF_FOCUS,
                          Item.POWER_SHARD_OF_HEALTH)[self.chosen_stat]
        count: int = me.gold_count() // item.cost()
        if count and me.can_buy(item, count):
            me.buy(item, count)

    def farm_camps(self) -> None:
        # Attack a camp already in range, otherwise move toward the nearest camp tiles.
        if attack_first_in_range(cambc.vision.camps()):
            return

        # Executed once
        # Spawn locations never change. Cache their union, then remove only groups
        # we can currently see respawning. Keep unseen camps as exploration goals.
        if self.camp_layout is None:
            spawns: Bitboard = cambc.Bitboard()
            # Find camp groups - Camps are grouped into sections, hence why theyre clustered in the map
            groups: list[tuple[CampGroup, Bitboard]] = [
                (group, group.spawn_tiles()) for group in game_map.camp_groups()
            ]

            # Mark each camp's position in spawns bitboard
            for _, tiles in groups:
                spawns |= tiles

            # Store in camp_layout
            self.camp_layout = spawns, groups

        spawns, groups = self.camp_layout
        goals: Bitboard = spawns.copy()
        visible: Bitboard = cambc.vision.visible_tiles()

        # if camp is respawning then remove it from our goal
        now: int = cambc.round_number()
        i: int
        group: CampGroup
        tiles: Bitboard
        for i, (group, tiles) in enumerate(groups):
            if not (tiles & visible).is_empty():
                # Alive | RewardAvailable | Respawning; only readable while a spawn tile is in vision
                state: CampGroupState = group.state()
                # check if the camp is respawning
                if isinstance(state, game_map.CampGroupRespawning):
                    self.respawn_at[i] = now + state.timer  # timer: int, rounds remaining
                else:
                    self.respawn_at.pop(i, None)
            if self.respawn_at.get(i, 0) > now:
                goals &= ~tiles

        # Fresh vision after movement may reveal a camp already in range.
        if move_towards_closest(goals):
            attack_first_in_range(cambc.vision.camps())

    def deposit(self) -> bool:
        """Walk to an altar and tribute. Returns True while in the deposit state.

        Enter when (a) carrying >= DEPOSIT_THRESHOLD gems -> nearest altar on the map,
        or (b) carrying >= VISIBLE_ALTAR_THRESHOLD gems and an altar is in vision.
        The chosen altar is kept in ``self.focused_altar`` so it is only looked up once.
        """
        me: Champion = cambc.me()
        gems: int = me.gem_count()

        # Bag is empty (tribute finished, or gems lost on death): leave the deposit state.
        if gems < 1:
            self.focused_altar = None
            return False

        # Pick an altar only when we are not already heading to one.
        if self.focused_altar is None:
            if gems >= DEPOSIT_THRESHOLD:
                self.focused_altar = nearest_altar(game_map.altars())
            elif gems >= VISIBLE_ALTAR_THRESHOLD:
                visible_altars: Bitboard = game_map.altars() & cambc.vision.visible_tiles()
                # we have an alter in our vision so set that as our focused alter
                if not visible_altars.is_empty():
                    self.focused_altar = nearest_altar(visible_altars)

            if self.focused_altar is None:
                return False  # neither condition met so farm

        altar: Vec2 = self.focused_altar

        # Not adjacent yet: step towards any free tile next to the altar.
        # (Altars themselves are blocked, so never path onto the altar tile.)
        if distance(me.position(), altar) > 1:
            move_towards_closest(tiles_around(altar, 1))

        # Adjacent (possibly after this turn's step): start the tribute channel.
        if distance(me.position(), altar) <= 1:
            me.submit_gems(altar)

        return True