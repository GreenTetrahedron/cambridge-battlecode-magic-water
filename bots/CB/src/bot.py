"""Poke-war champion logic for Cassi & Issac, Stellar, Ren, Varg and Tavi.

Strategy:
* Ranged casters (Cassi, Stellar, Tavi) hold at ability range (4) from their target,
  stand still and cast nukes/stuns, then basic attack. They don't walk into melee range,
  and they back off when an enemy melee champion closes in.
* Stuns go out before damage (turn priority: Ren > Tavi > Cassi > Varg > Issac > Stellar)
  so the burst/AoE casters hit targets that can't move.
* Melee champions (Varg, Ren, Issac) act as bodyguards: they go after whatever threatens a
  visible allied caster first, otherwise the team's focus target.
* Everyone focuses the same kind of target: low effective HP, stunned, or Cassi/Issac
  (killing either one kills both).
* Outside fights: farm camps, capture, bank gems, shop (Tavi shops anywhere).
* Shared memory (8 bytes) broadcasts the last enemy sighting so healthy, idle allies nearby
  group up. A poke war only works if we have the numbers.
"""
import cambc
from cambc import game_map, vision

Team, Item, CT = cambc.Team, cambc.ItemType, cambc.ChampionType
Error = cambc.Error

RANGED_CASTERS = {CT.CASSI, CT.STELLAR, CT.TAVI}
LINKED = {CT.CASSI, CT.ISSAC}

# Higher acts first within our team: stunners, then burst, then AoE.
PRIORITY = {CT.REN: 60, CT.TAVI: 50, CT.CASSI: 45, CT.VARG: 35, CT.ISSAC: 30, CT.STELLAR: 20}

BUILD = {
    CT.CASSI: Item.POWER_SHARD_OF_FOCUS,
    CT.STELLAR: Item.POWER_SHARD_OF_FOCUS,
    CT.TAVI: Item.POWER_SHARD_OF_FOCUS,
    CT.REN: Item.POWER_SHARD_OF_FOCUS,
    CT.VARG: Item.DURABILITY_SHARD_OF_HEALTH,
    CT.ISSAC: Item.POWER_SHARD_OF_STRENGTH,
}

# Cassi dying also kills Issac, so she plays more carefully.
RETREAT_HP = {CT.CASSI: 0.5, CT.ISSAC: 0.45}
DEFAULT_RETREAT_HP = 0.35

POKE_RANGE = 4          # range of every damaging / stunning spell in this comp
RANGED_ENGAGE = 6       # ranged champions only start fighting enemies this close
MELEE_ENGAGE = 5
RALLY_RADIUS = 12
RALLY_MAX_AGE = 3


# ---------------------------------------------------------------- helpers

def dist(a, b):
    return a.chebyshev_distance(b)


def dist2(a, b):
    return (a - b).length_squared()


def tiles_around(position, radius):
    tiles = cambc.Bitboard()
    tiles.draw_chebyshev(position, radius)
    return tiles


def blocked_tiles():
    blocked = (game_map.walls() | game_map.holes() | game_map.altars()
               | game_map.spawn_region(Team.ENEMY) | vision.champion_tiles()
               | vision.camp_tiles() | vision.teleport_tiles())
    blocked.set(cambc.me().position(), False)
    return blocked


def safe(action, *args):
    """Run an engine action; a rejected action returns False instead of ending the turn."""
    try:
        result = action(*args)
        return True if result is None else bool(result)
    except (Error, ValueError, TypeError) as error:
        print(f"action {getattr(action, '__name__', action)} failed: {error}", flush=True)
        return False


def is_stunned(unit):
    try:
        return unit.buffs().has_stun()
    except Error:
        return False


def is_melee(champion):
    try:
        return champion.attack_range() <= 1
    except Error:
        return False


