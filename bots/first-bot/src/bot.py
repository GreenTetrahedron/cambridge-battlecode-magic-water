"""Champion decisions. main.py dispatches here after the draft.

cambc is the game SDK: `cambc.me()` is this champion, `game_map` is static terrain,
and `cambc.vision` is what this champion can currently see (vision is not shared).
Bitboards are tile masks — use | & ~ to combine them, .is_set / .set to query tiles.

Camp rewards are not loose floor loot: after a group dies, stand on a spawn tile while
the group is CampGroupRewardAvailable (5 rounds) to claim gold/gems into your bag.
"""
from enum import Enum

from randomness import below

import cambc
from cambc import game_map

# Team.ALLY / Team.ENEMY are relative to this bot. ItemType names shop items.
# Vec2 is a map coordinate; the eight compass constants are unit steps (north = +y).
Team, Item, Vec2 = cambc.Team, cambc.ItemType, cambc.Vec2

DIRECTIONS = (
    Vec2.NORTH, Vec2.NORTH_EAST, Vec2.EAST, Vec2.SOUTH_EAST,
    Vec2.SOUTH, Vec2.SOUTH_WEST, Vec2.WEST, Vec2.NORTH_WEST,
)

# Shared memory (8 bytes): each non-zero byte is a claimed camp-group handle (+1).
# Up to MAX_CLAIMANTS allies may reserve the same group (two per camp).
_CLAIM_BYTES = 8
_MAX_CLAIMANTS = 2

# Head to an altar once we carry at least this many gems (10 gems = 1 tribute tick).
_DEPOSIT_THRESHOLD = 10


def distance(a, b):
    # Chebyshev distance: max(|dx|, |dy|). Matches attack/move range in this game.
    return a.chebyshev_distance(b)


def tiles_around(position, radius):
    # Bitboard of every tile within Chebyshev radius of position (inclusive).
    tiles = cambc.Bitboard()
    tiles.draw_chebyshev(position, radius)
    return tiles


def blocked_tiles():
    # Tiles pathfinding must not step on: impassable terrain, enemy spawn, and
    # currently visible occupants. Clear our own tile so we are never self-blocked.
    blocked = (game_map.walls() | game_map.holes() | game_map.altars()
               | game_map.spawn_region(Team.ENEMY) | cambc.vision.champion_tiles()
               | cambc.vision.camp_tiles() | cambc.vision.teleport_tiles())
    blocked.set(cambc.me().position(), False)
    return blocked


def dash_blocked_tiles():
    # Dashes may cross holes; still cannot land on walls, altars, enemy spawn, or units.
    blocked = (game_map.walls() | game_map.altars()
               | game_map.spawn_region(Team.ENEMY) | cambc.vision.champion_tiles()
               | cambc.vision.camp_tiles() | cambc.vision.teleport_tiles())
    blocked.set(cambc.me().position(), False)
    return blocked


def move_towards_closest(goals):
    """Take one legal step toward the nearest tile in `goals` (a Bitboard)."""
    me = cambc.me()
    origin = me.position()
    if not me.can_move() or goals.is_set(origin):
        return False

    # Allow goals that sit on camp tiles (we path next to them to attack).
    blocked = blocked_tiles()
    goals &= ~blocked | cambc.vision.camp_tiles()
    if goals.is_empty():
        return False
    # Single free goal: SDK shortcut picks the best adjacent step.
    if goals.count() == 1 and not blocked.is_set(goals.positions()[0]):
        return me.move_towards(goals.positions()[0])

    # DistanceField BFS from goals through free tiles; then pick the neighbour
    # with the smallest distance (one step closer to a goal).
    field = cambc.DistanceField()
    field.compute_to(blocked & ~goals, goals, tiles_around(origin, 0), cambc.Bitboard())

    reachable = blocked.reachable_tiles(origin, me.base_stats().base_move_speed)
    step = min([origin, *reachable.positions()], key=field.get)
    return step != origin and me.move_absolute(step)


