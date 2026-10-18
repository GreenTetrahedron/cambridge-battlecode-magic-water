"""Champion decisions. main.py dispatches here after the draft.

Strategy (see team.py for the shared-memory layout):
* Champions move in groups of 3+: with six bodies C&I + Willow and Vendetta, Vesper,
  Tavi; otherwise one group. A group below 3 living members merges into the other.
  If fewer than 3 of us are alive, any enemy within 6 tiles makes us flee.
* The lowest-index living member of a group is its leader and writes the group plan
  (camp to farm / recall to shop / deposit) into shared memory; members follow it.
* Gold first: gold clusters and wolves (our half), gem clusters only to kill time,
  recall together once everyone can afford their emblem. Tavi buys in the field and
  keeps farming gold clusters alone (our half only) while the group shops.
  After every member has an emblem: elks, wolves, anything – including enemy side.
* Fights: focus the lowest-HP enemy (A). If A runs for 2 rounds and cannot be killed
  in 5, switch to the lowest-HP enemy still fighting (B); none -> keep chasing A.
  Reinforcements for a fleeing A, or being outnumbered, -> flee.
* Dash is spent freely to travel while no enemy champion is visible, and saved for
  fleeing / chasing / closing on a target once one is.
"""
from enum import Enum

import combat
import team
from team import (PLAN_NONE, PLAN_RECALL, PLAN_ALTAR_BASE, PLAN_CAMP_MAX,
                  BIT_READY, BIT_GEMS, BIT_EMBLEM1, ST_SPAWN,
                  WOLF, ELK, GEM_CLUSTER, GOLD_CLUSTER, TAVI, WILLOW, NAMES)

import cambc
from cambc import game_map

Team = cambc.Team

# Head to an altar once a group member carries at least this many gems.
_DEPOSIT_THRESHOLD = 40

# FLEEING ends only once no enemy champion is this close (and HP has recovered).
_FLEE_CLEAR_RANGE = 6
# With fewer than this many living champions we avoid every fight.
_MIN_GROUP = 3
# Followers stay within this distance of their leader.
_FOLLOW_RANGE = 3
# Leader waits at most this many turns for stragglers before moving on.
_LEADER_WAIT = 4
# Rounds the group waits at spawn for everyone to arrive during a shopping recall.
_RECALL_WAIT = 25
# Do not recall "because nothing is up" again within this many rounds of the last one.
_IDLE_RECALL_GAP = 40

# Fight rules.
_FLEEING_ROUNDS = 2          # A moved away this many rounds in a row -> A is fleeing
_KILL_WINDOW = 5             # ...then only keep chasing A if it dies within this many
_REINFORCE_RANGE = 6         # a new enemy this close to A = reinforcements
_SAFE_RANGE = 6              # one-turn enemy threat reach is 5 (walk+stun, area spells)

# Willow heals an ally missing at least this fraction of a heal (or under 75% HP).
_HEAL_MIN_FRACTION = 0.7

# Tribute decisions returned by Bot.tribute_decision().
_CHANNEL, _FIGHT, _FLEE = 'channel', 'fight', 'flee'
_RECHECK_HP_DROP = 0.85
_DECISION_FUEL = 1_200_000

_NAMES = NAMES
# Print a status line every N rounds (0 = off).
_DEBUG = 10


