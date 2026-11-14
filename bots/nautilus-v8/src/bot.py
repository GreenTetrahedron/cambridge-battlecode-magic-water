"""Champion decisions. main.py dispatches here after the draft."""

from __future__ import annotations  # annotations are never evaluated -> zero fuel cost

import contextlib
import operator
from typing import TYPE_CHECKING, Optional

import cambc
import casting
import consumables
import farming
import map_plan
import shopping
from cambc import game_map

if TYPE_CHECKING:  # only seen by editors / type checkers, never run in the sandbox
    from collections.abc import Callable

    from cambc import Bitboard, Camp, Champion, Unit, Vec2
    from cambc.game_map import CampGroup, CampGroupState

    # Cached result of the one-off camp scan:
    # (union of every spawn tile, [(group, that group's spawn tiles), ...])
    CampLayout = tuple[Bitboard, list[tuple[CampGroup, Bitboard]]]

Team, Item = cambc.Team, cambc.ItemType

# Tributes (mite-analysis.md section 4): bank small and often at the altar on our side.
DEPOSIT_THRESHOLD: int = 45  # carrying this many: walk to our home altar from anywhere
NEAR_ALTAR_THRESHOLD: int = 15  # carrying this many and a home-side altar is close: bank now
NEAR_ALTAR_RANGE: int = 8  # "close" for NEAR_ALTAR_THRESHOLD
MID_BAG_THRESHOLD: int = 25  # carrying this many and a home-side altar within MID_BAG_RANGE: bank
MID_BAG_RANGE: int = 20  # (Mite banks 17-25 gems even 9-25 tiles from the altar)
BANK_UNDER_FIRE_HEALTH: float = 0.6  # banking with at least this share of health: don't back off from enemies
WAIT_BANK_GEMS: int = 8  # waiting for our camp to respawn with this many: bank if the trip fits the wait
WAIT_BANK_SLACK: int = 2  # ...with this many turns to spare
UNKNOWN_CAMP_RANGE: int = 5  # a camp whose range we can't read reaches this far (Monolith, the longest)
BANK_STUCK_TURNS: int = 5  # this many turns in a row without a step towards our altar: it is walled off
BANK_RETRY_ROUNDS: int = 60  # ...so leave that altar alone this long and farm (or bank elsewhere)
BANK_WAIT_TURNS: int = 30  # waiting this long for awake camps by our altar to sleep: same
BANK_TRAIL: int = 6  # stepping back onto one of our last this many tiles is no progress
LAST_ROUND: int = 2000  # the game ends here, and only tributed gems count (GameRules: how to win)
END_BANK_WATCH: int = 150  # from this many rounds before the end, look at whether the bag still gets home
END_BANK_SPARE: int = 10  # ...and leave with this many rounds to spare

RESCORE_ROUNDS: int = 25  # re-check our farming target this often
SWITCH_FACTOR: float = 1.5  # only switch target for a group this much better (no flip-flopping)
PRIZE_WAIT_ROUNDS: int = 60  # wait next to a prize (draft.prize_groups) that respawns within this many rounds
PRIZE_HOLD_RANGE: int = 2  # ...this close to its tiles (not on them: that would block the respawn)
SIDE_TRIP_SLACK: int = 3  # a side trip while a prize respawns must end this many rounds before it is back
RALLY_RANGE: int = 8  # squad mates this close to a group too tough for one count as there
RALLY_WAIT: int = 20  # waiting this long for squad mates that don't come: leave the group for now
RALLY_SQUAD: int = 4  # ...a herd needs this many bodies, not the whole team (the opponents' 2-4 on 00stampede)
STUCK_TURNS: int = 5  # this many turns without moving or attacking: give the target up
GIVE_UP_ROUNDS: int = 20  # ...and leave that group alone for this long
BLOCKED_RESPAWN_GUESS: int = 10  # a respawn held up by someone standing on it: assume it takes this long
CAPTAIN_RANGE: int = 6  # a squad mate this close to a dead group, first in the capture order, captures it
YIELD_ROUNDS: int = 10  # ...and the others leave the group alone this long (a capture takes 5)
CAPTURE_GIVE_UP: int = 12  # on a dead group's tiles this long without the reward: an enemy contests it, leave
GATE_ROUND: int = 300  # from here the camps walling in our only altar tiles are a target (Mite: ~530-600)

RECALL_HEALTH_FRACTION: float = 0.45  # below this share of max health: go home and heal (section 6)
RECALL_GOLD: int = 100  # nothing to farm and this much gold: go home and shop (section 10)
HOME_RECALL_TURNS: int = 3  # a recall with a Home emblem (5 turn ends become 3)
# Shopping trips (mite-attack-farming-analysis.md section 6: Mite goes home more often and less hurt, so gold
# becomes items sooner). Home for gold alone at 150 measured no better, so gold sends us home only when hurt too.
GOLD_TRIP: int = 90  # this much gold and below GOLD_TRIP_HEALTH: go home to heal and shop
GOLD_TRIP_HEALTH: float = 0.75
IDLE_TURNS: int = 3  # this many turns in a row with nothing to farm: bank the bag, shop for a shard
THREAT_RADIUS: int = 5  # awake camps this close can hit us (Monolith range is 5)
# Hidden camps (v8). Camps see through bushes and we don't: a camp in a bush hits us while vision shows nothing, so
# is_safe_to_recall() says "safe", the recall starts, the camp's next hit cancels it, and we start it again until we
# die standing still [02fields: Vendetta recalled 7 turns in a row under an elk's hits; 470 such turns and 33 of 192
# deaths to camps in 128 games against v6]. A hit nothing in sight explains marks the camp tiles we can't see
# around us as a threat for UNSEEN_HIT_ROUNDS: no recall, step out of their reach (each group's longest range).
UNSEEN_HIT_ROUNDS: int = 3
CAMP_REACH: dict[int, int] = {
    int(cambc.CampType.WOLF): 3, int(cambc.CampType.ELK): 4, int(cambc.CampType.GOLEM): 4,
    int(cambc.CampType.MONOLITH): 5,
}  # fmt: skip
SHOP_MIN_GOLD: int = 30  # a shard costs 30: don't look at the shop with less

# Fighting (section 7): fight with numbers, near home; otherwise farm, and back off when outnumbered.
ENGAGE_RADIUS: int = 8  # allies this close count towards a fight
LOW_TARGET_HITS: int = 2  # an enemy we can kill in this many basic attacks is worth a fight alone
DANGER_RADIUS: int = 5  # outnumbered and an enemy this close: back off (spells reach 4 tiles)
REACH_RADIUS: int = 6  # only enemies this close count at all: they can reach us this turn or next
FIGHT_HEALTH: float = 0.5  # only champions with at least this share of health count / start a fight
CHASE_RANGE: int = 4  # never chase an enemy further away than this (it pulls us into its team)
CHASE_SHARE: float = 2 / 3  # never chase onto tiles in the enemy third
# Focus fire (mite-attack-farming-analysis.md section 10: in rounds where two or more Mite champions hit
# champions, 77% have them all on one target). The champion that hits an enemy marks it in shared memory and the
# others hit it too when it is in their range. One byte: enemy id + 1 (low 4 bits) and the round (high 4 bits).
FOCUS_BYTE: int = 7  # shared memory (bytes 0-5 are farming claims, 6 the hop flag and the escort)
FOCUS_FRESH: int = 1  # a mark this many rounds old still counts (our turns alternate with theirs)

# Escort ("protect the president", v8). Only on maps where monoliths hold every gem we can reach (Bot.monolith_herds),
# and only once one of us carries a monolith's bag. [v8 on 00contest: the team cleared a monolith, then left the
# capturer alone with 200 gems; it started the 20-turn tribute at the shared centre altar with two or three enemies
# around, was stunned twice (a stun cancels the tribute) and was killed, giving the enemy the 200 gems and the lead.]
# The carrier marks itself every turn; every other healthy champion drops its target, keeps within ESCORT_RANGE of
# it and hits the enemies nearest to it first. With enemies by it or by the altar, the carrier waits (backing off
# from close ones) until ESCORT_WANT escorts are within ESCORT_NEAR, for at most ESCORT_WAIT turns.
ESCORT_BYTE: int = 6  # shared memory bits 1-3: the carrier's claim rank + 1, bits 4-7: the round (bit 0: hops)
ESCORT_MIN_GEMS: int = 100  # a bag this big on such a map is a monolith's (or one taken from an enemy carrying one)
ESCORT_FRESH: int = 2  # a mark this many rounds old still counts (the carrier marks every turn, even channelling)
ESCORT_RANGE: int = 2  # escorts keep this close to the carrier
ESCORT_GUARD: int = 5  # enemies this close to the carrier are the escorts' targets
ESCORT_NEAR: int = 3  # allies this close to the carrier count as its escort
ESCORT_WANT: int = 2  # escorts the carrier waits for before going to an altar with enemies near
ESCORT_THREAT: int = 8  # enemies this close to the carrier or its altar: wait for the escort
ESCORT_WAIT: int = 15  # never wait longer than this many turns in a row (then bank anyway)

# Pre-started recall (section 10: every Mite turn ends with a recall and starts by cancelling it). A recall
# started after our moves and hits ticks at that turn's end; next turn, if we want to go home, we keep it and land
# a turn sooner (four of our turns instead of five, two instead of three with Home); otherwise we cancel it and
# play the turn. Any damage in between cancels it, as with every recall.
PRE_RECALL_FUEL: int = 300_000  # less fuel left than this at the end of a turn: don't bother

# Spawn camping (seen on 00interlock): our spawn heals us every turn, so fight from it.
SPAWN_GUARD_RADIUS: int = 4  # enemies this close to us while we stand on our spawn are campers
SALLY_HEALTH: float = 0.6  # step off the spawn to fight only with at least this share of health

WARD_BUSH_WAIT: int = 8  # with no bush in reach, wait this many rounds before warding open ground

# Fuel (2.5M a turn): running out loses the next turn. Optional work is skipped when a turn is already heavy.
OPTIONAL_FUEL: int = 1_000_000  # less left than this: no travel dash, no landing-dash search (one turn later)
TURN_REST_FUEL: int = 900_000  # kept for the rest of a turn (a walk, a hit, a ward) after a rescore step
RESCORE_DELAY_MAX: int = 5  # a scheduled rescore waits for fuel by no more than this many rounds
WALKS_FRESH: int = 2  # walks to the groups measured this many rounds ago are still used for scoring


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
    # Cached terrain plus what we see now; ``|`` makes a new board, so the cache is never touched.
    blocked: Bitboard = (
        static_blocked_tiles()
        | cambc.vision.champion_tiles()
        | cambc.vision.camp_tiles()
        | cambc.vision.teleport_tiles()
    )
    position: Vec2 = cambc.me().position()
    if position.x >= 0:  # (-1, -1): killed earlier in our own turn; setting it raises "Invalid metadata"
        blocked.set(position, False)
    return blocked


