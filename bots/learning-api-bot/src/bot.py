"""Champion decisions. main.py dispatches here after the draft."""
import struct
from randomness import below

import cambc
from cambc import game_map

Team, Item = cambc.Team, cambc.ItemType


def distance(a, b):
    return a.chebyshev_distance(b)


def tiles_around(position, radius):
    tiles = cambc.Bitboard()
    tiles.draw_chebyshev(position, radius)
    return tiles


def blocked_tiles():
    # Combine terrain and visible occupants using native bitboard operations.
    blocked = (game_map.walls() | game_map.holes() | game_map.altars()
               | game_map.spawn_region(Team.ENEMY) | cambc.vision.champion_tiles()
               | cambc.vision.camp_tiles() | cambc.vision.teleport_tiles())
    blocked.set(cambc.me().position(), False)
    return blocked


def move_towards_closest(goals):
    me = cambc.me()
    origin = me.position()

    # If cannot move or already on a target tile
    if not me.can_move() or goals.is_set(origin):
        return False

    # Only free goals or occupied camp tiles can seed the field.
    blocked = blocked_tiles()
    goals &= ~blocked | cambc.vision.camp_tiles()
    if goals.is_empty():
        return False
    if goals.count() == 1 and not blocked.is_set(goals.positions()[0]):
        return me.move_towards(goals.positions()[0])

    # Expand from the goals until our current tile is reached.
    field = cambc.DistanceField()
    field.compute_to(blocked & ~goals, goals, tiles_around(origin, 0), cambc.Bitboard())

    # Choose a reachable step with a smaller distance to the goal.
    reachable = blocked.reachable_tiles(origin, me.base_stats().base_move_speed)
    step = min([origin, *reachable.positions()], key=field.get)
    return step != origin and me.move_absolute(step)


def attack_first_in_range(targets):
    # Compute the attack mask once, rather than once per visible target.
    me = cambc.me()
    if not targets or not me.can_attack():
        return False
    attack_tiles = me.attack_tiles()

    # Target weakest opponent first, make actual priority later
    targets.sort(key=lambda x: x.health())

    for target in targets:
        if target.is_visible() and attack_tiles.is_set(target.position()) and target.health() > 0:
            me.attack(target)
            return True

    return False


class Bot:
    def __init__(self):
        # Per-champion state survives between turns. Pick one stat and keep buying it.
        self.chosen_stat = None
        self.camp_layout = None
        self.respawn_at = {}

    def buy_items(self):
        # Spend only on power shards of the randomly chosen stat.
        me = cambc.me()
        item = (Item.POWER_SHARD_OF_STRENGTH, Item.POWER_SHARD_OF_FOCUS,
                Item.POWER_SHARD_OF_HEALTH)[self.chosen_stat]
        count = me.gold_count() // item.cost()
        if count and me.can_buy(item, count):
            me.buy(item, count)

    def play_turn(self):
        me = cambc.me()

        self.farm_camps(self)


    def farm_camps(self):
        # Attack a camp already in range, otherwise move toward the nearest camp tiles.
        if attack_first_in_range(cambc.vision.camps()):
            return

        # Spawn locations never change. Cache their union, then remove only groups
        # we can currently see respawning. Keep unseen camps as exploration goals.
        if self.camp_layout is None:
            spawns = cambc.Bitboard()
            # Find camp groups - Camps are grouped into sections, hence why theyre clustered in the map
            groups = [(group, group.spawn_tiles()) for group in game_map.camp_groups()]

            # Mark each camp's position in spawns bitboard
            for _, tiles in groups:
                spawns |= tiles

            # Store in camp_layout
            self.camp_layout = spawns, groups

        spawns, groups = self.camp_layout
        goals = spawns
        visible = cambc.vision.visible_tiles()

        now = cambc.round_number()
        for i, (group, tiles) in enumerate(groups):
            if not (tiles & visible).is_empty():
                state = group.state()
                if isinstance(state, game_map.CampGroupRespawning):
                    self.respawn_at[i] = now + state.timer
                else:
                    self.respawn_at.pop(i, None)
            if self.respawn_at.get(i, 0) > now:
                goals &= ~tiles

        # Fresh vision after movement may reveal a camp already in range.
        if move_towards_closest(goals):
            attack_first_in_range(cambc.vision.camps())