def ready_dash():
    """Return a ready dash ability, or None if this champion has none available."""
    me = cambc.me()
    if not me.can_cast():
        return None
    for ability in me.abilities():
        if ability.is_dash() and ability.is_ready():
            return ability
    return None


def dash_towards_closest(goals):
    """Dash up to 2 tiles toward `goals` if a dash ability is ready."""
    ability = ready_dash()
    if ability is None or goals.is_empty():
        return False

    origin = cambc.me().position()
    if goals.is_set(origin):
        return False

    # Landing tiles: in dash range, not occupied / impassable for a dash.
    landing = ability.valid_tiles() & ~dash_blocked_tiles()
    landing.set(origin, False)
    if landing.is_empty():
        return False

    field = cambc.DistanceField()
    blocked = blocked_tiles()
    field.compute_to(blocked & ~goals, goals, tiles_around(origin, 0), cambc.Bitboard())
    here = field.get(origin)
    # Prefer the landing tile that most reduces distance to the goal set.
    step = min(landing.positions(), key=lambda p: (field.get(p), distance(origin, p)))
    if field.get(step) >= here:
        return False
    return ability.use(step)


def attack_first_in_range(targets):
    """Basic-attack the first living, visible target under our attack mask."""
    me = cambc.me()
    if not targets or not me.can_attack():
        return False
    # attack_tiles() already accounts for melee (1) vs ranged (3) Chebyshev range.
    attack_tiles = me.attack_tiles()
    for target in targets:
        if target.is_visible() and attack_tiles.is_set(target.position()) and target.health() > 0:
            me.attack(target)
            return True
    return False


def at_ally_spawn():
    # Standing on our spawn region: can shop, and heal if we remain until turn end.
    return game_map.spawn_region(Team.ALLY).is_set(cambc.me().position())


def group_claim_byte(group):
    # 0 means empty in shared memory, so store handle+1 (wraps if handle is large).
    return (int(group) % 255) + 1


def read_claims():
    data = bytearray(_CLAIM_BYTES)
    cambc.shared_memory.read(0, data)
    return data


def claim_count(want, data=None):
    data = read_claims() if data is None else data
    return sum(1 for b in data if b == want)


def claim_group(bot, group):
    """Reserve this camp group; up to _MAX_CLAIMANTS allies may share one group."""
    want = group_claim_byte(group)
    data = read_claims()
    # Already ours.
    if bot.claim_slot is not None and data[bot.claim_slot] == want:
        bot.claimed_group = group
        return True
    # Group is full (two claimants already).
    if claim_count(want, data) >= _MAX_CLAIMANTS:
        return False
    # Reuse our slot, or take the first empty one.
    slot = bot.claim_slot
    if slot is None or data[slot] not in (0, want):
        slot = next((i for i, b in enumerate(data) if b == 0), None)
    if slot is None:
        return False
    cambc.shared_memory[slot] = want
    bot.claim_slot = slot
    bot.claimed_group = group
    return True


def release_claim(bot):
    if bot.claim_slot is not None:
        cambc.shared_memory[bot.claim_slot] = 0
        bot.claim_slot = None
    bot.claimed_group = None


def allies_engaging_count(camp):
    """How many other visible allies are already in attack range of this camp."""
    me = cambc.me()
    pos = camp.position()
    count = 0
    for ally in cambc.vision.champions(Team.ALLY):
        if int(ally) == int(me):
            continue
        if distance(ally.position(), pos) <= ally.attack_range():
            count += 1
    return count


def ally_on_tiles(tiles):
    """True if a visible ally (not us) already stands on any tile in the mask."""
    me = cambc.me()
    for ally in cambc.vision.champions(Team.ALLY):
        if int(ally) == int(me):
            continue
        if tiles.is_set(ally.position()):
            return True
    return False


def camp_already_taken(bot, camp):
    """Camp has _MAX_CLAIMANTS already (shared claims and/or visible allies)."""
    group = camp.camp_group()
    want = group_claim_byte(group)
    data = read_claims()
    claims = claim_count(want, data)
    # Our existing claim does not count against us joining/staying.
    if bot.claim_slot is not None and data[bot.claim_slot] == want:
        return False
    if claims >= _MAX_CLAIMANTS:
        return True
    return allies_engaging_count(camp) >= _MAX_CLAIMANTS


