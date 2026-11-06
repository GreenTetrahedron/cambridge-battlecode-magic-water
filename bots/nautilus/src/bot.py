"""Champion decisions. main.py dispatches here after the draft.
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

SM_LEADER_X: int = 0      # shared-memory byte offsets, see layout above
SM_LEADER_Y: int = 1
SM_LEADER_AWAY: int = 2   # round stamp while the leader is retreating / recalling / healing, else 0
SM_STAMP: int = 7
LEASH_RADIUS: int = 4     # follower further than this from the leader drops everything and regroups
FOLLOW_RADIUS: int = 2    # idle followers settle this close to the leader
STALE_ROUNDS: int = 2     # leader data older than this many rounds is ignored

RECALL_HEALTH_FRACTION: float = 0.3   # below this share of max health: go home and heal
THREAT_RADIUS: int = 5                # awake camps this close can hit us (Monolith range is 5)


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


def move_towards_closest(goals: Bitboard, avoid: Optional[Bitboard] = None) -> bool:
    """Take one step towards the nearest set tile in ``goals``.

    ``avoid``: extra tiles treated as walls (e.g. camp spawn tiles waiting to respawn, which we
    must not step on). Our own tile is never avoided, so we can always step off it.
    Returns True if we actually moved. ``goals`` is masked in place.
    """
    me: Champion = cambc.me()
    origin: Vec2 = me.position()

    # If cannot move or already on a target tile
    if not me.can_move() or goals.is_set(origin):
        return False

    # Only free goals or occupied camp tiles can seed the field.
    blocked: Bitboard = blocked_tiles()
    if avoid is not None:
        blocked |= avoid
        blocked.set(origin, False)
    goals &= (~blocked | cambc.vision.camp_tiles())
    if goals.is_empty():
        return False
    # The SDK's move_towards knows nothing about ``avoid``, so only shortcut without it.
    if avoid is None and goals.count() == 1 and not blocked.is_set(goals.positions()[0]):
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


def round_stamp(round_number: int) -> int:
    """Encode a round into 1..255 for byte 7; 0 is reserved for 'never written'."""
    return round_number % 255 + 1


def current_leader() -> Optional[Champion]:
    """Lowest-ID allied champion that is alive (readable without vision)."""
    alive: list[Champion] = [c for c in cambc.champions(Team.ALLY) if c.is_alive()]
    return min(alive, key=int) if alive else None


def write_leader_position(position: Vec2) -> None:
    """Leader only: publish our tile in bytes 0-1 and stamp it with the round."""
    # Clamp both ways: bytes() raises ValueError outside 0..255.
    cambc.shared_memory.write(SM_LEADER_X, bytes((max(0, min(position.x, 255)), max(0, min(position.y, 255)))))
    cambc.shared_memory[SM_STAMP] = round_stamp(cambc.round_number())


def is_fresh_stamp(stamp: int) -> bool:
    """True if ``stamp`` was written within the last STALE_ROUNDS rounds."""
    now: int = cambc.round_number()
    return stamp != 0 and any(stamp == round_stamp(now - age) for age in range(STALE_ROUNDS + 1))


def read_leader_position() -> Optional[Vec2]:
    """Leader tile from shared memory, or None if it was never written or is stale."""
    memory = cambc.shared_memory  # a cambc.SharedMemoryBuffer: index for bytes, read/write for slices
    if not is_fresh_stamp(memory[SM_STAMP]):
        return None
    return cambc.Vec2(memory[SM_LEADER_X], memory[SM_LEADER_Y])


def write_leader_away(away: bool) -> None:
    """Leader only: tell followers whether we are heading home (so they should not follow)."""
    cambc.shared_memory[SM_LEADER_AWAY] = round_stamp(cambc.round_number()) if away else 0


def leader_is_away() -> bool:
    """Followers: the leader recently said it is retreating to spawn."""
    return is_fresh_stamp(cambc.shared_memory[SM_LEADER_AWAY])


def is_safe_to_recall() -> bool:
    """Recall is cancelled by any damage, so only start it with no visible threat nearby."""
    me: Champion = cambc.me()
    if get_visible_enemies():
        return False
    return (cambc.vision.awake_camp_tiles() & tiles_around(me.position(), THREAT_RADIUS)).is_empty()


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
    # health() raises for units that left vision mid-turn, so those sort last (and are skipped below).
    targets.sort(key=lambda x: x.health() if x.is_visible() else 1 << 30)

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
    chosen_stat: int          # index into the shard tuple in buy_items (0=STR, 1=FOCUS, 2=HP)
    camp_layout: Optional[CampLayout]   # filled once by farm_camps, see CampLayout above
    respawn_at: dict[int, int]          # camp group index -> round number it respawns
    focused_altar: Optional[Vec2]       # altar we are heading to / tributing at. None when not depositing
    retreating: bool                    # this turn we were going home (recall / walk / heal on spawn)
    respawn_blockers: Bitboard          # last farm scan: spawn tiles of visible respawning groups (keep off)

    def __init__(self) -> None:
        # Pick one stat and keep buying it.
        self.chosen_stat = 1
        self.camp_layout = None
        self.respawn_at = {}
        self.focused_altar = None
        self.retreating = False
        self.respawn_blockers = cambc.Bitboard()

    def play_turn(self) -> None:
        me: Champion = cambc.me()
        if not me.is_alive():
            return  # dead: nothing to move (shopping can go here later)

        # Squad: everyone follows the lowest-ID living ally.
        leader: Optional[Champion] = current_leader()
        if leader is None or leader == me:
            # Leader plays normally, then publishes where it ended up this turn.
            self.take_turn(None)
            # We can die during our own turn (e.g. attack retaliation); a dead leader's tile is
            # meaningless, so let the stamp go stale and the next-lowest ID take over.
            if me.is_alive():
                write_leader_position(me.position())
                write_leader_away(self.retreating)
        elif leader_is_away():
            # The leader is going home to heal: don't drag the whole squad back with it.
            self.take_turn(None)
        else:
            # Prefer the leader's live position if we can see it; else shared memory.
            anchor: Optional[Vec2] = (leader.position() if leader.is_visible()
                                      else read_leader_position())
            self.take_turn(anchor)

    def take_turn(self, anchor: Optional[Vec2]) -> None:
        """One turn of decisions. ``anchor`` is the leader tile to stay near;
        None means act alone (we are the leader, or leader info is stale).
        """
        me: Champion = cambc.me()
        self.retreating = False

        # A tribute channel blocks actions so just let it finish
        # focused_altar is cleared by deposit() once the bag is empty.
        if me.is_submitting_gems():     # NOTE try to implement some sort of "can I finish this tribute before die?"
            return                      # will allow the bot to decide whether to commit or flee or attack

        # Recall channel: nothing else is allowed. Damage cancels it, and next turn we re-decide.
        if me.is_recalling():
            self.retreating = True
            return

        # Priority 0: low health -> recall (or walk home if recalling would be interrupted)
        if self.retreat():
            self.retreating = True
            return

        # Priority 1: enemies in vision attack or chase
        enemies: list[Champion] = get_visible_enemies()
        if enemies:
            attack_enemies(enemies)
            return

        # Priority 2 (followers only): too far from the leader -> regroup first
        if anchor is not None and distance(me.position(), anchor) > LEASH_RADIUS:
            if move_towards_closest(tiles_around(anchor, FOLLOW_RADIUS), avoid=self.respawn_blockers):
                attack_first_in_range(cambc.vision.camps())
            return

        # Priority 3: deposit gems (followers only use altars near the leader)
        if self.deposit(anchor):
            return

        # Priority 4: farm (followers only farm camps near the leader)
        if self.farm_camps(anchor):
            return

        # Nothing to do near the leader: tighten up around it
        if anchor is not None and distance(me.position(), anchor) > FOLLOW_RADIUS:
            move_towards_closest(tiles_around(anchor, FOLLOW_RADIUS), avoid=self.respawn_blockers)

    def retreat(self) -> bool:
        """Go home to heal when badly hurt. Returns True if that used our turn.

        - On our spawn and not at full health: stay put (spawn heals us at turn end).
        - Below RECALL_HEALTH_FRACTION and nothing threatening nearby: start a recall.
        - Below it but threatened (recall would be cancelled by damage): walk towards spawn.
        """
        me: Champion = cambc.me()
        health: float = me.health()
        max_health: float = me.max_health()
        spawn: Bitboard = game_map.spawn_region(Team.ALLY)  # cached board: copy before mutating

        if spawn.is_set(me.position()):
            return health < max_health

        if health >= max_health * RECALL_HEALTH_FRACTION:
            return False

        if is_safe_to_recall():
            me.recall()
            return True

        # Threatened: break line of fire on foot; melee can still swing at an enemy on the way.
        move_towards_closest(spawn.copy())
        attack_first_in_range(get_visible_enemies())
        return True

    def buy_items(self) -> None:
        # Spend only on power shards of the randomly chosen stat.
        me: Champion = cambc.me()
        item: ItemType = (Item.POWER_SHARD_OF_STRENGTH, Item.POWER_SHARD_OF_FOCUS,
                          Item.POWER_SHARD_OF_HEALTH)[self.chosen_stat]
        count: int = me.gold_count() // item.cost()
        if count and me.can_buy(item, count):
            me.buy(item, count)

    def farm_camps(self, anchor: Optional[Vec2] = None) -> bool:
        """Attack a camp in range, otherwise move toward the nearest camp tiles.

        With an ``anchor`` (leader tile), only camps close to it are goals.
        Returns True if we attacked or moved.
        """
        if attack_first_in_range(cambc.vision.camps()):
            return True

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
        goals: Bitboard = cambc.Bitboard()
        capturing: Bitboard = cambc.Bitboard()   # spawn tiles of visible groups with a reward to capture
        blockers: Bitboard = cambc.Bitboard()    # spawn tiles of visible groups waiting to respawn
        visible: Bitboard = cambc.vision.visible_tiles()
        live_camps: Bitboard = cambc.vision.camp_tiles()

        # Build goals per group state. Only a RewardAvailable group's empty spawn tiles are worth
        # standing on: standing on a respawning group's tile blocks its respawn (timer stuck at 0).
        now: int = cambc.round_number()
        i: int
        group: CampGroup
        tiles: Bitboard
        for i, (group, tiles) in enumerate(groups):
            if (tiles & visible).is_empty():
                # Out of sight: explore it unless we last saw it respawning and it is not due yet.
                if self.respawn_at.get(i, 0) <= now:
                    goals |= tiles
                continue

            # Alive | RewardAvailable | Respawning; only readable while a spawn tile is in vision
            state: CampGroupState = group.state()
            if isinstance(state, game_map.CampGroupRespawning):
                # timer 0 means "blocked by an occupied spawn tile": still respawning, not a target.
                self.respawn_at[i] = now + max(state.timer, 1)
                blockers |= tiles
                continue

            self.respawn_at.pop(i, None)
            if isinstance(state, game_map.CampGroupRewardAvailable):
                capturing |= tiles
                goals |= tiles
            else:
                # Alive: head for the camps themselves (we stop next to them), not their empty tiles.
                live: Bitboard = tiles & live_camps
                goals |= tiles if live.is_empty() else live  # unseen camps (e.g. in a bush): explore
        self.respawn_blockers = blockers

        position: Vec2 = cambc.me().position()

        if anchor is not None:
            # Followers only pick camps near the leader.
            # -1 so standing next to the camp still keeps us inside the leash.
            goals &= tiles_around(anchor, LEASH_RADIUS - 1)

        # Standing on a respawning group's tile blocks its respawn: step off it, towards our goal
        # if we have one (stepping off "anywhere" can lead straight back onto it next turn).
        if blockers.is_set(position):
            if not move_towards_closest(goals, avoid=blockers):
                move_towards_closest(tiles_around(position, 1) & ~spawns, avoid=blockers)
            return True

        # Standing on a capturable spawn tile = capturing its reward (needs 5 quiet rounds).
        # Hold here; don't let a 1-tile shift of the leader pull us off mid-capture.
        if capturing.is_set(position):
            return True

        # Leader: a teammate is already capturing a camp we can see, so wait for it
        # rather than retargeting (that made the squad oscillate and never capture).
        if anchor is None and not (capturing & cambc.vision.champion_tiles(Team.ALLY)).is_empty():
            return True

        # Path around respawning tiles: the shortest route to the next camp often crosses the
        # camp we just captured, and stepping on it would block its respawn.
        if move_towards_closest(goals, avoid=blockers):
            attack_first_in_range(cambc.vision.camps())
            return True
        return False

    def deposit(self, anchor: Optional[Vec2] = None) -> bool:
        """Walk to an altar and tribute. Returns True while in the deposit state.

        Enter when (a) carrying >= DEPOSIT_THRESHOLD gems -> nearest altar on the map,
        or (b) carrying >= VISIBLE_ALTAR_THRESHOLD gems and an altar is in vision.
        The chosen altar is kept in ``self.focused_altar`` so it is only looked up once.
        With an ``anchor`` (leader tile), only altars close to it are allowed.
        """
        me: Champion = cambc.me()
        gems: int = me.gem_count()

        # Bag is empty (tribute finished, or gems lost on death): leave the deposit state.
        if gems < 1:
            self.focused_altar = None
            return False

        # Followers: only altars near the leader (-1 so the tribute tile stays in the leash).
        allowed: Bitboard = game_map.altars()
        if anchor is not None:
            allowed = allowed & tiles_around(anchor, LEASH_RADIUS - 1)  # new board, cache untouched
            if self.focused_altar is not None and not allowed.is_set(self.focused_altar):
                self.focused_altar = None  # leader moved away, so don't go there alone

        # Pick an altar only when we are not already heading to one.
        if self.focused_altar is None:
            if gems >= DEPOSIT_THRESHOLD:
                self.focused_altar = nearest_altar(allowed)
            elif gems >= VISIBLE_ALTAR_THRESHOLD:
                visible_altars: Bitboard = allowed & cambc.vision.visible_tiles()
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