def move_towards_closest(goals):
    me = cambc.me()
    origin = me.position()
    if not me.can_move() or goals.is_set(origin):
        return False
    blocked = blocked_tiles()
    goals &= ~blocked | vision.camp_tiles()
    if goals.is_empty():
        return False
    if goals.count() == 1 and not blocked.is_set(goals.positions()[0]):
        return safe(me.move_towards, goals.positions()[0])
    field = cambc.DistanceField()
    field.compute_to(blocked & ~goals, goals, tiles_around(origin, 0), cambc.Bitboard())
    reachable = blocked.reachable_tiles(origin, me.base_stats().base_move_speed)
    step = min([origin, *reachable.positions()], key=field.get)
    return step != origin and safe(me.move_absolute, step)


def step_by_score(score):
    """Take the single move that minimises score(tile); stay put if nothing beats the current tile."""
    me = cambc.me()
    if not me.can_move():
        return False
    origin = me.position()
    blocked = blocked_tiles()
    options = blocked.reachable_tiles(origin, me.base_stats().base_move_speed).positions()
    current = score(origin)
    best, best_score = origin, current
    for tile in options:
        value = score(tile)
        if value < best_score:
            best, best_score = tile, value
    return best != origin and safe(me.move_absolute, best)


def spawn_anchor():
    return game_map.spawn_region(Team.ALLY).positions()[0]


# ------------------------------------------------------- target selection

def target_score(me, enemy):
    """Lower is better: low HP, stunned, linked Cassi/Issac, and close."""
    score = enemy.health()
    if enemy.champion_name() in LINKED:
        score *= 0.7
    if is_stunned(enemy):
        score *= 0.8
    return score + dist(me.position(), enemy.position()) * 40


def pick_focus(me, enemies):
    return min(enemies, key=lambda e: target_score(me, e)) if enemies else None


def pick_bodyguard_target(me, enemies, allies):
    """Melee: punish whoever is diving one of our casters, else the normal focus target."""
    casters = [a for a in allies if a.champion_name() in RANGED_CASTERS]
    best, best_d = None, 99
    for enemy in enemies:
        for caster in casters:
            d = dist(enemy.position(), caster.position())
            if d <= 3 and d < best_d:
                best, best_d = enemy, d
    return best or pick_focus(me, enemies)


def in_cast_range(me, info, unit):
    return dist(me.position(), unit.position()) <= getattr(info, "range", 0)


# --------------------------------------------------------------- abilities

def ready_abilities(me):
    result = []
    for ability in me.abilities():
        try:
            info = ability.info()
            if info is not None and ability.is_ready():
                result.append((ability, info))
        except Error:
            continue
    return result


def cast_self(ability):
    """Self-cast spells (attack reset, shield): try untargeted first, then on ourselves."""
    try:
        if ability.use(None):
            return True
    except Error:
        pass
    return safe(ability.use, cambc.me())


def best_aoe_centre(me, info, units):
    """Ground tile in range hitting the most units; centred on units so at least one is hit."""
    radius2 = getattr(info, "radius", 1.0) ** 2
    best, best_hits = None, 0
    for unit in units:
        centre = unit.position()
        if dist(me.position(), centre) > info.range:
            continue
        hits = sum(1 for other in units if dist2(centre, other.position()) <= radius2 + 1e-9)
        if hits > best_hits:
            best, best_hits = centre, hits
    return best, best_hits


def cast_offensive(me, targets, focus, allow_exclusive, against_camps=False):
    """One cast per turn: stun first, then single-target damage (kills first), then AoE."""
    if not me.can_cast() or not targets:
        return False
    ready = [(a, i) for a, i in ready_abilities(me)
             if allow_exclusive or not i.exclusive_with_movement]
    if against_camps:
        ready = [(a, i) for a, i in ready if a.can_target_camps() or a.can_target_ground()]
    else:
        ready = [(a, i) for a, i in ready if a.can_target_enemies() or a.can_target_ground()]

    def in_range(info):
        return [t for t in targets if in_cast_range(me, info, t)]

    # 1. Crowd control on someone not already stunned (focus target preferred).
    for ability, info in ready:
        if not ability.is_cc() or ability.can_target_ground():
            continue
        if against_camps and getattr(info, "modifier", 0) <= 0:
            continue  # pure stun (Cassi) is wasted on camps; save it for champions
        options = [t for t in in_range(info) if not is_stunned(t)]
        if not options:
            continue
        target = focus if focus in options else min(options, key=lambda t: t.health())
        if safe(ability.use, target):
            return True

    # 2. Single-target damage: secure a kill if possible, else hit the focus target.
    for ability, info in ready:
        if not ability.is_damage():
            continue
        options = in_range(info)
        if not options:
            continue
        kills = []
        if not against_camps:
            for t in options:
                try:
                    if ability.damage_amount(t) >= t.health():
                        kills.append(t)
                except Error:
                    pass
        if kills:
            target = min(kills, key=lambda t: t.health())
        elif focus in options:
            target = focus
        else:
            target = min(options, key=lambda t: t.health())
        if safe(ability.use, target):
            return True

    # 3. Area damage (Stellar): best cluster.
    for ability, info in ready:
        if not ability.is_aoe_damage():
            continue
        centre, hits = best_aoe_centre(me, info, targets)
        if centre is not None and hits >= 1 and safe(ability.use, centre):
            return True
    return False