def free_visible_camps(bot):
    """Living camps in vision that still have a free claimant slot."""
    camps = []
    for camp in cambc.vision.camps():
        # Guard each query: a tile can leave vision between listing and reading.
        if not camp.is_visible() or camp.health() <= 0:
            continue
        if camp_already_taken(bot, camp):
            continue
        camps.append(camp)
    return camps


def nearest_free_camp(bot):
    camps = free_visible_camps(bot)
    if not camps:
        return None
    me = cambc.me().position()
    return min(camps, key=lambda camp: distance(me, camp.position()))


def camp_goals(bot):
    """Bitboard of camp spawn tiles we still want to visit.

    Camp spawn positions are fixed on the map (`game_map.camp_groups()`). Drop a
    group only when we can see it and it is mid-respawn — unseen camps stay goals.
    """
    if bot.camp_layout is None:
        spawns = cambc.Bitboard()
        groups = [(group, group.spawn_tiles()) for group in game_map.camp_groups()]
        for _, tiles in groups:
            spawns |= tiles
        bot.camp_layout = spawns, groups
    spawns, groups = bot.camp_layout
    goals = spawns.copy()
    visible = cambc.vision.visible_tiles()
    for group, tiles in groups:
        if not (tiles & visible).is_empty() and isinstance(group.state(), game_map.CampGroupRespawning):
            goals &= ~tiles
    return goals


def nearest_camp_goals(bot):
    """Prefer a free live camp in vision; otherwise fall back to cached spawn tiles."""
    camp = nearest_free_camp(bot)
    if camp is not None:
        goals = cambc.Bitboard()
        goals.set(camp.position(), True)
        return goals
    # Still path toward any living visible camp we already claimed.
    camps = [c for c in cambc.vision.camps() if c.health() > 0]
    if camps and bot.claimed_group is not None:
        ours = [c for c in camps if int(c.camp_group()) == int(bot.claimed_group)]
        if ours:
            me = cambc.me().position()
            nearest = min(ours, key=lambda c: distance(me, c.position()))
            goals = cambc.Bitboard()
            goals.set(nearest.position(), True)
            return goals
    return camp_goals(bot)


def visible_reward_groups(bot):
    """Camp groups in vision whose monsters are dead and rewards are still on the tiles.

    Requires at least one original spawn tile in vision to call group.state().
    Skip groups another visible ally is already standing on (extra bodies do not
    speed capture; they only split the payout).
    """
    groups = []
    visible = cambc.vision.visible_tiles()
    for group in game_map.camp_groups():
        tiles = group.spawn_tiles()
        if (tiles & visible).is_empty():
            continue
        try:
            state = group.state()
        except cambc.Error:
            continue
        if not isinstance(state, game_map.CampGroupRewardAvailable):
            continue
        if ally_on_tiles(tiles):
            continue
        groups.append(group)
    return groups


def nearest_reward_goals(bot):
    groups = visible_reward_groups(bot)
    if not groups:
        return None
    me = cambc.me().position()
    group = min(groups, key=lambda g: min(distance(me, p) for p in g.spawn_tiles().positions()))
    return group, group.spawn_tiles()


def altar_in_deposit_range():
    """Altar tile we can start tributing at this turn, or None."""
    me = cambc.me().position()
    for altar in game_map.altars().positions(): # going through all alters wastes a lot of computation power so change that
        if distance(me, altar) <= cambc.constants.SUBMIT_GEMS_RANGE:
            return altar
    return None


_altar_approach_cache = None