def tribute_turns(gems):
    # max(1, ceil(gems / 10)) owner turn ends; completes at the following turn start.
    return max(1, -(-gems // 10))


def enemy_nearby(radius):
    pos = cambc.me().position()
    return any(distance(pos, e.position()) <= radius for e in combat.visible_enemies())


def distance(a, b):
    # Chebyshev distance: max(|dx|, |dy|). Matches attack/move range in this game.
    return a.chebyshev_distance(b)


def tiles_around(position, radius):
    tiles = cambc.Bitboard()
    tiles.draw_chebyshev(position, radius)
    return tiles


def blocked_tiles():
    blocked = (game_map.walls() | game_map.holes() | game_map.altars()
               | game_map.spawn_region(Team.ENEMY) | cambc.vision.champion_tiles()
               | cambc.vision.camp_tiles() | cambc.vision.teleport_tiles())
    blocked.set(cambc.me().position(), False)
    return blocked


def dash_blocked_tiles():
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
    blocked = blocked_tiles()
    goals &= ~blocked | cambc.vision.camp_tiles()
    if goals.is_empty():
        return False
    if goals.count() == 1 and not blocked.is_set(goals.positions()[0]):
        return me.move_towards(goals.positions()[0])
    field = cambc.DistanceField()
    field.compute_to(blocked & ~goals, goals, tiles_around(origin, 0), cambc.Bitboard())
    reachable = blocked.reachable_tiles(origin, me.base_stats().base_move_speed)
    step = min([origin, *reachable.positions()], key=field.get)
    return step != origin and me.move_absolute(step)


def ready_dash():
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
    landing = ability.valid_tiles() & ~dash_blocked_tiles()
    landing.set(origin, False)
    if landing.is_empty():
        return False
    field = cambc.DistanceField()
    blocked = blocked_tiles()
    field.compute_to(blocked & ~goals, goals, tiles_around(origin, 0), cambc.Bitboard())
    here = field.get(origin)
    step = min(landing.positions(), key=lambda p: (field.get(p), distance(origin, p)))
    if field.get(step) >= here:
        return False
    try:
        return ability.use(step)
    except cambc.Error:
        return False


def travel(goals):
    """Walk toward goals; dash too, but only while no enemy champion is in sight
    (the dash is kept for fleeing / chasing once one is)."""
    if not combat.visible_enemies():
        dash_towards_closest(goals)
    return move_towards_closest(goals)


def attack_first_in_range(targets):
    me = cambc.me()
    if not targets or not me.can_attack():
        return False
    attack_tiles = me.attack_tiles()
    for target in targets:
        try:
            if target.is_visible() and attack_tiles.is_set(target.position()) and target.health() > 0:
                me.attack(target)
                return True
        except cambc.Error:
            continue
    return False


def at_ally_spawn():
    return game_map.spawn_region(Team.ALLY).is_set(cambc.me().position())


def altar_in_deposit_range():
    me = cambc.me().position()
    for altar in game_map.altars().positions():
        if distance(me, altar) <= cambc.constants.SUBMIT_GEMS_RANGE:
            return altar
    return None


_altar_approach_cache = None


def altar_approach_tiles():
    """Walkable tiles from which we can tribute (altars themselves are impassable)."""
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
    me = cambc.me()
    pos = me.position()
    for enemy in cambc.vision.champions(Team.ENEMY):
        try:
            if distance(pos, enemy.position()) <= enemy.attack_range():
                return True
        except cambc.Error:
            continue
    for camp in cambc.vision.camps():
        try:
            if camp.is_visible() and camp.health() > 0 and camp.is_awake() \
                    and distance(pos, camp.position()) <= camp.attack_range():
                return True
        except cambc.Error:
            continue
    return False


def can_safely_recall():
    me = cambc.me()
    if me.buffs().has_stun():
        return False
    return not threat_in_attack_range()


def visible_allies():
    """Living allied champions in vision, excluding ourselves."""
    me = int(cambc.me())
    out = []
    for ally in cambc.vision.champions(Team.ALLY):
        try:
            if int(ally) != me and ally.is_visible() and ally.health() > 0:
                out.append(ally)
        except cambc.Error:
            continue
    return out


def ally_body(ally):
    """Roster index of a visible ally, or None."""
    try:
        return team.roster().index(int(ally.champion_name()))
    except (ValueError, cambc.Error):
        return None


def hp_ratio(unit):
    return unit.health() / max(1.0, unit.max_health())


def camp_goal_tiles(group, radius, living=None):
    """Tiles within `radius` of the group's living camps (if any are in sight),
    otherwise of any of its spawn tiles."""
    goals = cambc.Bitboard()
    points = [c.position() for c in living] if living else group.spawn_tiles().positions()
    for p in points:
        goals |= tiles_around(p, radius)
    return goals


PlayingState = Enum('PlayingState', [
    ('TARGETTING', 1),    # follow the group plan
    ('DEPOSITING', 4),
    ('RECALLING', 5),
    ('FLEEING', 6),
])


class Bot:
    def __init__(self):
        self.state = PlayingState.TARGETTING
        self.altar_retreat = False    # FLEEING until no enemy is within _FLEE_CLEAR_RANGE
        self.tribute_cache = None
        self.camps = None             # team.CampMemory
        self.status = None            # shared status bytes read this turn
        self.slot = 0                 # our group's plan slot
        self.members = []             # roster indices of our group
        self.plan = PLAN_NONE
        self.leader_wait = 0
        self.recall_since = None      # round the group plan became RECALL (leader)
        self.last_idle_recall = -999
        self.tavi_solo = False
        self._elk_fallback = None
        # Fight memory.
        self.target_id = None
        self.enemy_track = {}         # id -> [last distance to us, rounds moving away, seen round]
        self.engaged_ids = set()      # enemies seen since this engagement started
        self.last_enemy_round = -999

    # ------------------------------------------------------------ recall / flee

    def recall(self):
        me = cambc.me()
        if at_ally_spawn() and not me.is_recalling():
            team.buy_items()
            self.state = PlayingState.TARGETTING
            return
        if me.is_recalling():
            return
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
        me = cambc.me()
        healthy = me.health() >= me.max_health() * 0.5
        still_chased = self.altar_retreat and enemy_nearby(_FLEE_CLEAR_RANGE)
        if at_ally_spawn() or (healthy and not still_chased):
            self.altar_retreat = False
            self.state = PlayingState.TARGETTING
            return
        if not healthy and can_safely_recall():
            self.state = PlayingState.RECALLING
            self.recall()
            return
        spawn = game_map.spawn_region(Team.ALLY)
        dash_towards_closest(spawn)
        move_towards_closest(spawn)

    def start_retreat(self):
        self.altar_retreat = True
        self.target_id = None
        self.state = PlayingState.FLEEING
        self.flee()

    # ------------------------------------------------------------ deposit

    def tribute_decision(self, channelling):
        """Channel, fight or flee at an altar (see combat.Battlefield)."""
        me = cambc.me()
        enemies = combat.visible_enemies()
        key = tuple(sorted(str(e.champion_name()) for e in enemies))
        hp = me.health()
        rnd = cambc.round_number()
        cached = self.tribute_cache
        if cached is not None and cached[3] != rnd - 1:
            cached = None
        if cached is not None and cached[0] == key and hp >= cached[1] * _RECHECK_HP_DROP:
            self.tribute_cache = (key, cached[1], cached[2], rnd)
            return cached[2]
        if cambc.fuel_remaining() < _DECISION_FUEL:
            return cached[2] if cached is not None else (_FLEE if enemies else _CHANNEL)

        field = combat.Battlefield()
        if not field.has_threats():
            self.tribute_cache = None
            return _CHANNEL
        turns = me.remaining_channel_time() if channelling else tribute_turns(me.gem_count())
        turns = max(1, turns)
        then_fight = field.channel(turns, 'fight')
        if then_fight.channel_ok and then_fight.won:
            decision = _CHANNEL
        else:
            then_flee = field.channel(turns, 'flee')
            fight_now = field.fight()
            if then_flee.channel_ok and then_flee.alive:
                decision = _CHANNEL
            elif fight_now.won:
                decision = _FIGHT
            elif field.flee().alive:
                decision = _FLEE
            elif then_fight.channel_ok:
                decision = _CHANNEL
            else:
                decision = _FLEE
        print(f'[deposit] r{rnd} {_NAMES[me.champion_name()]} hp={hp:.0f} '
              f'gems={me.gem_count()} turns={turns} -> {decision}', flush=True)
        self.tribute_cache = (key, hp, decision, rnd)
        return decision

    def deposit_goals(self):
        """Approach tiles of the group's chosen altar, else of any altar."""
        if team.is_deposit_plan(self.plan):
            altar = team.altars()[self.plan - PLAN_ALTAR_BASE]
            goals = tiles_around(altar, cambc.constants.SUBMIT_GEMS_RANGE) & altar_approach_tiles()
            if not goals.is_empty():
                return goals
        return altar_approach_tiles()

    def deposit(self):
        me = cambc.me()
        if me.is_submitting_gems():
            decision = self.tribute_decision(True)
            if decision == _CHANNEL:
                return
            me.cancel_submit_gems()
            if decision == _FIGHT:
                self.fight()
            else:
                self.start_retreat()
            return

        if me.gem_count() > 0:
            altar = altar_in_deposit_range()
            if altar is None:
                travel(self.deposit_goals())
                altar = altar_in_deposit_range()
                if altar is None:
                    return
            decision = self.tribute_decision(False)
            if decision == _FIGHT:
                self.fight()
                return
            if decision == _FLEE:
                self.start_retreat()
                return
            if cambc.vision.has_altar_lock(altar):
                lock = cambc.vision.altar_lock_at(altar)
                if lock.is_enemy() and me.can_attack() and me.attack_tiles().is_set(altar):
                    me.attack(lock)
                    return
            me.submit_gems(altar)
            return
        self.state = PlayingState.TARGETTING

    # ------------------------------------------------------------ fighting

    def _track_enemies(self, enemies, allies):
        """Per enemy: distance to the closest of us, and how many rounds in a row it
        has been moving away without being in reach of any of us (= fleeing)."""
        rnd = cambc.round_number()
        ours = [cambc.me().position()] + [a.position() for a in allies]
        if rnd - self.last_enemy_round > 3:
            self.engaged_ids = set()        # new engagement
            self.enemy_track = {}
            self.target_id = None
        self.last_enemy_round = rnd
        for e in enemies:
            eid = int(e)
            epos = e.position()
            d = min(distance(epos, p) for p in ours)
            reach = e.attack_range()
            track = self.enemy_track.get(eid)
            if track is None or rnd - track[2] > 2:
                self.enemy_track[eid] = [d, 0, rnd]
                continue
            attacking = d <= reach
            if d > track[0] and not attacking:
                track[1] += 1
            elif d < track[0] or attacking:
                track[1] = 0
            track[0], track[2] = d, rnd

    def _fleeing(self, enemy):
        track = self.enemy_track.get(int(enemy))
        return track is not None and track[1] >= _FLEEING_ROUNDS

    def _damage_in(self, unit, target, turns):
        """Rough damage `unit` deals to a target that keeps running for `turns`."""
        d = distance(unit.position(), target.position())
        reach = unit.attack_range()
        strength = unit.strength()
        dash_ready = reset_ready = False
        spell = 0.0
        try:
            for ability in unit.abilities():
                if not ability.is_ready():
                    continue
                if ability.is_dash():
                    dash_ready = True
                elif ability.is_attack_reset():
                    reset_ready = True
                elif ability.is_damage() and d <= 5:
                    spell = max(spell, ability.damage_amount(target))
        except (cambc.Error, ValueError, TypeError):
            pass
        if reach >= 3:
            # Ranged: cannot walk and attack in one turn; the gap grows 1 per turn.
            if d <= reach:
                free = min(turns, reach - d + 1)
                hits = free + (turns - free) // 2
            else:
                hits = max(0, turns - (d - reach)) // 2
            if dash_ready and d > reach:
                hits += 1
        else:
            # Melee: equal speed, so only the opening hit plus a dash catch-up.
            hits = (1 if d <= 1 else 0) + (1 if dash_ready and d <= 4 else 0)
        if reset_ready and hits:
            hits += 1
        return hits * strength + spell

    def _can_kill(self, target, allies, turns):
        hp = target.health()
        dmg = self._damage_in(cambc.me(), target, turns)
        for a in allies:
            if distance(a.position(), target.position()) <= 6:
                dmg += self._damage_in(a, target, turns)
        return dmg >= hp

    def choose_target(self, enemies, allies):
        """Returns the enemy to focus, or None to flee."""
        by_id = {int(e): e for e in enemies}
        target = by_id.get(self.target_id)
        if target is None:
            target = min(enemies, key=lambda e: e.health())
        if self._fleeing(target):
            tpos = target.position()
            # Reinforcements for A: an enemy that joined after the fight began, near A.
            for e in enemies:
                if int(e) not in self.engaged_ids and int(e) != int(target) \
                        and distance(e.position(), tpos) <= _REINFORCE_RANGE:
                    return None
            if not self._can_kill(target, allies, _KILL_WINDOW):
                fighting = [e for e in enemies if int(e) != int(target) and not self._fleeing(e)]
                if fighting:
                    target = min(fighting, key=lambda e: e.health())
        self.target_id = int(target)
        return target

    def engage(self):
        """Handle visible enemy champions. Returns True if the turn was used."""
        enemies = combat.visible_enemies()
        if not enemies:
            return False
        me = cambc.me()
        pos = me.position()
        allies = visible_allies()
        self._track_enemies(enemies, allies)
        closest = min(distance(pos, e.position()) for e in enemies)

        alive_total = sum(1 for b in self.status[:len(team.roster())] if not team.is_dead(b))
        fragile = alive_total < _MIN_GROUP
        if (fragile or self.tavi_solo) and closest <= _FLEE_CLEAR_RANGE:
            self.start_retreat()
            return True
        if fragile or self.tavi_solo:
            self.engaged_ids.update(int(e) for e in enemies)
            return False                   # far away: keep doing our thing
        # Outnumbered by what we can see: do not take the fight.
        if len(enemies) > len(allies) + 1 and closest <= _FLEE_CLEAR_RANGE:
            self.start_retreat()
            return True

        target = self.choose_target(enemies, allies)
        self.engaged_ids.update(int(e) for e in enemies)
        if target is None:
            print(f'[fight] r{cambc.round_number()} {_NAMES[me.champion_name()]} '
                  f'reinforcements -> flee', flush=True)
            self.start_retreat()
            return True
        if int(me.champion_name()) == WILLOW:
            self.willow_fight(enemies, allies)
        else:
            self.fight(target)
        return True

    def fight(self, target=None):
        """Spell, basic attack, dash/walk into range of the target."""
        me = cambc.me()
        enemies = combat.visible_enemies()
        if not enemies:
            return False
        if target is None:
            target = min(enemies, key=lambda e: e.health())
        cast = False
        if me.can_cast():
            for ability in me.abilities():
                if not ability.is_ready():
                    continue
                if not (ability.is_damage() or ability.is_cc() or ability.is_aoe_damage()):
                    continue
                try:
                    if ability.valid_tiles().is_set(target.position()) and ability.use(target):
                        cast = True
                        break
                except cambc.Error:
                    continue
        if attack_first_in_range([target]):
            return True
        if not target.is_visible():         # killed or knocked out of sight by our spell
            return cast
        goals = tiles_around(target.position(), me.attack_range())
        if not cast and distance(me.position(), target.position()) > me.attack_range():
            dash_towards_closest(goals)     # closing on a target is a valid dash use
        if move_towards_closest(goals):
            attack_first_in_range([target])
        elif not attack_first_in_range([target]):
            attack_first_in_range(enemies)
        return True

    # ------------------------------------------------------------ Willow

    def willow_heal(self):
        """Heal the lowest-HP ally in range if it is worth it. Walking-compatible."""
        me = cambc.me()
        if not me.can_cast():
            return False
        heal = next((a for a in me.abilities() if a.is_heal() and a.is_ready()), None)
        if heal is None:
            return False
        best, best_ratio = None, 2.0
        for ally in visible_allies():
            try:
                if distance(me.position(), ally.position()) > 4:
                    continue
                missing = ally.max_health() - ally.health()
                amount = heal.heal_amount(ally)
                ratio = hp_ratio(ally)
                if (missing >= amount * _HEAL_MIN_FRACTION or ratio < 0.75) and ratio < best_ratio:
                    best, best_ratio = ally, ratio
            except cambc.Error:
                continue
        if best is None:
            return False
        try:
            return heal.use(best)
        except cambc.Error:
            return False

    def willow_anchor(self, allies):
        """The ally Willow should stay closest to: the lowest-HP one in sight."""
        return min(allies, key=hp_ratio) if allies else None

    def willow_fight(self, enemies, allies):
        """Stay within 4 of the lowest-HP ally and >= 6 from every enemy; attack only
        when standing still is already safe."""
        me = cambc.me()
        pos = me.position()
        anchor = self.willow_anchor(allies)
        epos = [e.position() for e in enemies]

        def score(tile):
            danger = min(distance(tile, p) for p in epos)
            far = anchor is not None and distance(tile, anchor.position()) > 4
            return (far, -min(danger, _SAFE_RANGE),
                    distance(tile, anchor.position()) if anchor is not None else 0)

        if me.can_move():
            blocked = blocked_tiles()
            options = [pos, *blocked.reachable_tiles(pos, me.base_stats().base_move_speed).positions()]
            best = min(options, key=score)
            if best != pos and score(best) < score(pos):
                me.move_absolute(best)
                self.willow_heal()          # may now be in range after the step
                return
        # Not moving: safe enough to shoot the focus target (or whoever is in range).
        target = next((e for e in enemies if int(e) == self.target_id), None)
        attack_first_in_range([t for t in (target,) if t is not None] + enemies)

    # ------------------------------------------------------------ group plan

    def leader_plan(self, members):
        """Decide the group plan (run by the group's leader every turn)."""
        status = self.status
        alive = team.living(members, status)
        plan = team.read_plan(self.slot)
        rnd = cambc.round_number()
        bodies = team.roster()

        if any(status[i] & BIT_GEMS for i in alive):
            self.recall_since = None
            if team.is_deposit_plan(plan):
                return plan                 # keep the altar we already chose
            # The altar nearest to the leader, so the whole group meets there.
            pos = cambc.me().position()
            altars = team.altars()
            best = min(range(len(altars)), key=lambda i: distance(pos, altars[i]))
            return PLAN_ALTAR_BASE + best

        farming = not all(status[i] & BIT_EMBLEM1 for i in alive)
        shoppers = [i for i in alive if bodies[i] != TAVI]

        if plan == PLAN_RECALL and self.recall_since is not None:
            everyone_home = all((status[i] & 3) == ST_SPAWN for i in shoppers)
            if not everyone_home and rnd - self.recall_since < _RECALL_WAIT:
                return PLAN_RECALL
            self.recall_since = None
        elif shoppers and all(status[i] & BIT_READY for i in shoppers) \
                and not all((status[i] & 3) == ST_SPAWN for i in shoppers):
            self.recall_since = rnd
            return PLAN_RECALL

        # Keep the current camp while it is still worth going to.
        if 1 <= plan <= PLAN_CAMP_MAX:
            idx = plan - 1
            if idx < len(self.camps.groups) and self.camp_wanted(idx, farming) \
                    and (self.camps.available(idx) or self.camps.reward[idx]):
                return plan

        idx = self.pick_camp(farming)
        if idx is None:
            if rnd - self.last_idle_recall >= _IDLE_RECALL_GAP and not at_ally_spawn():
                # Everything is down: go home and spend what we have on shards.
                self.last_idle_recall = rnd
                self.recall_since = rnd
                return PLAN_RECALL
            idx = self.pick_camp(farming, soonest=True)
            if idx is None:
                return PLAN_NONE
        return idx + 1

    def elk_fallback(self):
        """True on maps with no gold cluster, wolf or gem cluster on our half
        (e.g. elkring): there the early game has to farm elks instead."""
        if self._elk_fallback is None:
            camps = self.camps
            self._elk_fallback = not any(
                camps.kinds[i] in (GOLD_CLUSTER, WOLF, GEM_CLUSTER)
                and team.on_our_half(camps.centres[i]) for i in range(len(camps.groups)))
        return self._elk_fallback

    def camp_wanted(self, idx, farming, tier=None):
        kind = self.camps.kinds[idx]
        if farming:
            if not team.on_our_half(self.camps.centres[idx]):
                return False
            if tier == 1:
                return kind in (GOLD_CLUSTER, WOLF)
            if tier == 2:
                return kind == GEM_CLUSTER
            if tier == 3:
                return kind == ELK and self.elk_fallback()
            return kind in (GOLD_CLUSTER, WOLF, GEM_CLUSTER) or (kind == ELK and self.elk_fallback())
        return kind in (ELK, WOLF, GOLD_CLUSTER, GEM_CLUSTER)

    def pick_camp(self, farming, soonest=False):
        pos = cambc.me().position()
        camps = self.camps
        rnd = cambc.round_number()
        tiers = (1, 2, 3) if farming else (None,)
        for tier in tiers:
            best, best_score = None, None
            for i in range(len(camps.groups)):
                if not self.camp_wanted(i, farming, tier):
                    continue
                up = camps.available(i) or camps.reward[i]
                if not soonest and not up:
                    continue
                g = camps.groups[i]
                d = distance(pos, camps.centres[i])
                if soonest:
                    score = max(d, camps.ready_at[i] - rnd)
                elif farming:
                    score = d
                else:
                    score = d - (g.gold_value() + g.gem_value()) / 10
                if best_score is None or score < best_score:
                    best, best_score = i, score
            if best is not None:
                return best
        return None

    def follow_plan(self, members):
        """Act on the group plan when nothing more urgent is happening."""
        me = cambc.me()
        plan = self.plan
        lead = team.leader(members, self.status)
        is_leader = lead == team.my_index()

        if plan == PLAN_RECALL:
            if at_ally_spawn():
                team.buy_items()
                return                     # stay: heal and wait for the group
            if team.is_tavi() and self.farming():
                self.tavi_solo = True
                self.tavi_farm()
                return
            self.state = PlayingState.RECALLING
            self.recall()
            return

        if team.is_deposit_plan(plan):
            altar = team.altars()[plan - PLAN_ALTAR_BASE]
            if me.gem_count() > 0:
                self.state = PlayingState.DEPOSITING
                self.deposit()
                return
            # Nothing to tribute ourselves: escort the group at the same altar.
            travel(tiles_around(altar, 2) & ~blocked_tiles())
            return

        if 1 <= plan <= PLAN_CAMP_MAX and plan - 1 < len(self.camps.groups):
            self.work_camp(plan - 1, members, is_leader, lead)
            return
        # No plan: stay with the leader.
        self.stay_with_leader(lead)

    def farming(self):
        return not all(self.status[i] & BIT_EMBLEM1 for i in team.living(self.members, self.status))

    def nearest_altar(self):
        pos = cambc.me().position()
        return min(game_map.altars().positions(), key=lambda a: distance(pos, a))

    def visible_member(self, index):
        bodies = team.roster()
        for ally in visible_allies():
            try:
                if int(ally.champion_name()) == bodies[index]:
                    return ally
            except cambc.Error:
                continue
        return None

    def stay_with_leader(self, lead):
        if lead == team.my_index():
            return False
        leader = self.visible_member(lead)
        if leader is None:
            return False
        if distance(cambc.me().position(), leader.position()) > _FOLLOW_RANGE:
            travel(tiles_around(leader.position(), 1))
            return True
        return False

    def group_gathered(self, members):
        """All living members visible within _FOLLOW_RANGE + 1 of us?"""
        pos = cambc.me().position()
        me = team.my_index()
        for i in team.living(members, self.status):
            if i == me:
                continue
            ally = self.visible_member(i)
            if ally is None or distance(pos, ally.position()) > _FOLLOW_RANGE + 1:
                return False
        return True

    def work_camp(self, idx, members, is_leader, lead):
        """Attack / capture camp group idx with the group."""
        me = cambc.me()
        group = self.camps.groups[idx]
        tiles = group.spawn_tiles()
        living = []
        for camp in cambc.vision.camps():
            try:
                if camp.is_visible() and camp.health() > 0 and int(camp.camp_group()) == int(group):
                    living.append(camp)
            except cambc.Error:
                continue

        if living:
            if int(me.champion_name()) == WILLOW and self.willow_keep_close():
                attack_first_in_range(living)
                return
            if attack_first_in_range(living):
                return
            travel(camp_goal_tiles(group, me.attack_range(), living))
            attack_first_in_range(living)
            return

        if self.camps.reward[idx] and not (tiles & cambc.vision.visible_tiles()).is_empty():
            self.capture(group, members)
            return

        # Travelling. Followers keep up with the leader; the leader waits for stragglers.
        if not is_leader and self.stay_with_leader(lead):
            return
        if is_leader and not self.group_gathered(members) and self.leader_wait < _LEADER_WAIT:
            self.leader_wait += 1
            return
        self.leader_wait = 0
        travel(camp_goal_tiles(group, me.attack_range()))

    def willow_keep_close(self):
        """Willow during camps: move toward the lowest-HP ally if more than 3 away."""
        anchor = self.willow_anchor(visible_allies())
        if anchor is None or hp_ratio(anchor) > 0.9:
            return False
        if distance(cambc.me().position(), anchor.position()) > 3:
            return move_towards_closest(tiles_around(anchor.position(), 2))
        return False

    def capture(self, group, members):
        """Stand on the camp's spawn tiles. On a single-tile camp only the member with
        the least gold stands on it (so the gold evens out); the rest wait next to it."""
        me = cambc.me()
        tiles = group.spawn_tiles()
        pos = me.position()
        if tiles.count() == 1:
            mine = (team.gold_bucket(self.status[team.my_index()]), team.my_index())
            for i in team.living(members, self.status):
                if i == team.my_index():
                    continue
                ally = self.visible_member(i)
                if ally is None or distance(ally.position(), tiles.positions()[0]) > 4:
                    continue
                if (team.gold_bucket(self.status[i]), i) < mine:
                    # Someone poorer takes it; stay close but off the tile.
                    if tiles.is_set(pos):
                        move_towards_closest(tiles_around(tiles.positions()[0], 2) & ~tiles)
                    elif distance(pos, tiles.positions()[0]) > 2:
                        move_towards_closest(tiles_around(tiles.positions()[0], 2) & ~tiles)
                    return
        if tiles.is_set(pos):
            return
        move_towards_closest(tiles.copy())

    # ------------------------------------------------------------ Tavi solo

    def tavi_farm(self):
        """Tavi alone while the group shops: gold clusters on our half, buying shards
        in the field. Nothing left up -> recall and rejoin the group."""
        me = cambc.me()
        pos = me.position()
        camps = self.camps
        best, best_d = None, None
        for i, kind in enumerate(camps.kinds):
            if kind != GOLD_CLUSTER or not team.on_our_half(camps.centres[i]):
                continue
            if not (camps.available(i) or camps.reward[i]):
                continue
            d = distance(pos, camps.centres[i])
            if best_d is None or d < best_d:
                best, best_d = i, d
        if best is None:
            self.tavi_solo = False
            if not at_ally_spawn():
                self.state = PlayingState.RECALLING
                self.recall()
            return
        group = camps.groups[best]
        living = [c for c in cambc.vision.camps()
                  if c.is_visible() and c.health() > 0 and int(c.camp_group()) == int(group)]
        if living:
            if not attack_first_in_range(living):
                travel(camp_goal_tiles(group, me.attack_range(), living))
            return
        if camps.reward[best] and not (group.spawn_tiles() & cambc.vision.visible_tiles()).is_empty():
            if not group.spawn_tiles().is_set(pos):
                move_towards_closest(group.spawn_tiles().copy())
            return
        travel(camp_goal_tiles(group, me.attack_range()))

    # ------------------------------------------------------------ turn

    def play_turn(self):
        me = cambc.me()
        if self.camps is None:
            self.camps = team.CampMemory()
        self.status = team.read_status()
        self.slot, self.members = team.my_group(self.status)
        self.plan = team.read_plan(self.slot)

        has_gems = me.is_alive() and (me.gem_count() > 0 if team.is_deposit_plan(self.plan)
                                      else me.gem_count() >= _DEPOSIT_THRESHOLD)
        team.write_status(has_gems)
        self.status = team.read_status()

        if not me.is_alive():
            team.buy_items()               # dead champions can still shop
            self.state = PlayingState.TARGETTING
            self.tavi_solo = False
            return
        self.camps.update()

        # Leader decides the group plan.
        if team.leader(self.members, self.status) == team.my_index():
            new_plan = self.leader_plan(self.members)
            team.write_plan(self.slot, new_plan)
            self.plan = new_plan

        if team.is_tavi() or at_ally_spawn():
            team.buy_items()
        if _DEBUG and cambc.round_number() % _DEBUG == 0:
            print(f'[dbg] r{cambc.round_number()} {_NAMES[me.champion_name()]} g{self.slot} '
                  f'plan={self.plan} st={self.state.name} pos={me.position()} '
                  f'hp={me.health():.0f} gold={me.gold_count()} gems={me.gem_count()} '
                  f'solo={self.tavi_solo} items={[i for i, c in enumerate(me.item_count()) if c]}',
                  flush=True)

        if me.is_teleporting():
            return
        if me.is_submitting_gems():
            self.state = PlayingState.DEPOSITING
            self.deposit()
            return
        if me.is_recalling() and self.state != PlayingState.RECALLING:
            return
        if int(me.champion_name()) == WILLOW:
            self.willow_heal()
        if self.state not in (PlayingState.RECALLING, PlayingState.FLEEING) \
                and not me.can_move() and not me.can_attack() and not me.can_cast():
            return

        # Low HP: recall if safe, otherwise flee toward spawn.
        at_altar_with_gems = me.gem_count() > 0 and altar_in_deposit_range() is not None
        if (self.state not in (PlayingState.RECALLING, PlayingState.FLEEING)
                and not at_altar_with_gems and not at_ally_spawn()
                and me.health() < me.max_health() * 0.35):
            self.state = PlayingState.RECALLING if can_safely_recall() else PlayingState.FLEEING

        if self.state == PlayingState.RECALLING:
            if self.plan != PLAN_RECALL and at_ally_spawn() and not me.is_recalling():
                self.state = PlayingState.TARGETTING
            else:
                self.recall()
                return
        if self.state == PlayingState.FLEEING:
            self.flee()
            if self.state == PlayingState.FLEEING or self.state == PlayingState.RECALLING:
                return

        # Beside an altar with gems: tribute (the deposit logic weighs any threat).
        if self.state != PlayingState.DEPOSITING and at_altar_with_gems:
            self.state = PlayingState.DEPOSITING
        if self.state == PlayingState.DEPOSITING:
            self.deposit()
            return

        if self.engage():
            return
        if self.tavi_solo:
            self.tavi_farm()
            return
        self.follow_plan(self.members)