def cast_shield_if_threatened(me, enemies):
    if not me.can_cast():
        return False
    near = any(dist(me.position(), e.position()) <= 3 for e in enemies)
    if not near:
        return False
    for ability, _info in ready_abilities(me):
        if ability.is_shield():
            return cast_self(ability)
    return False


def attack_reset_and_hit(me, target):
    """After a basic attack: reset it and swing again if the target is still in range."""
    if not me.can_cast() or target is None:
        return False
    for ability, _info in ready_abilities(me):
        if ability.is_attack_reset():
            try:
                if not target.is_visible() or target.health() <= 0:
                    return False
            except Error:
                return False
            if cast_self(ability):
                basic_attack(me, [target], target)
                return True
    return False


def dash_to(me, goal_tiles):
    """Dash (Ren / Issac) to the best free tile in dash range from goal_tiles (ordered by preference)."""
    if not me.can_cast():
        return False
    for ability, info in ready_abilities(me):
        if not ability.is_dash():
            continue
        free = ability.valid_tiles() & ~blocked_tiles()
        for tile in goal_tiles:
            if game_map.is_in_bounds(tile) and free.is_set(tile) and tile != me.position():
                if safe(ability.use, tile):
                    return True
    return False


def basic_attack(me, targets, focus):
    if not me.can_attack():
        return None
    in_range = []
    attack_tiles = me.attack_tiles()
    for t in targets:
        try:
            if t.is_visible() and t.health() > 0 and attack_tiles.is_set(t.position()):
                in_range.append(t)
        except Error:
            continue
    if not in_range:
        return None
    strength = me.strength()
    kills = [t for t in in_range if t.health() <= strength]
    if kills:
        target = min(kills, key=lambda t: t.health())
    elif focus in in_range:
        target = focus
    else:
        target = min(in_range, key=lambda t: t.health())
    return target if safe(me.attack, target) else None


# -------------------------------------------------------------- the bot