def move_towards_closest(
    goals: Bitboard,
    avoid: Optional[Bitboard] = None,
    caster: Optional[casting.Caster] = None,
    dash_far: int = 0,
    hop: Optional[Callable[[Vec2], bool]] = None,
) -> bool:
    """Take one step towards the nearest set tile in ``goals``.

    ``avoid``: extra tiles treated as walls (e.g. camp spawn tiles waiting to respawn, which we
    must not step on). Our own tile is never avoided, so we can always step off it.
    ``caster``: with a dash ready and the goals further than ``dash_far``, dash along the same walk field
    first (two free tiles: a dash doesn't use the walk), then step.
    ``hop``: called with a tile in teleport reach that is much closer to the goals than we are, when there is one
    (see hop_spot); it returns True if a teleport there has started, and that is our move.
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
    goals &= ~blocked | cambc.vision.camp_tiles()
    if goals.is_empty():
        return False
    # A dash is worth looking at only when ready and the goals aren't close (Chebyshev, no field needed).
    dashing: bool = (
        caster is not None
        and caster.has(casting.DASH) is not None
        and (goals & tiles_around(origin, dash_far)).is_empty()
        and cambc.fuel_remaining() >= OPTIONAL_FUEL
    )
    # A hop only pays across terrain: look for one only with a wall or hole in a crystal's reach.
    hopping: bool = (
        hop is not None
        and cambc.fuel_remaining() >= OPTIONAL_FUEL
        and not (static_blocked_tiles() & tiles_around(origin, consumables.HOP_RANGE)).is_empty()
    )
    # The SDK's move_towards knows nothing about ``avoid``, so only shortcut without it.
    if (
        not dashing
        and not hopping
        and avoid is None
        and goals.count() == 1
        and not blocked.is_set(goals.positions()[0])
    ):
        return try_move(lambda: me.move_towards(goals.positions()[0]))

    # Expand from the goals until our current tile is reached.
    # compute_to(walls, roots, destinations, visited)
    field: cambc.DistanceField = cambc.DistanceField()
    field.compute_to(blocked & ~goals, goals, tiles_around(origin, 0), cambc.Bitboard())

    if hopping and hop is not None:
        spot: Optional[Vec2] = hop_spot(field, origin, blocked)
        if spot is not None and hop(spot):
            return True

    dashed: bool = False
    if dashing and caster is not None:
        dashed = dash_along(field, origin, blocked, caster)
        if dashed:
            origin = me.position()
            # Dead at (-1, -1): Heart of Ruin's landing hit a Ren, whose retaliation killed us.
            if origin.x < 0 or goals.is_set(origin):
                return True

    # Choose a reachable step with a smaller distance to the goal.
    reachable: Bitboard = blocked.reachable_tiles(origin, me.base_stats().base_move_speed)
    step: Vec2 = min([origin, *reachable.positions()], key=field.get)
    return (step != origin and try_move(lambda: me.move_absolute(step))) or dashed


def hop_spot(field: cambc.DistanceField, origin: Vec2, blocked: Bitboard) -> Optional[Vec2]:
    """The free tile within a teleport crystal's reach that is closest to the goals of ``field`` (a walk field
    towards them), if it is at least HOP_MIN_WALK steps closer than we are; else None.

    The search behind ``field`` runs from the goals and stops when it reaches us, so every tile closer than us has
    its distance. If it never reached us there is no walk to compare with (on 01boss-battle camps wall the altar
    in, and hopping "closer" 36 times a game got nobody anywhere): no hop.
    """
    here: int = field.get(origin)
    if here < consumables.HOP_MIN_WALK or here >= farming.UNREACHED:
        return None
    steps = field.export_linear_buffer()
    width: int = game_map.width()
    best: Optional[Vec2] = None
    least: int = here - consumables.HOP_MIN_WALK
    for tile in (tiles_around(origin, consumables.HOP_RANGE) & ~blocked).positions():
        left: int = steps[tile.y * width + tile.x]
        if left <= least and (best is None or left < least):
            best, least = tile, left
    return best


def dash_along(field: cambc.DistanceField, origin: Vec2, blocked: Bitboard, caster: casting.Caster) -> bool:
    """Dash to the free tile two steps closer along ``field`` (a walk field towards our goals). Every tile two
    steps closer than us was reached by the search, so the field is valid there."""
    here: int = field.get(origin)
    if here >= farming.UNREACHED or here < 3:
        return False
    steps = field.export_linear_buffer()
    width: int = game_map.width()
    options: list[tuple[int, Vec2]] = []
    for tile in (tiles_around(origin, 2) & ~blocked).positions():
        left: int = steps[tile.y * width + tile.x]
        if left <= here - 2:
            options.append((left, tile))
    options.sort(key=operator.itemgetter(0))
    return caster.dash_to([tile for _, tile in options])


def step_out_of_reach(awake: Bitboard, only: Optional[Bitboard] = None) -> bool:
    """If an awake camp in ``awake`` can reach us, step towards the nearest tile none can reach (within ``only``
    if given). A champion in a camp's range keeps it awake, and on our spawn it also gets no healing [seen on
    04plaza]. Returns True if we were in reach and moved."""
    position: Vec2 = cambc.me().position()
    reach: Bitboard = cambc.Bitboard()
    for camp in (awake & tiles_around(position, THREAT_RADIUS)).positions():
        reach |= tiles_around(camp, THREAT_RADIUS)
    if not reach.is_set(position):
        return False
    goals: Bitboard = (only if only is not None else tiles_around(position, THREAT_RADIUS + 1)) & ~reach
    return not goals.is_empty() and move_towards_closest(goals)


def gate_step(goals: Bitboard, avoid: Optional[Bitboard] = None) -> Optional[Vec2]:
    """When live camps wall ``goals`` off from us: the next tile of the walk that treats camps as passable (a camp to
    clear, or a free tile towards one), or None when even that walk can't reach them or gets no closer.

    ``avoid``: extra tiles treated as walls, as in move_towards_closest. ``goals`` is masked in place.
    """
    origin: Vec2 = cambc.me().position()
    blocked: Bitboard = blocked_tiles() & ~cambc.vision.camp_tiles()
    if avoid is not None:
        blocked |= avoid
        blocked.set(origin, False)
    goals &= ~blocked
    if goals.is_empty() or goals.is_set(origin):
        return None
    field: cambc.DistanceField = cambc.DistanceField()
    field.compute_to(blocked & ~goals, goals, tiles_around(origin, 0), cambc.Bitboard())
    here: int = field.get(origin)
    if here >= farming.UNREACHED:
        return None
    best: Vec2 = min((tiles_around(origin, 1) & ~blocked).positions(), key=field.get)
    return best if field.get(best) < here else None


def walled_off(goals: Bitboard) -> bool:
    """No walk from us to ``goals`` around what blocks us now (camps and champions included)."""
    origin: Vec2 = cambc.me().position()
    blocked: Bitboard = blocked_tiles()
    goals = goals & ~blocked
    if goals.is_empty():
        return True
    if goals.is_set(origin):
        return False
    field: cambc.DistanceField = cambc.DistanceField()
    field.compute_to(blocked & ~goals, goals, tiles_around(origin, 0), cambc.Bitboard())
    return field.get(origin) >= farming.UNREACHED


def try_move(move: Callable[[], bool]) -> bool:
    """Run a move; a tile the engine knows is occupied (but our vision missed) just means no move."""
    try:
        return move()
    except cambc.Error:
        return False


# [the engine's wall board it was built from, the static board]. The engine hands out the same terrain board
# objects all game, so the cache is rebuilt only when the map itself changes (a new map in tests).
_static_blocked: list = []


def static_blocked_tiles() -> Bitboard:
    """Terrain we can never walk on: walls, holes, altars and the enemy spawn. Cached: never mutate it."""
    walls: Bitboard = game_map.walls()
    if not _static_blocked or _static_blocked[0] is not walls:
        _static_blocked[:] = [walls, walls | game_map.holes() | game_map.altars() | game_map.spawn_region(Team.ENEMY)]
    return _static_blocked[1]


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


def is_safe_to_recall() -> bool:
    """Recall is cancelled by any damage, so only start it when nothing can hit us soon: no enemy champion within
    REACH_RADIUS and no awake camp whose own range covers our tile (camps don't chase). Mite recalls from where it
    stands (mite-attack-farming-analysis.md section 6); waiting for an empty screen made us walk ten turns first."""
    position: Vec2 = cambc.me().position()
    for _, tile in located(get_visible_enemies()):
        if distance(position, tile) <= REACH_RADIUS:
            return False
    awake: Bitboard = cambc.vision.awake_camp_tiles() & tiles_around(position, THREAT_RADIUS)
    return awake.is_empty() or all(not reach.is_set(position) for reach, _ in Bot.camp_threats(awake))


def allied_health(me: Champion, radius: int, health_share: float) -> float:
    """Summed health of visible allies (not us) within ``radius`` with at least ``health_share`` of their health."""
    position: Vec2 = me.position()
    total: float = 0.0
    try:
        allies: list[Champion] = cambc.vision.champions(Team.ALLY)
    except cambc.Error:
        return 0.0
    for ally in allies:
        try:
            health: float = ally.health()
            if (
                int(ally) != int(me)
                and distance(position, ally.position()) <= radius
                and health >= health_share * ally.max_health()
            ):
                total += health
        except cambc.Error:
            continue
    return total


def ready_allies(me: Champion, radius: int, health_share: float) -> int:
    """Visible allies (not us) within ``radius`` with at least ``health_share`` of their health."""
    position: Vec2 = me.position()
    count: int = 0
    try:
        allies: list[Champion] = cambc.vision.champions(Team.ALLY)
    except cambc.Error:
        return 0  # an ally on a visible tile died this turn [04sanctum: "No visible entity of this kind..."]
    for ally in allies:
        try:
            if (
                int(ally) != int(me)
                and distance(position, ally.position()) <= radius
                and ally.health() >= health_share * ally.max_health()
            ):
                count += 1
        except cambc.Error:
            continue  # left vision mid-turn
    return count


def located(units: list[Champion]) -> list[tuple[Champion, Vec2]]:
    """(unit, tile) for each unit we can still read.

    A unit that died or left vision earlier this turn (often to our own attack) makes the engine raise
    "Unit is not in vision" from position() or health(), even when is_visible() said True, so read once here.
    """
    found: list[tuple[Champion, Vec2]] = []
    for unit in units:
        try:
            if unit.is_visible():
                found.append((unit, unit.position()))
        except cambc.Error:
            continue
    return found


def health_or(unit: Unit, default: float) -> float:
    """The unit's health, or ``default`` if the engine can no longer read it this turn."""
    try:
        return unit.health()
    except cambc.Error:
        return default


def camps_on(tiles: Bitboard) -> list[tuple[Camp, Vec2]]:
    """(camp, tile) for the visible camps on ``tiles``, one lookup per tile.

    Fuel: vision.camps() builds every visible camp and we then read each one's position, up to ~1M fuel on a
    camp-heavy map; the few tiles we care about (camps in reach) cost a lookup each.
    """
    found: list[tuple[Camp, Vec2]] = []
    for tile in (tiles & cambc.vision.camp_tiles()).positions():
        with contextlib.suppress(cambc.Error):  # died or left sight this turn
            found.append((cambc.vision.camp_at(tile), tile))
    return found


def get_visible_enemies() -> list[Champion]:
    """Enemy champions we can see. Teams are relative (we are always ALLY), so no lookup of our own team."""
    return cambc.vision.champions(Team.ENEMY)


def focus_target() -> Optional[int]:
    """Id of the enemy champion our team is hitting (marked this round or the last), or None."""
    value: int = cambc.shared_memory[FOCUS_BYTE]
    if value == 0 or (cambc.round_number() - (value >> 4)) & 0xF > FOCUS_FRESH:
        return None
    return (value & 0xF) - 1


def mark_focus(target: int) -> None:
    """Tell the team we hit enemy champion ``target`` this round (see FOCUS_BYTE)."""
    if not 0 <= target < 15:
        return
    value: int = ((cambc.round_number() & 0xF) << 4) | (target + 1)
    if cambc.shared_memory[FOCUS_BYTE] != value:
        cambc.shared_memory[FOCUS_BYTE] = value


def escorted_rank() -> Optional[int]:
    """Claim rank of the ally carrying a monolith's bag (marked this round or up to ESCORT_FRESH ago), or None."""
    value: int = cambc.shared_memory[ESCORT_BYTE] >> 1
    rank: int = value & 0x7
    if rank == 0 or (cambc.round_number() - (value >> 3)) & 0xF > ESCORT_FRESH:
        return None
    return rank - 1


def mark_escort(rank: int) -> None:
    """Tell the team we (claim rank ``rank``) carry a monolith's bag this round (see ESCORT_BYTE)."""
    if not 0 <= rank < 7:
        return
    old: int = cambc.shared_memory[ESCORT_BYTE]
    value: int = (old & 1) | (rank + 1) << 1 | (cambc.round_number() & 0xF) << 4
    if old != value:
        cambc.shared_memory[ESCORT_BYTE] = value


def clear_escort(rank: int) -> None:
    """Drop our escort mark (bag banked or lost), leaving another carrier's mark and the hop bit alone."""
    old: int = cambc.shared_memory[ESCORT_BYTE]
    if (old >> 1) & 0x7 == rank + 1:
        cambc.shared_memory[ESCORT_BYTE] = old & 1


def focus_order(targets: list[Champion], strength: float = 0.0) -> None:
    """Sort enemy champions best target first, in place: one our hit kills (``strength``), then the team's focus
    target, then the weakest."""
    focus: Optional[int] = focus_target()

    def key(enemy: Champion) -> tuple[bool, bool, float]:
        health: float = health_or(enemy, 1 << 30)
        return (health > strength, int(enemy) != focus, health)

    targets.sort(key=key)


def attack_first_in_range(targets: list[Camp] | list[Champion], ordered: bool = False) -> bool:
    """Basic-attack the weakest visible target in range. Returns True if we attacked.

    ``targets`` is sorted in place, unless it comes ``ordered`` (best target first). Enemy champions come in
    focus order (see focus_order), and the one we hit becomes the team's focus target.
    """
    # Compute the attack mask once, rather than once per visible target.
    me: Champion = cambc.me()
    if not targets or not me.can_attack():
        return False
    attack_tiles: Bitboard = me.attack_tiles()

    # Target weakest opponent first, make actual priority later
    # health() raises for units that died or left vision mid-turn, so those sort last (and are skipped below).
    champions: bool = isinstance(targets[0], cambc.Champion)
    if not ordered:
        if champions:
            focus_order(targets, me.strength())  # type: ignore[arg-type]
        else:
            targets.sort(key=lambda x: health_or(x, 1 << 30))

    target: Unit
    for target in targets:
        # The engine can still refuse (a unit left vision, or we can't act after a step): no attack, not a crash.
        try:
            if target.is_visible() and attack_tiles.is_set(target.position()) and target.health() > 0:
                me.attack(target)
                if champions:
                    mark_focus(int(target))
                return True
        except cambc.Error:
            return False

    return False


_damage_cut_emblems: list[tuple[list[int], float]] = []
_home_emblems: list[int] = []


def home_emblems() -> list[int]:
    """Item indices of the three Home emblems (recall in 3 turn ends instead of 5)."""
    if not _home_emblems:
        _home_emblems.extend(int(getattr(Item, f"HOME_EMBLEM_OF_{stat}")) for stat in ("STRENGTH", "FOCUS", "HEALTH"))
    return _home_emblems


def damage_cut_emblems() -> list[tuple[list[int], float]]:
    """(item indices of a family's three emblems, share of camp damage left): Jungle 0.7, Durability 0.9."""
    if not _damage_cut_emblems:
        for family, cut in (("JUNGLE", 0.7), ("DURABILITY", 0.9)):
            stats = ("STRENGTH", "FOCUS", "HEALTH")
            _damage_cut_emblems.append(([int(getattr(Item, f"{family}_EMBLEM_OF_{stat}")) for stat in stats], cut))
    return _damage_cut_emblems


def plan_kinds(plan: Optional[map_plan.MapPlan], count: int) -> Optional[list[tuple[int, ...]]]:
    """Camp types per group from the draft's plan (sorted ints, map_plan.NONE = unreadable), or None unless it has
    them for exactly ``count`` groups (a plan for another map, or one cut short, is not trusted)."""
    if plan is None or plan.group_kinds is None or plan.group_count != count or len(plan.group_kinds) != count:
        return None
    return plan.group_kinds


def plan_walks(plan: Optional[map_plan.MapPlan], count: int) -> Optional[list[int]]:
    """Walking distance from our spawn to each group, from the draft's plan; None unless it covers ``count``."""
    if plan is None or plan.spawn_walks is None or plan.group_count != count or len(plan.spawn_walks) != count:
        return None
    return plan.spawn_walks


def camp_kinds(group: CampGroup) -> list:
    """Camp types in a group; a camp whose type can't be read counts as unknown (None)."""
    kinds: list = []
    for camp in group.camps():
        try:
            kinds.append(camp.kind())
        except Exception:  # noqa: BLE001 - unreadable camp type: score it as an unknown camp
            kinds.append(None)
    return kinds


class Bot:
    # Per-champion state survives between turns.
    shop_order: Optional[list[tuple[int, str]]]  # emblems to complete, in order (see shopping.py)
    shop_stack: int  # family stacked once shop_order is done (Bruiser or Power)
    shop_items: list[tuple[int, str]]  # every (family, stat) we may buy: shop_order plus the stack cycle
    spawn_fields: Optional[tuple[cambc.DistanceField, cambc.DistanceField]]  # walk from our / their spawn
    going_home: bool  # too hurt to fight near enemies: head home to heal (see retreat)
    ward_ready_since: Optional[int]  # round our ward charge came back (we wait a little for a bush)
    camp_layout: Optional[CampLayout]  # filled once by farm_camps, see CampLayout above
    respawn_at: dict[int, int]  # camp group index -> round number it respawns
    focused_altar: Optional[Vec2]  # altar we are heading to / tributing at. None when not depositing
    retreating: bool  # this turn we were going home (recall / walk / heal on spawn)
    respawn_blockers: Bitboard  # last farm scan: spawn tiles of visible respawning groups (keep off)
    target: Optional[int]  # camp group index we are farming (claimed in shared memory)
    target_round: int  # round we last chose or re-checked the target
    opened: bool  # the draft's opening target has been tried
    stuck_turns: int  # turns in a row we neither moved nor attacked while farming
    avoid_until: dict[int, int]  # group index -> round until which we leave it alone
    group_rewards: Optional[list[tuple[int, float]]]  # per group: (health, value), read once
    group_kinds: list  # per group: camp types, read once (from the draft plan or the engine)
    group_mix: list[tuple]  # per group: its camp types as sorted ints (groups alike share dangers)
    walks: list[int]  # walking distance to each group at the last scoring
    walks_round: int  # round ``walks`` was measured (-1: never)
    walks_from: Optional[Vec2]  # tile ``walks`` was measured from (still exact while we stand on it)
    no_target_turns: int  # turns in a row farm_camps had no target (see take_turn's last step)
    crystal: bool  # we carry a teleport crystal (bought on spawn, used by hop)
    hops_pay: bool  # crystals pay off on this map (consumables.hops_pay, read until set)
    scoring_next: bool  # no target: the walks are measured, the scoring waits for next turn's fuel
    walk_cost: int  # fuel our last measure_walks took (0: not measured yet)
    spawn_health: Optional[float]  # our health last turn if we were on our spawn then (see retreat)
    pre_recall: bool  # the recall we are channelling was started at the end of last turn
    end_health: Optional[float]  # our health at the end of our last turn (None: dead or unknown)
    unseen_until: int  # until this round a hit we could not explain marks hidden camps as a threat (see note_hit)
    score_cost: int  # fuel our last score_groups took (0: not measured yet)
    # Fuel: a list lookup costs ~1k fuel here and an engine call several k, so what never changes is kept.
    allies: Optional[list[Champion]]  # allied champions sorted by id (the roster never changes)
    rank: Optional[int]  # our claim byte (see farming.ally_rank); valid once allies is set
    capture_keys: list[tuple[int, int]]  # per claim byte: that champion's farming.capture_key
    group_tiles: list[list[Vec2]]  # per group: its spawn tiles, read with camp_layout
    group_cells: list[list[int]]  # per group: row-major indices of those tiles (for distance buffers)
    group_reads: list[Callable]  # per group: reads its tiles' values from a buffer in one call
    cell_group: dict[int, int]  # row-major index of a camp spawn tile -> its group
    map_width: int
    zones: list[int]  # per group: map-plan zone, read with group_rewards
    late: list[bool]  # per group: only farm late (monoliths), read with group_rewards
    prizes: set[int]  # groups the draft marked as prizes (draft.prize_groups)
    last_damage: float  # our damage per turn to camps, from the last scoring
    lone_risk: list[bool]  # per group: no party of ours can clear it (party_size is None)
    rally_turns: int  # turns we have waited for squad mates at our target
    dangers_for: Optional[tuple[float, float, float]]  # (damage, damage-taken factor, max health) of the caches below
    dangers: list[float]  # per group: damage it deals us while we clear it
    parties: list[Optional[int]]  # per group: champions needed to clear it (farming.party_size)
    home_altar_board: Optional[Bitboard]  # home_altars(), made once (never mutate it)
    caster: Optional[casting.Caster]  # our ability slots, read once (see casting.py)
    melee_reach: int  # our basic attack range, read once
    bank_stuck: int  # turns in a row deposit() could not step towards focused_altar
    bank_trail: list[tuple[int, int]]  # our last BANK_TRAIL tiles while walking to an altar
    blocked_altars: dict[tuple[int, int], int]  # altar (x, y) -> round until which we don't try to bank there
    capture_turns: int  # turns in a row standing on a capturable group's tiles
    altar_gates: Optional[set[int]]  # groups whose camps stand on every free tile next to a home altar
    tile_fights: dict[int, bool]  # row-major index of a camp tile -> its camp hits back (see fighters)
    herd_groups: Optional[set[int]]  # groups that may be herds (farming.jackpots, by share and strength), read once
    monolith_herds: Optional[set[int]]  # monoliths holding every gem in reach (farming.monolith_jackpots), read once
    escort_wait: int  # turns in a row we, carrying a monolith's bag, waited for our escort (see await_escort)

    def __init__(self) -> None:
        self.shop_order = None
        self.shop_stack = 0
        self.shop_items = []
        self.spawn_fields = None
        self.going_home = False
        self.ward_ready_since = None
        self.camp_layout = None
        self.respawn_at = {}
        self.focused_altar = None
        self.retreating = False
        self.respawn_blockers = cambc.Bitboard()
        self.target = None
        self.target_round = 0
        self.opened = False
        self.stuck_turns = 0
        self.avoid_until = {}
        self.group_rewards = None
        self.group_kinds = []
        self.walks = []
        self.walks_round = -1
        self.walks_from = None
        self.no_target_turns = 0
        self.crystal = False
        self.hops_pay = False
        self.scoring_next = False
        self.walk_cost = 0
        self.spawn_health = None
        self.pre_recall = False
        self.end_health = None
        self.unseen_until = -1
        self.score_cost = 0
        self.allies = None
        self.rank = None
        self.capture_keys = []
        self.group_tiles = []
        self.group_cells = []
        self.group_reads = []
        self.cell_group = {}
        self.map_width = 0
        self.zones = []
        self.late = []
        self.prizes = set()
        self.last_damage = 1.0
        self.lone_risk = []
        self.rally_turns = 0
        self.dangers_for = None
        self.dangers = []
        self.parties = []
        self.home_altar_board = None
        self.group_mix = []
        self.caster = None
        self.melee_reach = 1
        self.bank_stuck = 0
        self.bank_trail = []
        self.blocked_altars = {}
        self.capture_turns = 0
        self.altar_gates = None
        self.tile_fights = {}
        self.herd_groups = None
        self.monolith_herds = None
        self.escort_wait = 0

    def roster(self) -> list[Champion]:
        """Allied champions sorted by id, read once; also sets ``self.rank``."""
        if self.allies is None:
            self.allies = sorted(cambc.champions(Team.ALLY), key=int)
            self.rank = farming.ally_rank(cambc.me(), self.allies)
            self.capture_keys = [farming.capture_key(ally.champion_name(), int(ally)) for ally in self.allies]
        return self.allies

    def kit(self) -> casting.Caster:
        """Our ability slots and attack range, read once."""
        if self.caster is None:
            me: Champion = cambc.me()
            self.caster = casting.Caster(me)
            self.melee_reach = me.attack_range()
        return self.caster

    def hit(self, targets: list[Camp] | list[Champion], ordered: bool = False) -> bool:
        """Basic attack; with an attack reset ready, reset and attack again (Mite: on cooldown).
        ``ordered``: ``targets`` come best first (see attack_first_in_range)."""
        if not attack_first_in_range(targets, ordered):
            return False
        if self.kit().reset():
            attack_first_in_range(targets, ordered)
        return True

    def play_turn(self) -> None:
        me: Champion = cambc.me()
        if not me.is_alive():
            self.end_health = None
            self.drop_target()  # dead: free our camp for the others
            self.buy_items()  # the dead can still shop
            return
        self.note_hit(me)
        if game_map.spawn_region(Team.ALLY).is_set(me.position()):
            self.buy_items()  # every spawn visit: spend everything (section 5)
        if self.monolith_herds:
            self.mark_carrier(me)
        self.take_turn()
        self.place_ward()
        self.start_pre_recall(me)
        self.end_health = None
        with contextlib.suppress(cambc.Error):
            if me.position().x >= 0:
                self.end_health = me.health()

    def note_hit(self, me: Champion) -> None:
        """We lost health since our last turn and nothing in sight explains it (no enemy champion within
        REACH_RADIUS, no awake camp we see reaching us): something we can't see hits us (see UNSEEN_HIT_ROUNDS)."""
        last: Optional[float] = self.end_health
        if last is None or me.health() >= last:
            return
        position: Vec2 = me.position()
        if self.enemy_near(me):
            return
        awake: Bitboard = cambc.vision.awake_camp_tiles() & tiles_around(position, THREAT_RADIUS)
        if not awake.is_empty() and any(reach.is_set(position) for reach, _ in Bot.camp_threats(awake)):
            return
        self.unseen_until = cambc.round_number() + UNSEEN_HIT_ROUNDS

    def hidden_reach(self, position: Vec2) -> Bitboard:
        """While a hit we couldn't explain is fresh (note_hit): every tile the live camps on tiles we can't see
        around us could reach, by each group's longest range. Empty otherwise."""
        reach: Bitboard = cambc.Bitboard()
        if cambc.round_number() > self.unseen_until or self.camp_layout is None or position.x < 0:
            return reach  # position (-1, -1): killed earlier this turn
        hidden: Bitboard = self.camp_layout[0] & tiles_around(position, UNKNOWN_CAMP_RANGE)
        hidden &= ~cambc.vision.visible_tiles()
        if hidden.is_empty():
            return reach
        now: int = cambc.round_number()
        width: int = self.map_width
        for tile in hidden.positions():
            group: Optional[int] = self.cell_group.get(tile.y * width + tile.x)
            if group is None:
                radius: int = UNKNOWN_CAMP_RANGE
            else:
                if self.respawn_at.get(group, 0) > now:
                    continue  # dead and not back yet
                kinds = self.group_mix[group] if group < len(self.group_mix) else ()
                radius = max(
                    (CAMP_REACH.get(kind, UNKNOWN_CAMP_RANGE if kind < 0 else 0) for kind in kinds),
                    default=UNKNOWN_CAMP_RANGE,
                )
            if radius > 0:
                reach |= tiles_around(tile, radius)
        return reach

    def camp_reach(self, position: Vec2) -> Bitboard:
        """Tiles the awake camps we see near ``position`` reach, plus the hidden ones' (hidden_reach)."""
        reach: Bitboard = self.hidden_reach(position)
        if position.x < 0:
            return reach  # killed earlier this turn: a dead champion is at (-1, -1)
        awake: Bitboard = cambc.vision.awake_camp_tiles() & tiles_around(position, THREAT_RADIUS + 2)
        if not awake.is_empty():
            for tiles, _ in Bot.camp_threats(awake):
                reach |= tiles
        return reach

    def recall_safe(self) -> bool:
        """is_safe_to_recall(), and no hit we couldn't explain lately (a hidden camp would cancel it)."""
        return cambc.round_number() > self.unseen_until and is_safe_to_recall()

    def step_out_of_hidden_reach(self, me: Champion) -> bool:
        """Step (or dash) towards the nearest tile out of the hidden camps' reach (hidden_reach), if we are in it.
        Returns True if we moved."""
        position: Vec2 = me.position()
        if position.x < 0:
            return False  # killed earlier this turn
        reach: Bitboard = self.hidden_reach(position)
        if not reach.is_set(position):
            return False
        goals: Bitboard = tiles_around(position, UNKNOWN_CAMP_RANGE + 1) & ~reach & ~static_blocked_tiles()
        return not goals.is_empty() and move_towards_closest(goals, caster=self.kit())

    def mark_carrier(self, me: Champion) -> None:
        """On a monolith-only map: mark ourselves for the escort while we carry a monolith's bag (every turn, before
        a channel can end the turn early), clear the mark once it is banked."""
        self.roster()
        if self.rank is None:
            return
        if me.gem_count() >= ESCORT_MIN_GEMS:
            mark_escort(self.rank)
        else:
            self.escort_wait = 0
            clear_escort(self.rank)

    def escort(self, me: Champion, enemies: list[Champion]) -> bool:
        """Guard the ally carrying a monolith's bag (see ESCORT_BYTE). Returns True if that used our turn.

        Hit the enemies nearest to it first, closing in on those within ESCORT_GUARD of it; otherwise keep within
        ESCORT_RANGE of it, or head for our altar when it is out of our sight (that is where it goes). Not while
        we are hurt (retreat and fight decide then) or carry a big bag ourselves."""
        rank: Optional[int] = escorted_rank()
        allies: list[Champion] = self.roster()
        if rank is None or rank == self.rank or rank >= len(allies):
            return False
        if me.gem_count() >= ESCORT_MIN_GEMS or me.health() < FIGHT_HEALTH * me.max_health():
            return False
        spot: Optional[Vec2] = None
        with contextlib.suppress(cambc.Error):
            spot = allies[rank].position()  # out of our sight: raises
        if spot is not None and spot.x < 0:
            return False  # killed this round
        if self.target is not None:
            self.drop_target()
        caster: casting.Caster = self.kit()
        if spot is None:
            altar: Optional[Vec2] = nearest_altar(self.bank_altars())
            if altar is None:
                return False
            self.hit(enemies)
            move_towards_closest(tiles_around(altar, ESCORT_RANGE) & ~static_blocked_tiles(), caster=caster)
            return True
        theirs: Bitboard = game_map.spawn_region(Team.ENEMY)
        guard: Vec2 = spot
        threats: list[tuple[Champion, Vec2]] = sorted(
            (
                (enemy, tile)
                for enemy, tile in located(enemies)
                if distance(tile, guard) <= ESCORT_GUARD and not theirs.is_set(tile)
            ),
            key=lambda pair: distance(pair[1], guard),
        )
        if threats:
            targets: list[Champion] = [enemy for enemy, _ in threats]
            self.fight_casts(me, targets, threats)
            if self.hit(targets, ordered=True):
                return True
            tiles: list[Vec2] = [tile for _, tile in threats]
            if self.close_in(me, tiles):
                attack_first_in_range(targets, ordered=True)
                return True
            if me.can_move() and move_towards_closest(tiles_around(tiles[0], 1), caster=caster):
                self.hit(targets, ordered=True)
            return True
        if distance(me.position(), spot) > ESCORT_RANGE:
            move_towards_closest(tiles_around(spot, ESCORT_RANGE) & ~static_blocked_tiles(), caster=caster)
        self.hit(enemies)
        return True

    def await_escort(self, me: Champion, altar: Vec2) -> bool:
        """We carry a monolith's bag (see ESCORT_BYTE): with enemies near us or the altar and fewer than ESCORT_WANT
        allies by us, hold back (stepping away from enemies within DANGER_RADIUS) until they come, for at most
        ESCORT_WAIT turns in a row. Returns True if we waited this turn."""
        if self.escort_wait >= ESCORT_WAIT:
            return False
        position: Vec2 = me.position()
        theirs: Bitboard = game_map.spawn_region(Team.ENEMY)
        seen: list[tuple[Champion, Vec2]] = [
            (enemy, tile)
            for enemy, tile in located(get_visible_enemies())
            if (distance(tile, position) <= ESCORT_THREAT or distance(tile, altar) <= ESCORT_THREAT)
            and not theirs.is_set(tile)
        ]
        if not seen:
            return False
        alive: int = 0
        for ally in self.roster():
            with contextlib.suppress(cambc.Error):
                alive += int(ally) != int(me) and ally.is_alive()
        if ready_allies(me, ESCORT_NEAR, FIGHT_HEALTH) >= min(ESCORT_WANT, alive):
            return False
        self.escort_wait += 1
        close: list[tuple[Champion, Vec2]] = [pair for pair in seen if distance(pair[1], position) <= DANGER_RADIUS]
        if close:
            self.back_off(me, close)
        else:
            attack_first_in_range([enemy for enemy, _ in seen])
        return True

    def start_pre_recall(self, me: Champion) -> None:
        """End the turn with a recall when nothing can cancel it (see PRE_RECALL_FUEL): next turn we either keep it
        and land a turn sooner, or cancel it first thing (keep_recall)."""
        self.pre_recall = False
        if cambc.fuel_remaining() < PRE_RECALL_FUEL:
            return
        try:
            position: Vec2 = me.position()
            if (
                position.x < 0
                or game_map.spawn_region(Team.ALLY).is_set(position)
                or me.is_recalling()
                or me.is_submitting_gems()
                or me.is_teleporting()
                or me.buffs().has_stun()
            ):
                return
            if not self.recall_safe():
                return
            me.recall()
        except cambc.Error:
            return  # killed this turn, or the engine refuses the channel
        self.pre_recall = True

    def keep_recall(self, me: Champion) -> bool:
        """Our pre-started recall survived to this turn: keep it if this turn would go home anyway (too hurt, a
        shopping trip, or nothing to farm with gold to spend), as retreat(), shopping_trip() and take_turn's last
        step decide, and it is still safe and quicker than walking."""
        health: float = me.health()
        max_health: float = me.max_health()
        gold: int = me.gold_count()
        position: Vec2 = me.position()
        home: bool = health < RECALL_HEALTH_FRACTION * max_health or self.going_home
        if not home and gold >= GOLD_TRIP and health < GOLD_TRIP_HEALTH * max_health and self.focused_altar is None:
            home = (
                self.camp_layout is not None
                and not self.camp_layout[0].is_set(position)
                and (cambc.vision.awake_camp_tiles() & tiles_around(position, THREAT_RADIUS)).is_empty()
            )
        if not home and self.no_target_turns >= IDLE_TURNS and me.gem_count() == 0:
            home = gold >= SHOP_MIN_GOLD
        return home and not self.short_walk_home(me, sooner=1) and self.recall_safe()

    def take_turn(self) -> None:
        """One turn of decisions."""
        me: Champion = cambc.me()
        self.retreating = False

        # A tribute channel blocks actions so just let it finish (damage doesn't stop it), unless awake
        # camps would kill us first: then give it up and get away. focused_altar is cleared by deposit()
        # once the bag is empty.
        if me.is_submitting_gems() and not self.abandon_tribute():
            return

        # Recall channel: nothing else is allowed. Damage cancels it, and next turn we re-decide. One we started at
        # the end of last turn is kept only if we want to go home now; otherwise cancel it and play the turn.
        if me.is_recalling():
            pre: bool = self.pre_recall
            self.pre_recall = False
            if not pre or self.keep_recall(me):
                self.retreating = True
                return
            try:
                me.cancel_recall()
            except cambc.Error:
                self.retreating = True
                return

        # Teleport channel (three turns, can't be cancelled): every action would raise "Champion is teleporting".
        if me.is_teleporting():
            return

        # Stunned: every action would raise "Champion cannot act".
        if me.buffs().has_stun():
            return

        # Which abilities are ready this turn (one cast per turn), then the most urgent cast: stun an enemy
        # recalling or tributing in reach (the stun cancels it).
        caster: casting.Caster = self.kit()
        caster.begin_turn(me)
        enemies: list[Champion] = get_visible_enemies()
        if enemies and caster.has(casting.CC) is not None:
            caster.interrupt(me, located(enemies))
            if me.position().x < 0:
                return  # our stun hurt a Ren and its retaliation killed us: a dead champion is at (-1, -1)
        if enemies:
            self.lock_altar(me, enemies)

        # On our spawn with enemies camping it: hit back, and only go out together.
        if game_map.spawn_region(Team.ALLY).is_set(me.position()) and self.defend_spawn():
            self.drop_target()
            return

        # Priority 0: low health -> recall (or walk home if recalling would be interrupted)
        if self.retreat():
            self.retreating = True
            self.drop_target()
            return

        # Decide on banking first: a healthy champion carrying gems to the altar doesn't back off
        # (damage doesn't stop a tribute), otherwise an enemy camping the altar keeps us from banking.
        self.choose_altar()
        banking: bool = self.focused_altar is not None and me.health() >= BANK_UNDER_FIRE_HEALTH * me.max_health()

        # A teammate carries a monolith's bag: guard it (see ESCORT_BYTE). Only on monolith-only maps.
        if self.monolith_herds and self.escort(me, enemies):
            return

        # Priority 1: fight with numbers, or back off when outnumbered
        if enemies and not banking and self.fight(enemies):
            return
        # Not fighting: still hit an enemy already in range, then carry on. Cast at it too (Mite casts on 19-23%
        # of its turns in contact with enemy champions, us 6-12%: mite-attack-farming-analysis.md section 8).
        if enemies and caster.ready:
            self.passing_casts(me, enemies)
        self.hit(enemies)
        if me.position().x < 0:
            return  # killed during our own turn (Ren's retaliation): a dead champion is at (-1, -1)

        # Priority 2: deposit gems
        if self.deposit():
            return

        # Gold becomes items early (mite-attack-farming-analysis.md section 6): go home to shop between camps.
        if self.shopping_trip(me):
            self.retreating = True
            self.drop_target()
            return

        # Priority 3: farm our own camp
        if self.farm_camps():
            return

        # Nothing to farm. For a few turns in a row (one turn can be a rescore waiting for fuel): bank what we
        # carry rather than stand around with it.
        idle: bool = self.no_target_turns >= IDLE_TURNS
        if idle and self.focused_altar is None and me.gem_count() > 0:
            self.focused_altar = nearest_altar(self.bank_altars())
            if self.deposit():
                return
        # Go home and turn our gold into items (when idle, one shard is reason enough).
        if me.gold_count() >= (SHOP_MIN_GOLD if idle else RECALL_GOLD) and not game_map.spawn_region(Team.ALLY).is_set(
            me.position()
        ):
            if self.short_walk_home(me):
                self.retreating = move_towards_closest(game_map.spawn_region(Team.ALLY).copy(), caster=self.kit())
            elif self.recall_safe():
                me.recall()
                self.retreating = True

    def shopping_trip(self, me: Champion) -> bool:
        """Recall to heal and shop when we are somewhat hurt and our gold buys several shards, unless we are
        capturing, in a camp fight or something could cancel the recall. Returns True if we started a recall."""
        if me.gold_count() < GOLD_TRIP or me.health() >= GOLD_TRIP_HEALTH * me.max_health():
            return False
        position: Vec2 = me.position()
        if game_map.spawn_region(Team.ALLY).is_set(position):
            return False
        if self.camp_layout is None or self.camp_layout[0].is_set(position):
            return False  # on a camp's tile: capturing, or about to (no layout yet: our first turn, farm first)
        if not (cambc.vision.awake_camp_tiles() & tiles_around(position, THREAT_RADIUS)).is_empty():
            return False  # a camp fight: finish it
        if self.short_walk_home(me):
            return move_towards_closest(game_map.spawn_region(Team.ALLY).copy(), caster=self.kit())
        if not is_safe_to_recall():
            return False
        try:
            me.recall()
        except cambc.Error:
            return False
        return True

    def hopper(self) -> Optional[Callable[[Vec2], bool]]:
        """What a walk does with a teleport hop it finds (see move_towards_closest), or None not to look for one.

        With a crystal: use it. Without one, until the map is known to have hops: tell the team, so everyone buys
        a crystal on the next spawn visit. On most maps no hop is ever found and nobody spends gold on one.
        """
        if not consumables.HOPS_ENABLED:
            return None
        if self.crystal:
            return self.hop
        if not self.hops_pay:
            self.hops_pay = consumables.hops_pay()
            if not self.hops_pay:
                return self.note_hop
        return None

    def hop(self, tile: Vec2) -> bool:
        """Teleport to ``tile`` with our crystal. Returns True if the channel started.

        The channel is three turns standing still and can't be cancelled; a stun ends it. So not with an enemy
        in sight or an awake camp in reach.
        """
        me: Champion = cambc.me()
        if get_visible_enemies():
            return False
        if not (cambc.vision.awake_camp_tiles() & tiles_around(me.position(), THREAT_RADIUS)).is_empty():
            return False
        started: bool = False
        with contextlib.suppress(cambc.Error):  # e.g. a landing tile the engine knows is taken
            started = me.consumables()[int(consumables.CRYSTAL)].use(tile)
        if started:
            self.crystal = False
        return started

    def note_hop(self, tile: Vec2) -> bool:  # noqa: ARG002 - same call shape as hop
        """No crystal: remember, for the whole team, that one would have paid here."""
        consumables.note_hop()
        self.hops_pay = True
        return False

    def lock_altar(self, me: Champion, enemies: list[Champion]) -> bool:
        """Place our altar lock when an enemy at an altar in reach is about to win the game (see consumables.py:
        Mite carries a lock from mid-game and places it only then). A new lock also cancels tributes under way.
        Returns True if we placed it."""
        score: int = cambc.global_submitted_gems(Team.ENEMY)
        if score < consumables.LOCK_WATCH_SCORE:
            return False
        altars: Bitboard = game_map.altars() & tiles_around(me.position(), consumables.LOCK_RANGE)
        if altars.is_empty() or consumables.carried(me, consumables.LOCK) < 1:
            return False
        altars &= ~cambc.vision.altar_lock_tiles()  # one lock per altar, whoever placed it
        seen: list[tuple[Champion, Vec2]] = located(enemies)
        for altar in altars.positions():
            for enemy, tile in seen:
                if distance(tile, altar) > consumables.LOCK_ENEMY_RANGE:
                    continue
                with contextlib.suppress(cambc.Error):  # enemy out of sight by now, or the engine refuses the lock
                    if consumables.must_lock(score, enemy.gem_count()) and me.consumables()[int(consumables.LOCK)].use(
                        altar
                    ):
                        return True
        return False

    def abandon_tribute(self) -> bool:
        """Cancel our tribute when we are low and awake camps are hitting us (02guardians: the altar sits among
        monoliths; dying there loses the whole bag). Returns True if we cancelled it."""
        me: Champion = cambc.me()
        if me.health() >= RECALL_HEALTH_FRACTION * me.max_health():
            return False
        if (cambc.vision.awake_camp_tiles() & tiles_around(me.position(), THREAT_RADIUS)).is_empty():
            return False
        try:
            me.cancel_submit_gems()
        except cambc.Error:
            return False
        return True

    def break_through(self, goals: Bitboard, avoid: Optional[Bitboard] = None) -> bool:
        """Live camps wall ``goals`` off: walk to the camp in the way and clear it. [02the-pack: 48 wolves ring the
        only altar; 03fan: holes cut the map in four and the camps by the altar are the only way across, so the
        champions stood still for 1,900 rounds.] A dead camp leaves its tile free until its whole group is captured.
        Monoliths are too strong to take on alone: the squads clear them (altar_gates). Returns True if we moved or
        attacked."""
        tile: Optional[Vec2] = gate_step(goals, avoid)
        if tile is None:
            return False
        me: Champion = cambc.me()
        if not cambc.vision.camp_tiles().is_set(tile):
            return try_move(lambda: me.move_absolute(tile))
        try:
            camp: Camp = cambc.vision.camp_at(tile)
            if camp.strength() >= farming.CAMP_STRENGTH[farming.C.MONOLITH]:
                return False
        except cambc.Error:
            return False
        return self.hit([camp])

    def drop_target(self) -> None:
        """Forget our farming target and release its claim."""
        self.target = None
        self.stuck_turns = 0
        self.roster()
        farming.write_claim(self.rank, None)

    def retreat(self) -> bool:
        """Go home to heal when badly hurt. Returns True if that used our turn.

        - On our spawn and not at full health: stay (spawn heals us at turn end). If a turn here didn't heal us and
          an awake camp can reach our tile, move to a spawn tile out of its reach: on 04plaza a champion on a spawn
          tile in a golem's range got no healing for 60+ rounds and kept the golem by our altar awake, so nobody
          could bank.
        - Below RECALL_HEALTH_FRACTION (or told to go home by fight()) and nothing threatening nearby:
          start a recall.
        - Same but threatened (recall would be cancelled by damage): walk towards spawn.
        """
        me: Champion = cambc.me()
        health: float = me.health()
        max_health: float = me.max_health()
        spawn: Bitboard = game_map.spawn_region(Team.ALLY)  # cached board: copy before mutating

        if spawn.is_set(me.position()):
            self.going_home = False
            stalled: bool = health == self.spawn_health
            was_here: bool = self.spawn_health is not None
            self.spawn_health = health
            if health >= max_health:
                return False
            # The spawn heals us to full at every turn end: still hurt a turn later means enemies on their spawn next
            # door hit us between our turns, and we'd wait here all game [00reverse-spiral]. Step out of their reach
            # on our spawn; with none, go about our business if we can take a turn of their hits.
            if was_here and self.hit_from_their_spawn(me):
                return health < RECALL_HEALTH_FRACTION * max_health
            if stalled:
                step_out_of_reach(cambc.vision.awake_camp_tiles(), only=spawn)
            return True
        self.spawn_health = None

        if health >= max_health * RECALL_HEALTH_FRACTION and not self.going_home:
            return False

        walk_home: bool = self.short_walk_home(me)
        if not walk_home and self.recall_safe():
            me.recall()
            return True

        # Only an awake camp stops the recall: get out of its reach first (camps don't chase) and recall next turn.
        # Walking straight home led through camp reach: Cassi (600 health) was 79% of our Cassi & Issac deaths to
        # camps, mostly hit every turn on her way out; Mite's pair dies to camps 0.15 times a game, ours 0.7.
        # With an enemy near we walk home instead: the nearest tile out of reach may be towards it, and it would
        # cancel the recall anyway.
        if (
            not walk_home
            and not self.enemy_near(me)
            and (self.step_out_of_camp_reach(me) or self.step_out_of_hidden_reach(me))
        ):
            attack_first_in_range(get_visible_enemies())
            return True

        # Enemies in reach: back off with a swing first, and around them, not through them (see back_off).
        seen: list[tuple[Champion, Vec2]] = self.reach_enemies(me)
        if seen:
            self.back_off(me, seen)
            return True

        # Home is as close on foot, or a camp's reach we couldn't step out of: walk (dash first if we can), around
        # the awake camps' reach when a way exists [02fields: Vendetta walked home along a golem's reach and died].
        reach: Bitboard = self.camp_reach(me.position())
        if reach.is_empty() or not move_towards_closest(spawn.copy(), avoid=reach, caster=self.kit()):
            move_towards_closest(spawn.copy(), caster=self.kit())
        attack_first_in_range(get_visible_enemies())
        return True

    @staticmethod
    def reach_enemies(me: Champion) -> list[tuple[Champion, Vec2]]:
        """(enemy, tile) for the visible enemy champions within REACH_RADIUS that are not on their own spawn (those
        heal every turn and we can't step there: no fight to take or run from)."""
        position: Vec2 = me.position()
        theirs: Bitboard = game_map.spawn_region(Team.ENEMY)
        return [
            (enemy, tile)
            for enemy, tile in located(get_visible_enemies())
            if distance(position, tile) <= REACH_RADIUS and not theirs.is_set(tile)
        ]

    def back_off(self, me: Champion, seen: list[tuple[Champion, Vec2]]) -> None:
        """Step away from the enemies in ``seen`` towards our spawn. A melee champion swings first: after its step
        the enemy next to it is out of reach, and a swing costs it nothing (v6 stepped first, so our melee hit on
        62% of their turns next to an enemy, the opponents' on 72%). The walk never steps next to an enemy: v6
        walked the shortest way home, through the enemy team when it stood in between. [152/256 against v6.
        Tried and dropped on top of it: fighting on below the recall line when the fight looked ours (125/256,
        deaths to champions 1,723 -> 2,481) or when the walk home looked hopeless (85% of retreats on the platform
        survive), and weighing fights by health times damage instead of heads and health (139/256).]"""
        enemies: list[Champion] = [enemy for enemy, _ in seen]
        # Cover the retreat: a stun that doesn't stop our walk on the nearest enemy, else a shield.
        self.retreat_casts(me, seen)
        if self.melee_reach <= 1:
            self.hit(enemies)
            if me.position().x < 0:
                return  # killed during our own turn (Ren's retaliation)
        danger: Bitboard = cambc.Bitboard()
        for _, tile in seen:
            danger |= tiles_around(tile, 1)
        spawn: Bitboard = game_map.spawn_region(Team.ALLY)
        # Not through awake camps' reach either, when a way around exists [02fields: Cassi backed off from an enemy
        # through a golem's reach and died with Issac].
        reach: Bitboard = self.camp_reach(me.position())
        # Kite: a dash puts two free tiles between us.
        if not (
            (not reach.is_empty() and move_towards_closest(spawn.copy(), avoid=danger | reach, caster=self.kit()))
            or move_towards_closest(spawn.copy(), avoid=danger, caster=self.kit())
            or self.step_away(me, seen)
        ):
            move_towards_closest(spawn.copy(), caster=self.kit())
        attack_first_in_range(enemies)  # a ranged champion that could not step; a melee one after a dash

    @staticmethod
    def step_away(me: Champion, seen: list[tuple[Champion, Vec2]]) -> bool:
        """Step to the free tile next to us that is furthest from the nearest enemy, if that is further than now."""
        if not me.can_move():
            return False
        position: Vec2 = me.position()
        spots: list[Vec2] = [tile for _, tile in seen]
        best: Optional[Vec2] = None
        most: int = min(distance(position, spot) for spot in spots)
        for tile in (tiles_around(position, 1) & ~blocked_tiles()).positions():
            gap: int = min(distance(tile, spot) for spot in spots)
            if gap > most:
                best, most = tile, gap
        if best is None:
            return False
        step: Vec2 = best
        return try_move(lambda: me.move_absolute(step))

    @staticmethod
    def enemy_near(me: Champion) -> bool:
        """A visible enemy champion within REACH_RADIUS (it can reach us this turn or next)."""
        position: Vec2 = me.position()
        return any(distance(position, tile) <= REACH_RADIUS for _, tile in located(get_visible_enemies()))

    def step_out_of_camp_reach(self, me: Champion) -> bool:
        """Step (or dash) towards the nearest tile no awake camp can reach, if one can reach us now. Returns True if
        we moved."""
        position: Vec2 = me.position()
        if position.x < 0:
            return False  # killed earlier this turn: a dead champion is at (-1, -1) [02the-pack]
        awake: Bitboard = cambc.vision.awake_camp_tiles() & tiles_around(position, THREAT_RADIUS)
        if awake.is_empty():
            return False
        reach: Bitboard = cambc.Bitboard()
        for tiles, _ in Bot.camp_threats(awake):
            reach |= tiles
        if not reach.is_set(position):
            return False
        return move_towards_closest(tiles_around(position, THREAT_RADIUS + 1) & ~reach, caster=self.kit())

    @staticmethod
    def short_walk_home(me: Champion, sooner: int = 0) -> bool:
        """Our spawn is no more steps away than a recall takes turns: then walk. A recall started this turn lands at
        the start of our fifth turn from now (third with a Home emblem); walking that far we are on the spawn a turn
        sooner, can still hit on the way, and no damage cancels it. [04horseshoes: champions recalled one to four
        tiles from the spawn and stood channelling.] ``sooner``: turns the recall has already ticked (a recall
        started at the end of last turn: one)."""
        position: Vec2 = me.position()
        turns: int = farming.RECALL_TURNS
        counts: list[int] = me.item_count()
        if any(counts[emblem] for emblem in home_emblems()):
            turns = HOME_RECALL_TURNS
        turns -= sooner
        spawn: Bitboard = game_map.spawn_region(Team.ALLY)
        if (spawn & tiles_around(position, turns)).is_empty():
            return False  # too far even as the crow flies: no walk to measure
        field: cambc.DistanceField = cambc.DistanceField()
        field.compute_to(static_blocked_tiles() & ~spawn, spawn, tiles_around(position, 0), cambc.Bitboard())
        return field.get(position) <= turns

    @staticmethod
    def hit_from_their_spawn(me: Champion) -> bool:
        """Enemies on their own spawn can reach us on ours (spawns next to each other). If a tile of our spawn is out of
        their reach, step towards it and return False (we heal there); else return True."""
        theirs: Bitboard = game_map.spawn_region(Team.ENEMY)
        position: Vec2 = me.position()
        reach: Bitboard = cambc.Bitboard()
        for enemy, tile in located(get_visible_enemies()):
            if theirs.is_set(tile) and distance(position, tile) <= SPAWN_GUARD_RADIUS:
                with contextlib.suppress(cambc.Error):
                    reach |= tiles_around(tile, enemy.attack_range())
        if not reach.is_set(position):
            return False
        safe: Bitboard = game_map.spawn_region(Team.ALLY) & ~reach
        return safe.is_empty() or not move_towards_closest(safe)

    def buy_items(self) -> None:
        """Spend our gold on the next shards in our build (on spawn or while dead); the change buys an altar lock
        once the opponent is far enough along (see consumables.py)."""
        me: Champion = cambc.me()
        gold: int = me.gold_count()
        # A teleport crystal first (like Mite), on maps where a champion has found a hop worth one.
        crystal = consumables.CRYSTAL
        if consumables.HOPS_ENABLED and gold >= crystal.cost() and (self.hops_pay or consumables.hops_pay()):
            self.hops_pay = True
            self.crystal = consumables.carried(me, crystal) > 0
            if not self.crystal and me.can_buy(crystal):
                me.buy(crystal)
                self.crystal = True
                gold = me.gold_count()
        if gold >= SHOP_MIN_GOLD:
            self.buy_shards(me, gold)
            gold = me.gold_count()
        lock = consumables.LOCK
        if (
            consumables.wants_lock(gold, cambc.global_submitted_gems(Team.ENEMY), lock.cost())
            and consumables.carried(me, lock) < 1
            and me.can_buy(lock)
        ):
            me.buy(lock)

    def buy_shards(self, me: Champion, gold: int) -> None:
        """The shard purchases this visit (shopping.py)."""
        if self.shop_order is None:
            plan: Optional[map_plan.MapPlan] = map_plan.load()
            kind = me.champion_name()
            first: Optional[int] = plan.first_emblem(plan.slot_for(kind)) if plan is not None else None
            self.shop_order = shopping.build_order(first, shopping.main_stat_for(kind))
            self.shop_stack = shopping.stack_family(kind)
            self.shop_items = self.shop_order + shopping.stack_steps(self.shop_stack)

        counts: list[int] = me.item_count()
        owned: dict[str, int] = {}
        for family, stat in self.shop_items:
            for name in (shopping.shard_name(family, stat), shopping.emblem_name(family, stat)):
                owned[name] = counts[int(getattr(Item, name))]
        cost: int = getattr(Item, shopping.shard_name(*self.shop_order[0])).cost()
        for name, count in shopping.shopping_list(self.shop_order, owned, gold, cost, self.shop_stack):
            item = getattr(Item, name)
            if not me.can_buy(item, count):
                return
            me.buy(item, count)

    def fight(self, enemies: list[Champion]) -> bool:
        """Fight only with numbers (section 7). Returns True if that used our turn.

        - Engage when we are healthy and we and our healthy allies near us are at least as many as the enemies and
          have at least their health between us, or an enemy is low:
          hit it, or chase it if it is close (never far, never into the enemy third).
        - Outnumbered (or hurt) with an enemy close: back off towards our spawn.
        - Otherwise leave the turn to farming.
        """
        me: Champion = cambc.me()
        position: Vec2 = me.position()
        healthy: bool = me.health() >= FIGHT_HEALTH * me.max_health()
        allies: int = ready_allies(me, ENGAGE_RADIUS, FIGHT_HEALTH)
        # Walk straight (mite-attack-farming-analysis.md section 5): an enemy that can't reach us this turn or next
        # is no reason to stop, count heads or turn back.
        # An enemy on its own spawn heals every turn and we can't step there: no fight to take or run from.
        theirs: Bitboard = game_map.spawn_region(Team.ENEMY)
        seen: list[tuple[Champion, Vec2]] = [
            (enemy, tile)
            for enemy, tile in located(enemies)
            if distance(position, tile) <= REACH_RADIUS and not theirs.is_set(tile)
        ]
        if not seen:
            return False
        low: list[Champion] = [
            enemy for enemy, _ in seen if health_or(enemy, float("inf")) <= LOW_TARGET_HITS * me.strength()
        ]

        # We count too: an even fight is taken (Mite: 28% of its contact turns are even, and outnumbered it still
        # attacks 39% of the time). Turning our back on an even fight only gets us hit on the way home. Heads alone
        # don't make it even: a lone Issac (900 health) against a full-health Vendetta is not, so the health we
        # bring must match theirs too.
        ours: float = me.health() + allied_health(me, ENGAGE_RADIUS, FIGHT_HEALTH)
        theirs_health: float = sum(health_or(enemy, 0.0) for enemy, _ in seen)
        if healthy and ((allies + 1 >= len(seen) and ours >= theirs_health) or low):
            targets: list[Champion] = low or [enemy for enemy, _ in seen]
            self.fight_casts(me, targets, seen)
            if self.hit(targets):
                return True
            # hit() sorted ``targets`` weakest first: keep that order so ties go to the weakest.
            tiles: dict[int, Vec2] = {int(enemy): tile for enemy, tile in seen}
            spot: Vec2 = min(
                (tiles[int(enemy)] for enemy in targets if int(enemy) in tiles),
                key=lambda tile: distance(position, tile),
            )
            gap: int = distance(position, spot)
            if gap > max(CHASE_RANGE, self.melee_reach + 2) or self.on_enemy_side(spot):
                return False
            # Ranged, the target just out of range: step or dash in and still shoot this turn (see close_in).
            if self.close_in(me, [tiles[int(enemy)] for enemy in targets if int(enemy) in tiles]):
                attack_first_in_range(targets)
                return True
            if not me.can_move() or gap > CHASE_RANGE:
                return False
            # Chase: a dash closes two tiles without using the walk.
            if move_towards_closest(tiles_around(spot, 1), caster=self.kit()):
                self.hit(targets)
                return True
            return False

        close: list[Vec2] = [tile for _, tile in seen if distance(position, tile) <= DANGER_RADIUS]
        if close:
            # Enemies guard our camp: give it up for a while, or we walk back into them next turn.
            if self.target is not None and self.camp_layout is not None:
                camp_tiles: list[Vec2] = self.group_tiles[self.target]
                if any(distance(enemy, tile) <= DANGER_RADIUS for enemy in close for tile in camp_tiles):
                    self.avoid_until[self.target] = cambc.round_number() + GIVE_UP_ROUNDS
                    self.drop_target()
            # Too hurt to fight: go home and heal instead of hovering here (retreat() walks us out of
            # range, then recalls once nothing can hit us).
            if not healthy:
                self.going_home = True
            self.back_off(me, seen)
            return True
        return False

    def close_in(self, me: Champion, tiles: list[Vec2], avoid: Optional[Bitboard] = None) -> bool:
        """A ranged champion with nothing in range and a target one or two tiles too far: get in range without
        giving up this turn's attack. Returns True if we are in range now and may still attack (the caller hits).

        - One tile short and an attack reset ready: step in, then reset (a walk uses a ranged champion's attack;
          the reset gives it back).
        - Up to a dash short: dash in (a dash is not a walk, so the attack is still there).
        We land as far from the targets as still reaches one. [Mite's Vesper Vale, 20 games turn by turn: 14% of
        her turns hitting a champion are dash-then-attack (from 5 or 4 tiles to 3) and 14% walk-reset-attack (from
        4 to 3); against camps 4% and 6%. She deals 71 damage per turn near an enemy, v7's dealt 40 and never
        closed a gap: with an enemy at 4 tiles Mite's hits on 21% of turns, ours on 2%.]
        ``avoid``: tiles we must not land on (respawning camps)."""
        reach: int = self.melee_reach
        caster: casting.Caster = self.kit()
        if reach <= 1 or not tiles or not caster.ready or not me.can_attack():
            return False
        position: Vec2 = me.position()
        gap: int = min(distance(position, tile) for tile in tiles)
        if gap <= reach:
            return False
        dash: Optional[casting.Slot] = None if caster.landing_dash else caster.has(casting.DASH)
        reset: Optional[casting.Slot] = caster.has(casting.RESET)
        stride: int = dash.reach if dash is not None and dash.reach > 0 else 2
        if not ((reset is not None and gap == reach + 1) or (dash is not None and gap <= reach + stride)):
            return False
        spots: Bitboard = cambc.Bitboard()
        for tile in tiles:
            spots |= tiles_around(tile, reach)
        blocked: Bitboard = blocked_tiles()
        if avoid is not None:
            blocked = blocked | avoid
        spots &= ~blocked

        def far_first(spot: Vec2) -> int:
            return -min(distance(spot, tile) for tile in tiles)

        if reset is not None and gap == reach + 1 and me.can_move():
            steps: list[Vec2] = sorted((spots & tiles_around(position, 1)).positions(), key=far_first)
            for step in steps[:2]:
                if try_move(lambda step=step: me.move_absolute(step)):
                    return caster.reset()
        if dash is not None:
            landings: list[Vec2] = sorted((spots & tiles_around(position, stride)).positions(), key=far_first)
            return bool(landings) and caster.dash_to(landings)
        return False

    def passing_casts(self, me: Champion, enemies: list[Champion]) -> bool:
        """Casts at enemies already within our basic attack range when we don't take the fight (we hit them
        anyway). Returns True if we cast."""
        seen: list[tuple[Champion, Vec2]] = located(enemies)
        if not seen:
            return False
        try:
            reach: Bitboard = me.attack_tiles()
        except cambc.Error:
            return False
        close: list[tuple[Champion, Vec2]] = [(enemy, tile) for enemy, tile in seen if reach.is_set(tile)]
        return bool(close) and self.fight_casts(me, [enemy for enemy, _ in close], close)

    def retreat_casts(self, me: Champion, seen: list[tuple[Champion, Vec2]]) -> bool:
        """Backing off: stun the nearest enemy if our stun leaves the walk free (Cassi), else shield up."""
        caster: casting.Caster = self.kit()
        if not caster.ready:
            return False
        stun: Optional[casting.Slot] = caster.has(casting.CC)
        if stun is not None and not stun.exclusive:
            position: Vec2 = me.position()
            for enemy, tile in sorted(seen, key=lambda pair: distance(position, pair[1])):
                if distance(position, tile) <= stun.reach and caster.use(stun, enemy):
                    return True
        return caster.shield(True)

    def fight_casts(self, me: Champion, targets: list[Champion], seen: list[tuple[Champion, Vec2]]) -> bool:
        """Casts before our attack in a fight we take (see casting.py): a stun or spell on the weakest target,
        else a Heart of Ruin landing onto the most enemies, else a shield. Returns True if we cast."""
        caster: casting.Caster = self.kit()
        if not caster.ready:
            return False
        order: list[Champion] = list(targets)
        focus_order(order)
        tiles: dict[int, Vec2] = {int(enemy): tile for enemy, tile in seen}
        ordered: list[tuple[Unit, Vec2]] = [(enemy, tiles[int(enemy)]) for enemy in order if int(enemy) in tiles]
        if caster.strike(me, ordered, self.melee_reach, pvp=True):
            return True
        position: Vec2 = me.position()
        if caster.landing_dash and caster.has(casting.DASH) is not None:
            hits: Bitboard = cambc.Bitboard()
            for _, tile in seen:
                hits.set(tile)
            sleeping: Bitboard = cambc.vision.camp_tiles() & ~cambc.vision.awake_camp_tiles()
            if caster.land_dash(me, hits, sleeping, ~blocked_tiles()):
                return True
        near: bool = any(distance(position, tile) <= casting.SHIELD_RADIUS for _, tile in seen)
        return caster.shield(near)

    def defend_spawn(self) -> bool:
        """We stand on our spawn (it heals us every turn) and enemies are close. Returns True if that used our turn.

        - Always hit an enemy in range, even while healing (standing still to attack costs nothing).
        - Step out to engage only when healthy and our ready champions here at least match the campers;
          otherwise stay on the spawn, so we don't walk out one at a time and get picked off.
        """
        me: Champion = cambc.me()
        position: Vec2 = me.position()
        # An enemy on its own spawn isn't camping ours: where the spawns touch (00reverse-spiral, 00rushbait-v2) both
        # teams stood on their spawns hitting each other for 2,000 rounds, healed every turn, and nobody farmed.
        theirs: Bitboard = game_map.spawn_region(Team.ENEMY)
        campers: list[Champion] = [
            enemy
            for enemy, tile in located(get_visible_enemies())
            if distance(position, tile) <= SPAWN_GUARD_RADIUS and not theirs.is_set(tile)
        ]
        if not campers:
            return False

        attacked: bool = attack_first_in_range(campers)
        left: list[tuple[Champion, Vec2]] = located(campers)  # our hit may have killed one
        ready: int = 0
        if me.health() >= SALLY_HEALTH * me.max_health():
            ready = 1 + ready_allies(me, ENGAGE_RADIUS, SALLY_HEALTH)
        if left and ready and ready >= len(left) and me.can_move():
            spot: Vec2 = min((tile for _, tile in left), key=lambda tile: distance(position, tile))
            if move_towards_closest(tiles_around(spot, 1)) and not attacked:
                attack_first_in_range([enemy for enemy, _ in left])
        return True

    def walk_from_spawns(self) -> tuple[cambc.DistanceField, cambc.DistanceField]:
        """Walking distance from our spawn and from theirs to every tile, worked out once."""
        if self.spawn_fields is None:
            terrain: Bitboard = game_map.walls() | game_map.holes() | game_map.altars()
            ally_spawn: Bitboard = game_map.spawn_region(Team.ALLY)
            enemy_spawn: Bitboard = game_map.spawn_region(Team.ENEMY)
            ours: cambc.DistanceField = cambc.DistanceField()
            ours.compute(terrain | enemy_spawn, ally_spawn, cambc.Bitboard())
            theirs: cambc.DistanceField = cambc.DistanceField()
            theirs.compute(terrain | ally_spawn, enemy_spawn, cambc.Bitboard())
            self.spawn_fields = ours, theirs
        return self.spawn_fields

    def on_enemy_side(self, position: Vec2) -> bool:
        """True if ``position`` is in the enemy third by walking distance from the two spawns."""
        ours, theirs = self.walk_from_spawns()
        to_us, to_them = ours.get(position), theirs.get(position)
        if to_us >= farming.UNREACHED or to_them >= farming.UNREACHED or to_us + to_them == 0:
            return False
        return to_us / (to_us + to_them) > CHASE_SHARE

    def place_ward(self) -> None:
        """Ward whenever the charge is back (section 8: Mite re-wards every ~14 rounds, 62% in bushes).

        Prefer a bush in reach (bushes hide enemies), closest to the camp we farm; else the tile closest to it.
        """
        me: Champion = cambc.me()
        if (
            not me.is_alive()
            or me.is_recalling()
            or me.is_submitting_gems()
            or me.is_teleporting()
            or me.ward_cooldown() > 0
        ):
            self.ward_ready_since = None
            return
        now: int = cambc.round_number()
        if self.ward_ready_since is None:
            self.ward_ready_since = now
        try:
            spots: Bitboard = me.ward_placement_tiles()
        except cambc.Error:
            return  # seen once on 04mountain-pass ("Invalid metadata") although we were alive: skip this ward
        if spots.is_empty():
            return
        bushes: Bitboard = spots & game_map.bushes()
        if bushes.is_empty() and now - self.ward_ready_since < WARD_BUSH_WAIT:
            return  # wait a little for a bush: Mite wards every ~22 rounds, mostly in bushes
        choices: list[Vec2] = (spots if bushes.is_empty() else bushes).positions()
        if self.target is not None and self.camp_layout is not None:
            # Chebyshev distance to the group's nearest spawn tile, for the few tiles in reach (a full-map
            # distance field per group cost up to ~1.9M fuel on a big map).
            camp_tiles: list[Vec2] = self.group_tiles[self.target]
            spot: Vec2 = min(choices, key=lambda p: min(p.chebyshev_distance(tile) for tile in camp_tiles))
        else:
            # No camp to watch: the bush (or tile) furthest from our spawn, i.e. towards where enemies come from.
            # As the crow flies: two full-map walk fields (walk_from_spawns) cost ~1.8M fuel on a big map.
            homes: list[Vec2] = game_map.spawn_region(Team.ALLY).positions()
            spot = max(choices, key=homes[0].chebyshev_distance) if homes else choices[0]
        with contextlib.suppress(cambc.Error):  # e.g. the tile turned out to be blocked
            if me.place_ward(spot):
                self.ward_ready_since = None

    def farm_camps(self) -> bool:
        """Farm our own camp group: pick it, claim it, walk there, clear it and capture it.

        Returns True if we have a target (attacking, walking or holding a capture).
        """
        me: Champion = cambc.me()
        if me.position().x < 0:
            return True  # killed earlier in our own turn (a dead champion is at (-1, -1)): nothing to do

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

            # Store in camp_layout, with each group's tiles as a list and as row-major indices
            self.camp_layout = spawns, groups
            width: int = game_map.width()
            self.map_width = width
            self.group_tiles = [tiles.positions() for _, tiles in groups]
            self.group_cells = [[tile.y * width + tile.x for tile in tiles] for tiles in self.group_tiles]
            # itemgetter with several indices returns a tuple; with one, a single value: wrap it the same way.
            self.group_reads = [
                operator.itemgetter(*cells) if len(cells) > 1 else operator.itemgetter(cells[0])
                for cells in self.group_cells
            ]
            self.cell_group = {cell: i for i, cells in enumerate(self.group_cells) for cell in cells}

        spawns, groups = self.camp_layout
        goals_by_group: dict[int, Bitboard] = {}  # visible groups: the tiles to walk to
        capturing: Bitboard = cambc.Bitboard()  # spawn tiles of visible groups with a reward to capture
        blockers: Bitboard = cambc.Bitboard()  # spawn tiles of visible groups waiting to respawn
        visible: Bitboard = cambc.vision.visible_tiles()
        live_camps: Bitboard = cambc.vision.camp_tiles()

        # Track group states. Only a RewardAvailable group's empty spawn tiles are worth
        # standing on: standing on a respawning group's tile blocks its respawn (timer stuck at 0).
        now: int = cambc.round_number()
        i: int
        group: CampGroup
        tiles: Bitboard
        # Groups with a spawn tile in sight (one board AND, not one per group); the others keep what we last knew.
        width: int = self.map_width
        cell_group: dict[int, int] = self.cell_group
        in_sight: set[int] = {cell_group[tile.y * width + tile.x] for tile in (spawns & visible).positions()}
        for i in sorted(in_sight):
            group, tiles = groups[i]

            # Alive | RewardAvailable | Respawning; only readable while a spawn tile is in vision
            state: CampGroupState = group.state()
            if isinstance(state, game_map.CampGroupRespawning):
                # timer 0 means "blocked by an occupied spawn tile": we can't tell for how long.
                self.respawn_at[i] = now + (state.timer if state.timer > 0 else BLOCKED_RESPAWN_GUESS)
                blockers |= tiles
                continue

            if isinstance(state, game_map.CampGroupRewardAvailable):
                # A group we left to a squad mate keeps the respawn we expect after its capture (yield_capture).
                if self.avoid_until.get(i, 0) <= now:
                    self.respawn_at.pop(i, None)
                capturing |= tiles
                goals_by_group[i] = tiles
            else:
                self.respawn_at.pop(i, None)
                # Alive: head for the camps themselves (we stop next to them), not their empty tiles.
                live: Bitboard = tiles & live_camps
                goals_by_group[i] = tiles if live.is_empty() else live  # unseen camps (e.g. in a bush)
        self.respawn_blockers = blockers

        position: Vec2 = me.position()
        target: Optional[int] = self.choose_target(now)
        # Our squad's group is dead: the squad mate first in the capture order takes the reward alone, the rest
        # walk on (a capture splits the reward among everyone on the group's tiles).
        if target is not None and capturing.is_set(self.group_tiles[target][0]) and self.yield_capture(target, now):
            target = self.choose_target(now)
        yielded: Bitboard = cambc.Bitboard()
        for group_index, until in self.avoid_until.items():
            if until > now and group_index != target:
                yielded |= groups[group_index][1] & capturing
        if not yielded.is_empty():
            capturing &= ~yielded
            blockers |= yielded
        goals: Bitboard = goals_by_group.get(target, groups[target][1]) if target is not None else cambc.Bitboard()

        # Standing on a respawning group's tile blocks its respawn: step off it, towards our goal
        # if we have one (stepping off "anywhere" can lead straight back onto it next turn).
        if blockers.is_set(position):
            if not move_towards_closest(goals.copy(), avoid=blockers) and not move_towards_closest(
                tiles_around(position, 1) & ~spawns, avoid=blockers
            ):
                # Boxed in by the group's own tiles (the middle of a group three wide, or a corner): walk across
                # them. [04standing-stones: a squad mate stood in the middle of our biggest group for 1,600 rounds,
                # and it could never respawn.]
                move_towards_closest(tiles_around(position, 3) & ~spawns)
            return True

        # Standing on a capturable spawn tile = capturing its reward (needs 5 quiet rounds).
        if not capturing.is_set(position):
            self.capture_turns = 0
        else:
            self.stuck_turns = 0
            # A capture takes five rounds unless an enemy stands on the group too: then nobody gets it. Leave it
            # rather than wait all game [01yellow-brick-road: a row of 30 gold clusters is one group across the map,
            # and both teams stood on it for 700 rounds].
            self.capture_turns += 1
            if self.capture_turns > CAPTURE_GIVE_UP:
                self.capture_turns = 0
                group_on: Optional[int] = self.cell_group.get(position.y * width + position.x)
                if group_on is not None:
                    self.avoid_until[group_on] = now + GIVE_UP_ROUNDS
                    if group_on == self.target:
                        self.drop_target()
                return True
            # We stand here until the reward comes: measure the walks for the next target now, so the turn the
            # capture ends only has the scoring left to pay for (it used to cost a turn standing still).
            if self.walks_from != position and self.walks_round >= 0 and self.has_fuel(self.walk_cost):
                self.measure_walks(now)
            return True

        if target is None:
            self.no_target_turns += 1
            return self.scoring_next  # picking a target next turn: hold still rather than recall
        self.no_target_turns = 0

        # A group too tough for one: go in together (see wait_for_squad).
        if target < len(self.lone_risk) and self.lone_risk[target] and self.wait_for_squad(me, target, now):
            return True

        # Waiting for our prize to respawn: stand next to it (on it would block the respawn) and be first there.
        if (
            target in self.prizes
            and self.respawn_at.get(target, 0) > now
            and min(distance(position, tile) for tile in self.group_tiles[target]) <= PRIZE_HOLD_RANGE
        ):
            self.stuck_turns = 0
            return True

        # Casts first (a dash or a spell changes what we can hit), then hit our own group's camps, plus any
        # awake camp that is already hitting us. Sleeping camps of other groups are left alone: hitting one
        # wakes its whole group.
        # The group's monsters first, its clusters once they are dead (see camp_key): we walk up to a monster
        # and leave the clusters we pass alone, unless there is nothing else we can do this turn.
        fighters: Bitboard = self.fighters(target, goals)
        acted: bool = self.farm_casts(me, target)
        if me.position().x < 0:
            return True  # killed during our own turn [00lanes vs CB]
        acted = self.hit(self.camps_to_hit(target, fighters), True) or acted
        if not acted and self.melee_reach > 1:
            # Ranged, a camp of ours just out of range: step or dash in and shoot this turn (see close_in).
            near: list[Vec2] = (fighters & live_camps & tiles_around(me.position(), self.melee_reach + 2)).positions()
            if near and self.close_in(me, near, blockers | self.respawn_blockers):
                acted = self.hit(self.camps_to_hit(target), True) or acted
        # Walking to a far target: dash along the way (Heart of Ruin keeps its dash for the opener when close).
        far: int = casting.OPENER_KEEP if self.kit().landing_dash else casting.TRAVEL_DASH_MIN
        if move_towards_closest(fighters.copy(), avoid=blockers, caster=self.kit(), dash_far=far, hop=self.hopper()):
            self.hit(self.camps_to_hit(target), True)
            acted = True
        elif not acted and me.is_alive():
            if self.hit(self.camps_to_hit(target), True):
                acted = True  # no step to take: whatever is in range, clusters included
            elif (goals & tiles_around(me.position(), 1) & live_camps).is_empty() and self.break_through(
                fighters.copy(), avoid=blockers
            ):
                acted = True
        if not me.is_alive():
            return True  # killed during our own turn (e.g. Ren's retaliation): nothing left to check

        # Next to a live camp we can't hit this turn (e.g. ranged after moving) still counts as busy.
        busy: bool = acted or not (goals & tiles_around(me.position(), 1) & live_camps).is_empty()
        self.stuck_turns = 0 if busy else self.stuck_turns + 1
        if self.stuck_turns >= STUCK_TURNS:
            self.avoid_until[target] = now + GIVE_UP_ROUNDS
            self.drop_target()
        return True

    def yield_capture(self, group: int, now: int) -> bool:
        """Leave ``group`` (dead, its reward waiting) to a squad mate first in the capture order, if one that claims
        it is within CAPTAIN_RANGE of its tiles. Returns True if we gave the group up."""
        me: Champion = cambc.me()
        allies: list[Champion] = self.roster()
        if self.rank is None or self.rank >= len(self.capture_keys):
            return False
        mine: tuple[int, int] = self.capture_keys[self.rank]
        tiles: list[Vec2] = self.group_tiles[group]
        claims: dict[int, list[int]] = farming.other_claims(me, allies)
        for rank in claims.get(group, []):
            if rank >= len(self.capture_keys) or self.capture_keys[rank] > mine:
                continue
            try:
                spot: Vec2 = allies[rank].position()
            except cambc.Error:
                continue  # out of our sight: not here yet
            if min(distance(spot, tile) for tile in tiles) <= CAPTAIN_RANGE:
                self.avoid_until[group] = now + YIELD_ROUNDS
                # It respawns a full timer after the capture: don't walk back before (we won't see it go).
                with contextlib.suppress(cambc.Error):
                    timer: int = self.camp_layout[1][group][0].max_respawn_timer() if self.camp_layout else 0
                    self.respawn_at[group] = now + farming.CAPTURE_TURNS + timer
                self.drop_target()
                return True
        return False

    def farm_casts(self, me: Champion, target: int) -> bool:
        """Casts while farming ``target`` (see casting.py), most valuable first. Returns True if we cast.

        Heart of Ruin's landing dash onto the most camps > a spell or hurting stun on the weakest camp in reach >
        a pure stun on the camp nearest us when we or a party ally are hurt > a shield when camps are close >
        a heal. (A dash along the walk to a far target happens in move_towards_closest.)
        """
        caster: casting.Caster = self.kit()
        if not caster.ready or self.camp_layout is None:
            return False
        position: Vec2 = me.position()
        if position.x < 0:
            return False  # killed earlier this turn (a dead champion is at (-1, -1)) [04gem-caverns vs CB: Cassi]
        group_tiles: Bitboard = self.camp_layout[1][target][1]
        live: Bitboard = cambc.vision.camp_tiles()
        awake: Bitboard = cambc.vision.awake_camp_tiles()
        fair: Bitboard = (group_tiles & live) | awake  # what we may hit without waking another group

        # Landing dash (Heart of Ruin) once a camp is within dash reach + landing radius (3 tiles).
        if (
            caster.landing_dash
            and caster.has(casting.DASH) is not None
            and not (fair & tiles_around(position, 3)).is_empty()
            and cambc.fuel_remaining() >= OPTIONAL_FUEL
            and caster.land_dash(me, fair, live & ~fair, ~(blocked_tiles() | self.respawn_blockers))
        ):
            return True

        in_reach: Bitboard = fair & tiles_around(position, casting.SHIELD_RADIUS)
        stun: Optional[casting.Slot] = caster.has(casting.CC)
        # A pure stun (Cassi) is only for awake camps biting a hurt champion: don't read camps for it otherwise.
        stun_wanted: bool = stun is not None and (
            stun.modifier > 0 or (not (awake & in_reach).is_empty() and self.someone_hurt(me))
        )
        if not in_reach.is_empty() and (caster.has(casting.DAMAGE) or caster.has(casting.AOE) or stun_wanted):
            camps: list[tuple[Unit, Vec2]] = list(camps_on(in_reach))
            camps.sort(key=self.camp_key)  # spells go on the monsters, not on a 120-health cluster
            if caster.strike(me, camps, self.melee_reach, pvp=False):
                return True
            if stun_wanted and stun is not None and stun.modifier == 0:
                biting: list[tuple[Unit, Vec2]] = [(camp, spot) for camp, spot in camps if awake.is_set(spot)]
                if caster.stun_attacker(me, biting, True):
                    return True

        if caster.shield(not in_reach.is_empty()):
            return True
        return caster.has(casting.HEAL) is not None and caster.heal(me, cambc.vision.champions(Team.ALLY))

    @staticmethod
    def someone_hurt(me: Champion) -> bool:
        """We, or an ally next to us (a party), are below casting.HURT_SHARE of health: their camp should skip a hit."""
        if me.health() < casting.HURT_SHARE * me.max_health():
            return True
        return ready_allies(me, 2, 0.0) > ready_allies(me, 2, casting.HURT_SHARE)

    def camps_to_hit(self, target: int, fighters: Optional[Bitboard] = None) -> list[Camp]:
        """Visible camps of our target group, plus awake camps of any group, when one could be in attack range;
        best target first (camp_key). ``fighters``: the group's live monsters (see fighters): while we can
        still walk and none of them is in range, the group's clusters are left alone (hitting one wakes the
        monsters, which then hit us while we deal with clusters)."""
        me: Champion = cambc.me()
        if self.camp_layout is None or not me.can_attack():
            return []
        tiles: Bitboard = self.camp_layout[1][target][1]  # camps stand on their group's spawn tiles
        reach: Bitboard = me.attack_tiles()
        awake: Bitboard = cambc.vision.awake_camp_tiles()
        in_range: Bitboard = (tiles | awake) & reach
        if in_range.is_empty():
            return []  # nothing we could hit
        if (
            fighters is not None
            and me.can_move()
            and (fighters & reach).is_empty()
            and (fighters & awake).is_empty()
            and not (tiles & cambc.vision.camp_tiles() & ~fighters).is_empty()
        ):
            in_range = awake & ~tiles & reach  # only its sleeping clusters in range: walk on to the monsters
            if in_range.is_empty():
                return []
        found: list[tuple[Camp, Vec2]] = camps_on(in_range)
        if len(found) > 1:
            found.sort(key=self.camp_key)
        return [camp for camp, _ in found]

    def camp_key(self, pair: tuple[Unit, Vec2]) -> tuple[bool, float]:
        """Sort key for the camps we fight: the ones that hit back first, weakest first, then the clusters. A group
        is only captured once every camp is dead, and a cluster never hurts us, so every turn spent on one while a
        monster lives is a free hit for the monster. [v6 hit the weakest camp first, i.e. the 120-health clusters:
        on a wolf with two clusters that is 4 of 26 turns under fire for nothing, on 02gift-wrapping's two elk with
        14 gem clusters 28 turns of two elk; and its damage spells went on clusters.] Whether a tile's camp hits
        back is remembered (its type never changes): one engine read per camp."""
        camp, tile = pair
        cell: int = tile.y * self.map_width + tile.x
        fights: Optional[bool] = self.tile_fights.get(cell)
        try:
            if fights is None:
                fights = camp.strength() > 0
                self.tile_fights[cell] = fights
            return not fights, camp.health()
        except cambc.Error:
            return True, float(1 << 30)

    def fighters(self, group: int, live: Bitboard) -> Bitboard:
        """The tiles in ``live`` (our target group's goal tiles) whose camps hit back, when the group has both
        monsters and clusters and a monster is left; else ``live`` itself. A tile's camp type never changes, so
        each is read once."""
        mix: tuple = self.group_mix[group] if group < len(self.group_mix) else ()
        monsters: int = sum(1 for kind in mix if kind in farming.MONSTERS)
        if monsters == 0 or monsters == len(mix):
            return live
        width: int = self.map_width
        hitters: Bitboard = cambc.Bitboard()
        for tile in (live & cambc.vision.camp_tiles()).positions():
            cell: int = tile.y * width + tile.x
            fights: Optional[bool] = self.tile_fights.get(cell)
            if fights is None:
                try:
                    fights = cambc.vision.camp_at(tile).strength() > 0
                except cambc.Error:
                    continue  # left sight this turn
                self.tile_fights[cell] = fights
            if fights:
                hitters.set(tile)
        return live if hitters.is_empty() else hitters

    def choose_target(self, now: int) -> Optional[int]:
        """Keep, switch or pick the camp group we farm, and claim it in shared memory."""
        me: Champion = cambc.me()
        claims: dict[int, list[int]] = farming.other_claims(me, self.roster())
        rank: Optional[int] = self.rank
        target: Optional[int] = self.target

        # How many teammates claim each group. On our own target only lower-ranked ones count:
        # higher-ranked ones yield to us once the group is full.
        claimed: dict[int, int] = {group: len(ranks) for group, ranks in claims.items()}
        if target is not None and target in claims:
            claimed[target] = sum(1 for other in claims[target] if rank is None or other < rank)

        # Drop a target that won't be back by the time we get there, that we gave up on,
        # or that lower-ranked allies already fill (one champion per group, a small party for a tough one).
        walk: int = self.walks[target] if target is not None and target < len(self.walks) else 0
        # A prize is held: wait for it rather than leave it to the enemy (Mite re-takes 00anvil's gem groups every
        # 55-80 rounds; we left after each capture and came back 60-120 rounds later, after the enemy).
        held: bool = (
            target is not None and target in self.prizes and self.respawn_at.get(target, 0) <= now + PRIZE_WAIT_ROUNDS
        )
        if target is not None and (
            (self.respawn_at.get(target, 0) > now + walk and not held)
            or self.avoid_until.get(target, 0) > now
            or claimed.get(target, 0) >= self.party_for(target)
        ):
            target = None

        # A rescore is a walk field to every group plus the scoring of every group: up to ~2M fuel on a big map,
        # too much for one turn on top of the rest. So the walks are measured on one turn and the scoring done on
        # the next when this turn can't afford both (costs are measured on use: they depend on the map).
        # A scheduled rescore measures its walks the turn before and may wait up to RESCORE_DELAY_MAX rounds for
        # fuel; with no target at all (e.g. just captured) we hold still for one turn at most.
        since: int = now - self.target_round
        due: bool = target is None or since >= RESCORE_ROUNDS
        waited: bool = self.scoring_next
        self.scoring_next = False
        late: bool = target is None or since >= RESCORE_ROUNDS + RESCORE_DELAY_MAX
        # (The first scoring is exempt: its turn has twice the fuel, and the draft measured those walks.)
        if self.walks_round >= 0 and (due or since >= RESCORE_ROUNDS - 1):
            if not self.walks_fresh(now) and (late or self.has_fuel(self.walk_cost)):
                self.measure_walks(now)
            if not self.walks_fresh(now):
                due = False  # no fuel for the walks yet
            elif due and not waited and not (target is not None and late) and not self.has_fuel(self.score_cost):
                due = False  # walks done, scoring next turn
                self.scoring_next = target is None
        if due:
            fuel: int = cambc.fuel_remaining()
            scores: dict[int, float] = self.score_groups(now, claimed)
            spent: int = fuel - cambc.fuel_remaining()
            if spent > 0:  # (negative: we ran out during it and resumed)
                self.score_cost = spent
            self.target_round = now
            plan: Optional[map_plan.MapPlan] = map_plan.load()
            best: Optional[int] = max(scores, key=scores.__getitem__) if scores else None
            best = self.side_trip(best, scores, now)
            if target is None and not self.opened and plan is not None:
                # First pick of the match: the draft's opening for our slot, if we may farm it.
                self.opened = True
                opening: Optional[int] = plan.opening(plan.slot_for(me.champion_name()))
                target = opening if opening in scores else best
            else:
                # Switch when we have no valid target, or when the best is clearly better (no flip-flopping).
                if (
                    target is None
                    or target not in scores
                    or (best is not None and scores[best] >= SWITCH_FACTOR * scores[target])
                ):
                    target = best

        if target != self.target:
            self.stuck_turns = 0
        self.target = target
        farming.write_claim(rank, target)
        return target

    def wait_for_squad(self, me: Champion, target: int, now: int) -> bool:
        """For a group no party of ours can clear (party_size is None: the monoliths walling in our altar): wait
        just out of its camps' reach until our squad mates are near, then go in together. Returns True if we waited
        (or gave the group up) this turn.

        [Mite on 01boss-battle: the whole team goes at the monoliths at once around round 490 and kills them by 532
        with no deaths. v6 claimed them as a squad but arrived one at a time: 362 of its 484 rounds there had a
        single attacker, and it died to them 52 times.] Squad mates that never come (dead, gone home) leave us
        waiting: after RALLY_WAIT turns we give the group up for GIVE_UP_ROUNDS rather than go in alone. Once a
        camp of the group is awake (a mate is on it, or it is on us) we fight."""
        if self.camp_layout is None:
            return False
        group_tiles: Bitboard = self.camp_layout[1][target][1]
        camp_tiles: Bitboard = group_tiles & cambc.vision.camp_tiles()
        if camp_tiles.is_empty() or not (camp_tiles & cambc.vision.awake_camp_tiles()).is_empty():
            self.rally_turns = 0
            return False
        need: int = self.party_for(target)
        if self.herd_groups and target in self.herd_groups:
            # [00stampede, platform 01a1d718] Waiting for all six bodies (Cassi and Issac are two) never ended: 994
            # turns by the herd in rounds 500-1,169 and not one hit. The opponent took it with 2-4 champions.
            need = min(need, RALLY_SQUAD)
        allies: list[Champion] = self.roster()
        tiles: list[Vec2] = self.group_tiles[target]
        near: int = 1
        for rank in farming.other_claims(me, allies).get(target, []):
            try:
                spot: Vec2 = allies[rank].position()
            except cambc.Error:
                continue  # out of our sight: not here yet
            if min(distance(spot, tile) for tile in tiles) <= RALLY_RANGE:
                near += 1
        if near < need:
            # Never wait for the dead: everyone alive is as many as can come.
            alive: int = 1
            for ally in allies:
                with contextlib.suppress(cambc.Error):
                    alive += int(ally) != int(me) and ally.is_alive()
            need = min(need, alive)
        if near >= need:
            self.rally_turns = 0
            return False
        self.rally_turns += 1
        if self.rally_turns > RALLY_WAIT:
            self.rally_turns = 0
            self.avoid_until[target] = now + GIVE_UP_ROUNDS
            self.drop_target()
            return True
        reach: Bitboard = cambc.Bitboard()
        ring: Bitboard = cambc.Bitboard()
        for tile in camp_tiles.positions():
            radius: int = UNKNOWN_CAMP_RANGE
            with contextlib.suppress(cambc.Error):
                radius = cambc.vision.camp_at(tile).attack_range()
            reach |= tiles_around(tile, radius)
            ring |= tiles_around(tile, radius + 1)
        ring &= ~reach & ~blocked_tiles()
        self.stuck_turns = 0
        if ring.is_set(me.position()):
            return True
        move_towards_closest(ring, avoid=reach | self.respawn_blockers)
        return True

    def side_trip(self, best: Optional[int], scores: dict[int, float], now: int) -> Optional[int]:
        """While the prize we want respawns, a quick group of our own that we can clear, capture and walk back from
        in time; else ``best``. [Mite on 00anvil: the gold clusters near the gem groups at rounds 4, 5, 13, then
        64, 68, 76, and the gem groups as each respawns.] The walk back is taken to be as long as the walk there
        (we decide this standing at the prize)."""
        if best is None or best not in self.prizes:
            return best
        wait: int = self.respawn_at.get(best, 0) - now - (self.walks[best] if best < len(self.walks) else 0)
        if wait <= SIDE_TRIP_SLACK:
            return best
        trip: Optional[int] = None
        for group, score in scores.items():
            if group == best or group >= len(self.walks) or self.party_for(group) > 1:
                continue
            walk: int = self.walks[group]
            clear: float = self.group_rewards[group][0] / self.last_damage if self.group_rewards else wait
            if (
                self.respawn_at.get(group, 0) <= now + walk
                and 2 * walk + clear + farming.CAPTURE_TURNS + SIDE_TRIP_SLACK <= wait
                and (trip is None or score > scores[trip])
            ):
                trip = group
        return best if trip is None else trip

    def party_for(self, group: int) -> int:
        """Champions our target group needs (farming.party_size); 1 before the first scoring. An altar gate takes a
        full squad, and the whole team when party_size finds it too tough (see find_altar_gates)."""
        if group >= len(self.parties):
            return 1
        squad: int = min(farming.MAX_PARTY, max(1, len(self.roster()) - 1))
        party: Optional[int] = self.parties[group]
        if party is None:
            if (
                (self.altar_gates and group in self.altar_gates)
                or (self.herd_groups and group in self.herd_groups)
                or (self.monolith_herds and group in self.monolith_herds)
            ):
                return len(self.roster())  # the whole team, like Mite at the 01boss-battle monoliths
            return squad  # too tough for a party of our damage: only a teammate's group, with a squad
        if self.altar_gates and group in self.altar_gates:
            party = max(party, squad)
        return party

    def herds(self) -> set[int]:
        """Groups holding most of the gems we can reach that no party of ours can clear (see farming.JACKPOT_SHARE):
        the whole team's target, like an altar gate. Which groups hold the gems is worked out once; whether a party
        can clear them changes with our items (lone_risk)."""
        if self.herd_groups is None:
            self.herd_groups = {
                group
                for group in farming.jackpots(self.group_mix, self.zones)
                if farming.group_strength(self.group_mix[group]) <= farming.HERD_MAX_STRENGTH
            }
        if self.monolith_herds is None:
            self.monolith_herds = farming.monolith_jackpots(self.group_mix, self.zones)
        if not self.herd_groups:
            return self.herd_groups
        return {group for group in self.herd_groups if group < len(self.lone_risk) and self.lone_risk[group]}

    def find_altar_gates(self) -> set[int]:
        """Camp groups standing on every free tile next to one of our home altars: until a squad clears one, nobody
        can bank there. [01boss-battle, 02guardians: monoliths and holes surround the only altar; Mite clears the
        monoliths with its team around round 530-600, then banks.] One group per altar, the weakest: clearing any
        of them frees a tile (on 02guardians two monoliths each block a side, and squads split between them never
        killed either). Worked out once, after group_rewards."""
        if self.altar_gates is None:
            gates: set[int] = set()
            if self.camp_layout is not None and self.group_rewards is not None:
                width: int = self.map_width
                for altar in self.home_altars().positions():
                    free: list[Vec2] = (tiles_around(altar, 1) & ~static_blocked_tiles()).positions()
                    groups: set[Optional[int]] = {self.cell_group.get(tile.y * width + tile.x) for tile in free}
                    if free and None not in groups:
                        rewards: list[tuple[int, float]] = self.group_rewards
                        gates.add(
                            min(
                                (group for group in groups if group is not None),
                                key=lambda group: (rewards[group][0], group),
                            )
                        )
            self.altar_gates = gates
        return self.altar_gates

    def score_groups(self, now: int, claimed: dict[int, int]) -> dict[int, float]:
        """Score every camp group from where we stand (see farming.score_groups).

        ``claimed``: how many teammates claim each group (see choose_target).
        """
        if self.camp_layout is None:
            return {}
        me: Champion = cambc.me()
        groups: list[tuple[CampGroup, Bitboard]] = self.camp_layout[1]

        plan: Optional[map_plan.MapPlan] = map_plan.load()
        if self.group_rewards is None:
            # Read once: camp types, rewards and the draft plan's zones never change. The draft already read
            # every camp's type (map_plan extras); reading them again costs ~0.2-0.3M fuel on a big map.
            # Plain Python costs thousands of fuel per item here and this runs on the (short) first turn,
            # so every per-group step is as cheap as possible.
            count: int = len(groups)
            from_plan: Optional[list[tuple[int, ...]]] = plan_kinds(plan, count)
            if from_plan is not None:
                # Sorted plain ints from the draft (unreadable = map_plan.NONE): they are the mix key already.
                self.group_kinds = self.group_mix = from_plan
            else:
                self.group_kinds = [camp_kinds(group) for group, _ in groups]
                # Plain-int keys: hashing camp-type enums costs far more fuel. None (unreadable) sorts as -1.
                self.group_mix = [
                    tuple(sorted(-1 if kind is None else int(kind) for kind in kinds)) for kinds in self.group_kinds
                ]
            # Most groups share a mix (a lone wolf, a gem cluster...): work each reward out once.
            reward_of: dict[tuple, tuple[int, float]] = {}
            for mix in self.group_mix:
                if mix not in reward_of:
                    reward_of[mix] = farming.group_reward(mix)
            self.group_rewards = [reward_of[mix] for mix in self.group_mix]
            if plan is not None:
                self.zones, self.late = plan.zones_and_late(count)
                self.prizes = plan.prizes(count)
            else:
                self.zones = [map_plan.ZONE_OWN] * count
                self.late = [farming.C.MONOLITH in kinds for kinds in self.group_kinds]
            self.dangers_for = None
            self.herd_groups = None
            self.monolith_herds = None

        # Walks measured a turn or two ago (choose_target splits a rescore over two turns) are close enough.
        if not self.walks_fresh(now):
            self.measure_walks(now, plan)
        walks: list[int] = self.walks

        excluded: set[int] = {i for i, until in self.avoid_until.items() if until > now}
        ahead: bool = cambc.global_submitted_gems(Team.ALLY) > cambc.global_submitted_gems(Team.ENEMY)
        resets, multiplier = self.kit().damage_profile()
        damage: float = farming.damage_per_turn(me.strength(), me.focus(), resets, multiplier)
        self.last_damage = damage
        # Groups we can't clear within a few trips home are off the list; Jungle / Durability cut camp damage.
        # Only changes when we buy items, so it is recomputed only then.
        taken: float = self.camp_damage_factor()
        # Party sizes too: several trip estimates per group were enough to run a scoring turn out of fuel.
        max_health: float = me.max_health()
        bodies: int = len(self.roster())
        if self.dangers_for != (damage, taken, max_health):
            # Most groups share a camp mix (a lone wolf, a gem cluster...): work each mix out once.
            by_mix: dict[tuple, tuple[float, Optional[int], bool]] = {}
            self.dangers, self.parties, self.lone_risk = [], [], []
            for mix in self.group_mix:
                if mix not in by_mix:
                    danger: float = taken * farming.damage_taken(mix, damage)
                    alone: Optional[int] = farming.party_size(danger, max_health)
                    by_mix[mix] = danger, farming.squad_size(mix, alone, bodies), alone is None
                danger, party, risky = by_mix[mix]
                self.lone_risk.append(risky)
                if (
                    party is not None
                    and len(self.parties) in self.prizes
                    and not any(kind in farming.MONSTERS for kind in mix)
                ):
                    # A prize of clusters goes to whoever clears it first: a big one gets a party that clears it
                    # fast (00vault: 49 gem clusters). Monster groups keep their squads (squad_size).
                    party = max(party, farming.prize_party(self.group_rewards[len(self.parties)][0], damage, bodies))
                self.dangers.append(danger)
                self.parties.append(party)
            self.dangers_for = (damage, taken, max_health)
        gates: set[int] = self.find_altar_gates() if now >= GATE_ROUND else set()
        if now >= farming.HERD_ROUND:
            gates = gates | self.herds()
            # v8: monoliths holding every gem we can reach are herds too, ahead or not (farming.monolith_jackpots).
            if self.monolith_herds and now >= farming.MONOLITH_ROUND:
                gates = gates | self.monolith_herds
        scores: dict[int, float] = farming.score_groups(
            self.group_rewards,
            walks,
            self.zones,
            self.late,
            self.respawn_at,
            excluded,
            now,
            damage,
            ahead,
            self.dangers,
            me.health(),
            max_health,
            claimed,
            self.parties,
            gates,
            self.prizes,
            bodies,
        )
        if not scores and claimed:
            # Nothing we could clear with a party of our own damage: join a group a teammate fights (Mite fights in
            # squads) rather than stand idle [04standing-stones: Heart of Ruin stood still for 1,400 rounds].
            scores = farming.score_groups(
                self.group_rewards,
                walks,
                self.zones,
                self.late,
                self.respawn_at,
                excluded,
                now,
                damage,
                ahead,
                self.dangers,
                me.health(),
                max_health,
                claimed,
                self.parties,
                gates | set(claimed),
                self.prizes,
            )
        return scores

    def walks_fresh(self, now: int) -> bool:
        """``self.walks`` can be scored with: measured in the last WALKS_FRESH rounds, or from the tile we are on."""
        if self.walks_round < 0:
            return False
        return now - self.walks_round <= WALKS_FRESH or self.walks_from == cambc.me().position()

    @staticmethod
    def has_fuel(cost: int) -> bool:
        """Enough fuel left this turn for work costing ``cost``, with TURN_REST_FUEL to spare for the rest."""
        return cambc.fuel_remaining() >= cost + TURN_REST_FUEL

    def measure_walks(self, now: int, plan: Optional[map_plan.MapPlan] = None) -> None:
        """Walking distance from us to every group (``self.walks``), for scoring.

        One walk from us over terrain; a group is as far as its nearest spawn tile. Reading the whole field as one
        buffer is far cheaper than a field.get() call per tile. The very first scoring happens on our spawn, where
        the draft already measured these walks (map_plan extras): that saves a full-map walk on the first turn,
        the one that runs out of fuel on big maps.
        """
        if self.camp_layout is None:
            return
        me: Champion = cambc.me()
        from_spawn: Optional[list[int]] = None
        if not self.walks and game_map.spawn_region(Team.ALLY).is_set(me.position()):
            from_spawn = plan_walks(plan if plan is not None else map_plan.load(), len(self.camp_layout[1]))
        if from_spawn is not None:
            self.walks = from_spawn
        else:
            fuel: int = cambc.fuel_remaining()
            field: cambc.DistanceField = cambc.DistanceField()
            field.compute(static_blocked_tiles(), tiles_around(me.position(), 0), cambc.Bitboard())
            distances = field.export_linear_buffer()
            walks: list[int] = []
            for cells, read in zip(self.group_cells, self.group_reads, strict=True):
                walks.append(min(read(distances)) if len(cells) > 1 else read(distances))
            self.walks = walks
            spent: int = fuel - cambc.fuel_remaining()
            if spent > 0:  # (negative: we ran out during it and resumed)
                self.walk_cost = spent
        self.walks_round = now
        self.walks_from = me.position()

    def camp_damage_factor(self) -> float:
        """Share of camp damage we take: Jungle emblem -30%, Durability emblem -10% (GameRules emblem table)."""
        counts: list[int] = cambc.me().item_count()
        factor: float = 1.0
        for emblems, cut in damage_cut_emblems():
            if any(counts[emblem] for emblem in emblems):
                factor *= cut
        return factor

    def deposit(self) -> bool:
        """Walk to an altar and tribute. Returns True while in the deposit state.

        Enter when (a) carrying >= DEPOSIT_THRESHOLD gems -> our home altar (the nearest home-side one),
        (b) carrying >= MID_BAG_THRESHOLD gems and a home-side altar is within MID_BAG_RANGE,
        (c) carrying >= NEAR_ALTAR_THRESHOLD gems and a home-side altar is within NEAR_ALTAR_RANGE,
        or (d) our camp is still respawning and the trip fits in the wait (see choose_altar).
        Home-side altars come from the draft's map plan (home and backup); without a plan, any altar.
        The chosen altar is kept in ``self.focused_altar`` so it is only looked up once.
        """
        me: Champion = cambc.me()
        if me.position().x < 0:
            return True  # killed earlier in our own turn
        self.choose_altar()
        if self.focused_altar is None:
            return False  # nothing to bank yet: farm
        altar: Vec2 = self.focused_altar
        # A monolith's bag waits for its escort before walking into enemies (see ESCORT_BYTE).
        if self.monolith_herds and me.gem_count() >= ESCORT_MIN_GEMS and self.await_escort(me, altar):
            return True

        # Where to stand: a tile next to the altar with no camp on it. A live camp's tile counts as a walk goal
        # (farming stops next to camps), so with camps by the altar we used to stop next to one for good
        # [01shortcut: a monolith group covers 3 of the 8 tiles, and the carriers waited beside it all game]. Only
        # when camps stand on every tile is a camp tile the goal (we walk up to it and wait for a squad to clear it).
        ring: Bitboard = tiles_around(altar, 1) & ~static_blocked_tiles()
        open_ring: Bitboard = ring & ~cambc.vision.camp_tiles()
        stand: Bitboard = open_ring if not open_ring.is_empty() else ring
        reach: Optional[Bitboard] = None

        # Awake camps by the altar. Damage doesn't stop a tribute, but it takes ceil(gems / 10) turns under fire.
        # Each camp only reaches its own attack range, so tribute from a tile none of them reach when there is
        # one. [04horseshoes: four golems stand five tiles from the altars and reach four; whoever farms them
        # keeps them awake, and waiting for "no awake camp within six tiles" left our carriers standing at the
        # ring's entrance for 15% of the match, while the altar tiles in line with it were never in reach.]
        awake: Bitboard = cambc.vision.awake_camp_tiles() & tiles_around(altar, THREAT_RADIUS + 1)
        if not awake.is_empty():
            threats: list[tuple[Bitboard, float]] = self.camp_threats(awake)
            reach = cambc.Bitboard()
            for tiles, _ in threats:
                reach |= tiles
            free: Bitboard = stand & ~static_blocked_tiles()
            safe: Bitboard = free & ~reach
            if not safe.is_empty():
                stand = safe
            else:
                # Every tile is in reach: take the least-hit one if we survive the whole tribute comfortably
                # (staying above the health at which abandon_tribute gives it up); otherwise wait out of reach.
                # Camps fall asleep after two turns with nobody in range. Out of reach means off every tile they
                # can hit, spawn included: on 04plaza a golem by our altar can reach part of our spawn, and
                # champions waiting there kept it awake for 1,700 rounds.
                spot: Optional[Vec2] = self.tribute_under_fire(me, free, threats)
                if spot is None:
                    # While camps still wall the altar in, waiting for them to sleep gets us nowhere: keep clearing
                    # the way [02the-pack: one hit woke the 48 wolves ringing the altar, and the carriers then
                    # waited out of reach all game]. Otherwise wait, but not for ever.
                    if walled_off(free) and self.break_through(free.copy()):
                        self.bank_stuck = 0
                        return True
                    self.bank_stuck += 1
                    if self.bank_stuck >= BANK_WAIT_TURNS:
                        self.bank_stuck = 0
                        self.blocked_altars[(altar.x, altar.y)] = cambc.round_number() + BANK_RETRY_ROUNDS
                        self.focused_altar = None
                        return False
                    everything: Bitboard = cambc.vision.awake_camp_tiles()
                    if not step_out_of_reach(everything, only=game_map.spawn_region(Team.ALLY)):
                        step_out_of_reach(everything)
                    return True
                stand = tiles_around(spot, 0)
                reach = None  # we take the hits: no detour either

        # Not there yet: step towards it, around the camps' reach if a way exists; through camps that wall it off.
        if not stand.is_set(me.position()):
            dash: int = casting.TRAVEL_DASH_MIN
            hop: Optional[Callable[[Vec2], bool]] = self.hopper()
            moved: bool = (
                reach is not None
                and move_towards_closest(stand.copy(), avoid=reach, caster=self.kit(), dash_far=dash, hop=hop)
            ) or move_towards_closest(stand.copy(), caster=self.kit(), dash_far=dash, hop=hop)
            # Back on a tile we stood on a few turns ago is no progress: walks only see the camps in sight, so a
            # ring of camps looks open where we can't see it [02the-pack: carriers paced between two tiles all
            # game]. Then clear the way, counting unseen camp tiles as camps.
            spot: Vec2 = me.position()
            if moved and (spot.x, spot.y) in self.bank_trail:
                moved = False
            self.bank_trail = [*self.bank_trail[-(BANK_TRAIL - 1) :], (spot.x, spot.y)]
            if not moved:
                unseen: Optional[Bitboard] = (
                    self.camp_layout[0] & ~cambc.vision.visible_tiles() if self.camp_layout is not None else None
                )
                moved = self.break_through(stand.copy(), avoid=unseen)
            # No way there [01boss-battle: a monolith stands on the only tile next to the altar]: leave this altar
            # for a while and farm, rather than stand with the bag all game.
            self.bank_stuck = 0 if moved else self.bank_stuck + 1
            if self.bank_stuck >= BANK_STUCK_TURNS:
                self.bank_stuck = 0
                self.blocked_altars[(altar.x, altar.y)] = cambc.round_number() + BANK_RETRY_ROUNDS
                self.focused_altar = None
                return False
        else:
            self.bank_stuck = 0

        # There (possibly after this turn's step): start the tribute channel.
        if stand.is_set(me.position()):
            self.tribute(altar)

        return True

    def tribute(self, altar: Vec2) -> None:
        """Start the tribute at ``altar`` (we stand next to it).

        An enemy lock on the altar: the engine turns submit_gems into a basic attack on the lock, and five of them
        remove it. That needs our attack ("Altar is locked and champion cannot attack it" otherwise: a hit earlier
        this turn, or a ranged champion that walked). Like Mite: one hit a turn, a second with an attack reset,
        and the tribute itself straight after the hit that breaks the lock.
        """
        me: Champion = cambc.me()
        for _ in range(3):  # hit, reset and hit, then tribute if the lock broke
            locked: bool = cambc.vision.altar_lock_tiles(Team.ENEMY).is_set(altar)
            if locked and not me.can_attack() and not self.kit().reset():
                return
            try:
                me.submit_gems(altar)
            except cambc.Error:
                return  # e.g. stunned by a camp just now, or a lock we couldn't see
            if not locked:
                return

    @staticmethod
    def camp_threats(camp_tiles: Bitboard) -> list[tuple[Bitboard, float]]:
        """(tiles it can hit, strength) for each camp on ``camp_tiles``; clusters (strength 0) are left out."""
        threats: list[tuple[Bitboard, float]] = []
        for tile in camp_tiles.positions():
            reach, strength = UNKNOWN_CAMP_RANGE, float(farming.UNKNOWN_STRENGTH)
            with contextlib.suppress(cambc.Error):  # died or left sight this turn: assume the worst
                camp: Camp = cambc.vision.camp_at(tile)
                reach, strength = camp.attack_range(), camp.strength()
            if strength > 0:
                threats.append((tiles_around(tile, reach), strength))
        return threats

    def tribute_under_fire(self, me: Champion, free: Bitboard, threats: list[tuple[Bitboard, float]]) -> Optional[Vec2]:
        """The altar tile in ``free`` where the awake camps hurt least, if a whole tribute there leaves us above
        RECALL_HEALTH_FRACTION; else None. Worst case: every camp in reach hits us every turn (they hit the
        nearest champion, so one fighting them takes it instead)."""
        best: Optional[Vec2] = None
        least: float = float("inf")
        for tile in free.positions():
            hurt: float = sum(strength for tiles, strength in threats if tiles.is_set(tile))
            if hurt < least:
                best, least = tile, hurt
        if best is None:
            return None
        turns: int = max(1, -(-me.gem_count() // 10)) + distance(me.position(), best)
        damage: float = least * self.camp_damage_factor() * turns
        return best if me.health() - damage >= RECALL_HEALTH_FRACTION * me.max_health() else None

    def choose_altar(self) -> None:
        """Set ``self.focused_altar`` when it's time to bank (see deposit); clear it once the bag is empty."""
        me: Champion = cambc.me()
        gems: int = me.gem_count()

        # Bag is empty (tribute finished, or gems lost on death): leave the deposit state.
        if gems < 1:
            self.focused_altar = None
            return
        if self.focused_altar is not None:
            return  # already heading to one

        allowed: Bitboard = self.bank_altars()
        if allowed.is_empty():
            return
        if gems >= DEPOSIT_THRESHOLD:
            self.focused_altar = nearest_altar(allowed)
            return
        # The last rounds: a bag still carried at round 2,000 counts for nothing, so any bag goes home while the
        # trip still fits (twice the straight line, for the walls in between), and not when it no longer can.
        # [v6's tiebreak losses: 04wheel 912-924 with 23 gems carried, 03ultrastarvation 329-381 with 60.]
        left: int = LAST_ROUND - cambc.round_number()
        if left <= END_BANK_WATCH:
            position: Vec2 = me.position()
            away: int = min(distance(position, altar) for altar in allowed.positions())
            tribute: int = (gems + 9) // 10 + 1
            if away + tribute <= left <= 2 * away + tribute + END_BANK_SPARE:
                self.focused_altar = nearest_altar(allowed)
                return
        for threshold, reach in ((MID_BAG_THRESHOLD, MID_BAG_RANGE), (NEAR_ALTAR_THRESHOLD, NEAR_ALTAR_RANGE)):
            if gems >= threshold:
                close: Bitboard = allowed & tiles_around(me.position(), reach)
                if not close.is_empty():
                    self.focused_altar = nearest_altar(close)
                    return
        # Our camp is still respawning: bank now if there and back (as the crow flies) fits in the wait, rather
        # than stand next to it with the gems.
        if gems >= WAIT_BANK_GEMS and self.target is not None:
            wait: int = self.respawn_at.get(self.target, 0) - cambc.round_number()
            spare: int = (wait - WAIT_BANK_SLACK - (gems + 9) // 10) // 2  # tiles we can afford each way
            if spare > 0:
                close = allowed & tiles_around(me.position(), spare)
                if not close.is_empty():
                    self.focused_altar = nearest_altar(close)

    def bank_altars(self) -> Bitboard:
        """Altars we may bank at now: our home altars minus those we found walled off (deposit); if that leaves
        none, any other altar not walled off. May be empty. Never mutate the result."""
        now: int = cambc.round_number()
        walled: list[tuple[int, int]] = [spot for spot, until in self.blocked_altars.items() if until > now]
        if not walled:
            return self.home_altars()
        skip: Bitboard = cambc.Bitboard()
        for x, y in walled:
            skip.set(cambc.Vec2(x, y))
        allowed: Bitboard = self.home_altars() & ~skip
        return allowed if not allowed.is_empty() else game_map.altars() & ~skip

    def home_altars(self) -> Bitboard:
        """Altars we tribute at: the plan's home and backup altars, or every altar without a plan.

        Made once (the plan and the altars never change); never mutate the result.
        """
        if self.home_altar_board is None:
            plan: Optional[map_plan.MapPlan] = map_plan.load()
            if plan is None or plan.home_altar is None:
                self.home_altar_board = game_map.altars().copy()
            else:
                altars: Bitboard = cambc.Bitboard()
                for altar in (plan.home_altar, plan.backup_altar):
                    if altar is not None and game_map.is_in_bounds(altar):
                        altars.set(altar)
                self.home_altar_board = altars & game_map.altars()
        return self.home_altar_board