def altar_approach_tiles():
    """Walkable tiles from which we can tribute (altars themselves are impassable).

    Pathing straight at `game_map.altars()` fails: move_towards_closest strips
    blocked tiles (altars included) from the goal set, leaving nothing to walk to.
    """
    global _altar_approach_cache
    if _altar_approach_cache is None:
        tiles = cambc.Bitboard()
        for altar in game_map.altars().positions():
            tiles |= tiles_around(altar, cambc.constants.SUBMIT_GEMS_RANGE)
        tiles &= ~(game_map.walls() | game_map.holes() | game_map.altars()
                   | game_map.spawn_region(Team.ENEMY))
        _altar_approach_cache = tiles
    return _altar_approach_cache.copy()


def threat_in_attack_range():
    """True if a visible enemy champion or awake camp can hit us this round."""
    me = cambc.me()
    pos = me.position()
    for enemy in cambc.vision.champions(Team.ENEMY):
        if distance(pos, enemy.position()) <= enemy.attack_range():
            return True
    for camp in cambc.vision.camps():
        if not camp.is_visible() or camp.health() <= 0:
            continue
        try:
            awake = camp.is_awake()
        except cambc.Error:
            continue
        if awake and distance(pos, camp.position()) <= camp.attack_range():
            return True
    return False


def can_safely_recall():
    """Recall is cancelled by damage/stun — only start it when the channel can finish."""
    me = cambc.me()
    if me.buffs().has_stun():
        return False
    if threat_in_attack_range():
        return False
    return True


# Finite state machine for this champion. Bot.state persists across turns.
PlayingState = Enum('PlayingState', [
    ('SEARCHING', 1),
    ('RECALLING', 2),
    ('ATTACKING', 3),
    ('TARGETTING', 4),
    ('CAPTURING', 5),
    ('DEPOSITING', 6),
    ('FLEEING', 7),
])

# States where we are free to peel off onto a newly spotted unclaimed camp.
_FREE_STATES = (PlayingState.SEARCHING, PlayingState.TARGETTING)