class Bot:
    def __init__(self):
        self.kind = None
        self.priority_set = False
        self.respawn_memo = {}

    # --- shared memory: last enemy sighting -------------------------------
    @staticmethod
    def broadcast_enemy(position, count):
        data = bytes([position.x & 0xFF, position.y & 0xFF,
                      cambc.round_number() & 0xFF, (cambc.round_number() >> 8) & 0xFF,
                      min(count, 255)])
        safe(cambc.shared_memory.write, 0, data)

    @staticmethod
    def read_rally():
        data = bytearray(5)
        try:
            cambc.shared_memory.read(0, data)
        except Error:
            return None
        if data[4] == 0:
            return None
        age = (cambc.round_number() - (data[2] | data[3] << 8)) & 0xFFFF
        if age > RALLY_MAX_AGE:
            return None
        return cambc.Vec2(data[0], data[1])

    # --- shopping ----------------------------------------------------------
    def buy_items(self, me):
        item = BUILD.get(self.kind, Item.POWER_SHARD_OF_FOCUS)
        count = me.gold_count() // item.cost()
        if count and me.can_buy(item, count):
            safe(me.buy, item, count)

    # --- main turn ---------------------------------------------------------
    def play_turn(self):
        me = cambc.me()
        if self.kind is None:
            self.kind = me.champion_name()
        if not self.priority_set:
            safe(me.set_priority, PRIORITY.get(self.kind, 10))
            self.priority_set = True

        # Dead champions and Tavi can shop away from spawn; can_buy checks legality.
        self.buy_items(me)

        if (not me.is_alive() or me.is_recalling() or me.is_submitting_gems() or me.is_teleporting()
                or (not me.can_move() and not me.can_attack() and not me.can_cast())):
            return

        pos = me.position()
        enemies = [e for e in vision.champions(Team.ENEMY) if e.health() > 0]
        allies = [a for a in vision.champions(Team.ALLY) if a != me]
        if enemies:
            closest = min(enemies, key=lambda e: dist(pos, e.position()))
            self.broadcast_enemy(closest.position(), len(enemies))

        at_spawn = game_map.spawn_region(Team.ALLY).is_set(pos)
        hp_ratio = me.health() / me.max_health()
        low = hp_ratio < RETREAT_HP.get(self.kind, DEFAULT_RETREAT_HP)
        nearest_enemy = min((dist(pos, e.position()) for e in enemies), default=99)

        # 1. Low HP: recall if nobody can interrupt it, otherwise kite away first.
        if low and not at_spawn:
            if nearest_enemy > 6:
                safe(me.recall)
                return
            self.retreat(me, enemies)
            return

        # 2. Fight if enemies are close enough.
        engage = RANGED_ENGAGE if self.kind in RANGED_CASTERS else MELEE_ENGAGE
        if enemies and nearest_enemy <= engage:
            if self.kind in RANGED_CASTERS or not is_melee(me):
                self.ranged_fight(me, enemies)
            else:
                self.melee_fight(me, enemies, allies)
            return

        # 3. Heal up on spawn before leaving.
        if at_spawn and hp_ratio < 0.9 and not enemies:
            return

        # 4. Bank gems.
        if me.gem_count() > 0:
            self.bank_gems(me)
            return

        # 5. Go shopping when rich (Tavi shops in the field instead).
        if (not at_spawn and self.kind != CT.TAVI and me.gold_count() >= 300
                and not enemies and nearest_enemy > 8):
            safe(me.recall)
            return

        # 6. Join a nearby fight a teammate reported.
        rally = self.read_rally()
        if rally is not None and hp_ratio >= 0.6 and dist(pos, rally) <= RALLY_RADIUS:
            keep = POKE_RANGE if self.kind in RANGED_CASTERS else 1
            if dist(pos, rally) > keep:
                if step_by_score(lambda t: abs(dist(t, rally) - keep)):
                    return

        # 7. Farm.
        self.farm(me)

    # --- fighting ----------------------------------------------------------
    def ranged_fight(self, me, enemies):
        """Hold at range, cast, attack. Only walk when there's nothing to shoot or melee is too close."""
        focus = pick_focus(me, enemies)
        pos = me.position()
        melee_close = [e for e in enemies if is_melee(e) and dist(pos, e.position()) <= 1]

        # Cassi's stun is walking-compatible: stun the diver, then step away.
        if melee_close:
            cast_offensive(me, melee_close, melee_close[0], allow_exclusive=False)
            if self.kite(me, enemies, focus):
                return

        cast_offensive(me, enemies, focus, allow_exclusive=True)
        hit = basic_attack(me, enemies, focus)
        if hit is not None:
            attack_reset_and_hit(me, hit)   # Tavi: reset and fire again
            return
        if me.can_move():
            self.kite(me, enemies, focus)

    def kite(self, me, enemies, focus):
        """Step towards poke range of the focus target while staying out of melee reach."""
        ready_spell = any(i.exclusive_with_movement or getattr(i, "range", 0) >= POKE_RANGE
                          for _a, i in ready_abilities(me))
        desired = POKE_RANGE if ready_spell else me.attack_range()
        target_pos = focus.position() if focus is not None else None

        def score(tile):
            s = 0.0
            if target_pos is not None:
                s += abs(dist(tile, target_pos) - desired) * 10
            for e in enemies:
                d = dist(tile, e.position())
                if is_melee(e):
                    if d <= 1:
                        s += 100
                    elif d == 2:
                        s += 35
                elif d < 3:
                    s += 5
            return s

        return step_by_score(score)

    def melee_fight(self, me, enemies, allies):
        target = pick_bodyguard_target(me, enemies, allies)
        if target is None:
            return
        cast_shield_if_threatened(me, enemies)   # Varg
        d = dist(me.position(), target.position())

        if d <= 1:
            hit = basic_attack(me, enemies, target)
            if not cast_offensive(me, enemies, target, allow_exclusive=True) and hit is not None:
                attack_reset_and_hit(me, hit)
            return

        # Out of reach: Ren stuns from range so casters can land their burst.
        if d > 2 and not is_stunned(target):
            if cast_offensive(me, [target], target, allow_exclusive=True):
                return

        # Close the gap: dash beside the target, else walk.
        tp = target.position()
        adjacent = sorted((tp + cambc.Vec2(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                           if dx or dy), key=lambda t: dist(me.position(), t))
        if not dash_to(me, adjacent):
            step_by_score(lambda t: dist(t, tp) * 10 + (0 if dist(t, tp) else 50))

        hit = basic_attack(me, enemies, target)
        if hit is not None:
            attack_reset_and_hit(me, hit)
        else:
            cast_offensive(me, enemies, target, allow_exclusive=False)

    def retreat(self, me, enemies):
        pos = me.position()
        # Walking-compatible stun (Cassi) on the closest chaser before running.
        chasers = sorted(enemies, key=lambda e: dist(pos, e.position()))
        if chasers:
            cast_offensive(me, chasers[:1], chasers[0], allow_exclusive=False)
        home = spawn_anchor()

        def score(tile):
            nearest = min((dist(tile, e.position()) for e in enemies), default=10)
            return -min(nearest, 6) * 10 + dist(tile, home)

        # Dash (Issac / Ren) away if possible, else walk.
        options = sorted((pos + cambc.Vec2(dx, dy) for dx in range(-2, 3) for dy in range(-2, 3)
                          if dx or dy), key=score)
        if not dash_to(me, options[:6]):
            step_by_score(score)

    # --- economy -----------------------------------------------------------
    def bank_gems(self, me):
        goals = cambc.Bitboard()
        for altar in game_map.altars().positions():
            if vision.has_altar_lock(altar):
                continue
            if dist(me.position(), altar) <= cambc.constants.SUBMIT_GEMS_RANGE:
                safe(me.submit_gems, altar)
                return
            goals |= tiles_around(altar, cambc.constants.SUBMIT_GEMS_RANGE)
        move_towards_closest(goals)

    def farm(self, me):
        camps = [c for c in vision.camps() if c.health() > 0]
        if camps:
            focus = min(camps, key=lambda c: c.health())
            # No enemy champions around, so spells can go into camps.
            cast_offensive(me, camps, focus, allow_exclusive=True, against_camps=True)
            hit = basic_attack(me, camps, focus)
            if hit is not None:
                attack_reset_and_hit(me, hit)
                return

        goals = cambc.Bitboard()
        visible = vision.visible_tiles()
        now = cambc.round_number()
        for i, group in enumerate(game_map.camp_groups()):
            tiles = group.spawn_tiles()

            if not (tiles & visible).is_empty():
                state = group.state()
                # If camp is respawning, record or update it in the store
                if isinstance(state, game_map.CampGroupRespawning):
                    self.respawn_memo[i] = now + state.timer
                # If camp is not respawning, ensure to update the store
                else:
                    self.respawn_memo.pop(i, None)

            # If the camp is not respawning or has not been seen yet
            if self.respawn_memo.get(i, 0) <= now:
                goals |= tiles

        if move_towards_closest(goals):
            camps = [c for c in vision.camps() if c.health() > 0]
            if camps:
                focus = min(camps, key=lambda c: c.health())
                if basic_attack(me, camps, focus) is None:
                    cast_offensive(me, camps, focus, allow_exclusive=False, against_camps=True)