class Bot:
    def __init__(self):
        # Instance fields survive between play_turn calls (one Bot per champion).
        self.chosen_stat = None       # 0/1/2 → strength / focus / health shards
        self.camp_layout = None       # cached (all spawn tiles, [(group, tiles), ...])
        self.explored = cambc.Bitboard()  # union of tiles we have ever seen
        self.map_tile_count = None    # width * height, for the 50% explore check
        self.state = PlayingState.SEARCHING
        self.claim_slot = None        # index into the 8-byte shared claim table
        self.claimed_group = None     # CampGroup we reserved, if any

    def buy_items(self):
        # Shopping only works on ally spawn (or while dead). Buy as many as gold allows.
        me = cambc.me()
        item = (Item.POWER_SHARD_OF_STRENGTH, Item.POWER_SHARD_OF_FOCUS,
                Item.POWER_SHARD_OF_HEALTH)[self.chosen_stat]
        count = me.gold_count() // item.cost()
        if count and me.can_buy(item, count):
            me.buy(item, count)

    def mark_explored(self):
        # Vision is personal: only tiles this champion (plus its ward) can see.
        self.explored |= cambc.vision.visible_tiles()
        if self.map_tile_count is None:
            self.map_tile_count = game_map.width() * game_map.height()

    def try_opportunistic_camp(self):
        """If free and a living camp still has a free slot, claim it and attack."""
        if self.state not in _FREE_STATES:
            return False
        # Prefer collecting an unclaimed reward sitting in vision over starting a new fight.
        if nearest_reward_goals(self) is not None:
            self.state = PlayingState.CAPTURING
            self.capture()
            return True
        camp = nearest_free_camp(self)
        if camp is None:
            return False
        if not claim_group(self, camp.camp_group()):
            return False
        self.state = PlayingState.ATTACKING
        self.attack()
        return True

    def recall(self):
        """RECALLING: channel home; after landing on spawn, switch to SEARCHING."""
        me = cambc.me()
        # Recall completes at turn start. Remaining on spawn until turn end heals fully.
        if at_ally_spawn() and not me.is_recalling():
            self.buy_items()
            release_claim(self)
            self.state = PlayingState.SEARCHING
            return

        if me.is_recalling():
            return

        # Channel interrupted or unsafe — fall back to fleeing toward spawn.
        if not can_safely_recall():
            self.state = PlayingState.FLEEING
            self.flee()
            return

        try:
            me.recall()
        except cambc.Error:
            self.state = PlayingState.FLEEING
            self.flee()

    def flee(self):
        """FLEEING: low HP and cannot recall — break contact toward ally spawn."""
        me = cambc.me()
        if me.health() >= me.max_health() * 0.5 or at_ally_spawn():
            self.state = PlayingState.SEARCHING
            return

        # If the coast cleared, try recalling instead of walking the whole way.
        if can_safely_recall():
            self.state = PlayingState.RECALLING
            self.recall()
            return

        spawn = game_map.spawn_region(Team.ALLY)
        # Dash then walk toward spawn; both may succeed on the same turn for melee kits.
        dash_towards_closest(spawn)
        move_towards_closest(spawn)

    def deposit(self):
        """DEPOSITING: tribute gems when in range; only then fight altar contestants."""
        me = cambc.me()

        # Still carrying gems: start/keep tributing before any combat.
        if me.gem_count() > 0:
            altar = altar_in_deposit_range()
            if altar is None:
                # Not next to an altar yet — walk (and dash) toward the nearest one.
                goals = altar_approach_tiles()
                dash_towards_closest(goals)
                move_towards_closest(goals)
                altar = altar_in_deposit_range()
                if altar is None:
                    return
                # Arrived this turn: fall through and start tributing immediately.
            # Enemy altar locks block tribute; clear them if we can hit them.
            if cambc.vision.has_altar_lock(altar):
                lock = cambc.vision.altar_lock_at(altar)
                if lock.is_enemy() and me.can_attack() and me.attack_tiles().is_set(altar):
                    me.attack(lock)
                    return
            me.submit_gems(altar)
            return

        # Bag empty: deposit finished this channel. Contest enemies at the altar next.
        if attack_first_in_range(cambc.vision.champions(Team.ENEMY)):
            return
        self.state = PlayingState.SEARCHING

    def search(self):
        """SEARCHING: explore unseen ground until half the map is known."""
        self.mark_explored()
        if self.try_opportunistic_camp():
            return

        if self.explored.count() >= self.map_tile_count * 0.5:
            self.state = PlayingState.TARGETTING
            self.targetting()
            return

        origin = cambc.me().position()
        # Walkable = not walls/holes/altars. Unexplored = walkable tiles never seen.
        walkable = ~(game_map.walls() | game_map.holes() | game_map.altars())
        unexplored = (~self.explored) & walkable
        if unexplored.is_empty():
            self.state = PlayingState.TARGETTING
            self.targetting()
            return

        # Score each of the 8 directions by how many unseen tiles lie along that ray.
        best_dir = None
        best_score = -1
        for direction in DIRECTIONS:
            score = 0
            for step in range(1, 9):
                tile = origin + direction * step
                if not game_map.is_in_bounds(tile):
                    break
                if unexplored.is_set(tile):
                    score += 1
            if score > best_score:
                best_score = score
                best_dir = direction

        goals = cambc.Bitboard()
        if best_dir is not None and best_score > 0:
            for step in range(1, 9):
                tile = origin + best_dir * step
                if not game_map.is_in_bounds(tile):
                    break
                if unexplored.is_set(tile):
                    goals.set(tile, True)
        if goals.is_empty():
            goals = unexplored

        # Champions with a dash (Issac, Vendetta, Ren, Vesper, …) cover ground faster.
        dash_towards_closest(goals)
        move_towards_closest(goals)
        self.mark_explored()
        self.try_opportunistic_camp()

    def targetting(self):
        """TARGETTING: path to a free camp; attack once in range → ATTACKING."""
        self.mark_explored()
        if self.try_opportunistic_camp():
            return

        camp = nearest_free_camp(self)
        if camp is not None:
            claim_group(self, camp.camp_group())

        # Attack immediately if already in range, else step closer then try again.
        if (attack_first_in_range(cambc.vision.camps())
                or move_towards_closest(nearest_camp_goals(self))
                and attack_first_in_range(cambc.vision.camps())):
            self.state = PlayingState.ATTACKING
            return

    def attack(self):
        """ATTACKING: keep hitting our camp; capture rewards when the group dies."""
        self.mark_explored()
        living = [c for c in cambc.vision.camps() if c.health() > 0]
        # Prefer our claimed group if those monsters are still up.
        if self.claimed_group is not None:
            ours = [c for c in living if int(c.camp_group()) == int(self.claimed_group)]
            if ours and attack_first_in_range(ours):
                return
        if attack_first_in_range(living):
            return

        # Group cleared: stand on spawn tiles to collect gold/gems (capture channel).
        if nearest_reward_goals(self) is not None:
            self.state = PlayingState.CAPTURING
            self.capture()
            return

        if move_towards_closest(nearest_camp_goals(self)):
            attack_first_in_range(cambc.vision.camps())
        else:
            release_claim(self)
            self.state = PlayingState.TARGETTING

    def capture(self):
        """CAPTURING: stand on a defeated camp's spawn tile until the reward pays out."""
        self.mark_explored()
        found = nearest_reward_goals(self)
        if found is None:
            # Reward already taken (or out of vision) — resume roaming.
            release_claim(self)
            self.state = PlayingState.SEARCHING
            return

        group, tiles = found
        claim_group(self, group)
        me = cambc.me()
        # Already on a spawn tile: stay put so the 5-round capture timer keeps ticking.
        if tiles.is_set(me.position()):
            return
        move_towards_closest(tiles)

    def play_turn(self):
        """Called once per champion turn. Dispatch on Bot.state (FSM)."""
        if self.chosen_stat is None:
            self.chosen_stat = below(3)  # deterministic RNG in [0, 3)

        me = cambc.me()
        # Skip acting while dead or mid-channel (except our own recall / deposit states).
        if not me.is_alive() or me.is_teleporting():
            return
        if me.is_submitting_gems():
            # Leave the tribute channel alone; enemies wait until it finishes.
            self.state = PlayingState.DEPOSITING
            return
        if me.is_recalling() and self.state != PlayingState.RECALLING:
            return
        if self.state not in (PlayingState.RECALLING, PlayingState.FLEEING) \
                and not me.can_move() and not me.can_attack() and not me.can_cast():
            return

        self.mark_explored()

        # Low HP: recall if safe, otherwise flee toward spawn.
        if (self.state not in (PlayingState.RECALLING, PlayingState.FLEEING)
                and not at_ally_spawn()
                and me.health() < me.max_health() * 0.35):
            release_claim(self)
            if can_safely_recall():
                self.state = PlayingState.RECALLING
            else:
                self.state = PlayingState.FLEEING

        # Deposit gems: always when already beside an altar, and go looking for one
        # once we have a worthwhile haul and are not busy fighting/capturing.
        if self.state not in (PlayingState.RECALLING, PlayingState.FLEEING, PlayingState.DEPOSITING):
            gems = me.gem_count()
            near_altar = gems > 0 and altar_in_deposit_range() is not None
            worth_trip = gems >= _DEPOSIT_THRESHOLD and self.state in _FREE_STATES
            if near_altar or worth_trip:
                release_claim(self)
                self.state = PlayingState.DEPOSITING

        if at_ally_spawn() and self.state not in (PlayingState.RECALLING, PlayingState.FLEEING):
            self.buy_items()

        # Free champions peel onto camps that still have a free claimant slot.
        if self.state in _FREE_STATES and self.try_opportunistic_camp():
            return

        match self.state:
            case PlayingState.RECALLING:
                self.recall()
            case PlayingState.FLEEING:
                self.flee()
            case PlayingState.DEPOSITING:
                self.deposit()
            case PlayingState.ATTACKING:
                self.attack()
            case PlayingState.TARGETTING:
                self.targetting()
            case PlayingState.CAPTURING:
                self.capture()
            case _:
                self.search()
