"""Fight prediction: "can I beat this thing?"

Builds a lightweight snapshot of every visible champion (who it is, HP, shield,
strength, focus, reach, abilities and cooldowns, passive) and estimates the fight
in closed form (no turn-by-turn loop: Python is far too fuel-hungry for that). Matchup advantages are not a hand-written table; they come
out of the real mechanics being simulated:

* ranged vs melee   – a ranged unit already in reach keeps hitting while a melee
                      unit has to walk in; a ranged unit cannot walk *and* attack.
* stuns             – a stunned unit skips its next turn (and a stun breaks our
                      tribute channel). Marcella is immune.
* Ren               – every hit on Ren reflects 0.2 x Focus back at the attacker.
* Varg / shields    – shields absorb damage before HP.
* dashes            – close (or open) the gap by 2 extra tiles once per cooldown.

Three plans are evaluated for *us* (the champion doing the thinking):
  fight  – trade blows right now,
  channel– stand still for N turns (tribute), then fight or flee,
  flee   – walk/dash directly away while enemies chase.

The model is deliberately pessimistic: enemies act first each round, every enemy
focuses us, unreadable enemy cooldowns are assumed ready and enemy damage is
scaled by THREAT_SCALE to cover items/emblems we cannot see.
"""
import cambc
from cambc import constants

Team = cambc.Team

# Multiplier on enemy damage for unseen items / emblems / bad luck.
THREAT_SCALE = 1.15
# Rounds simulated for a straight fight, and how long a retreat must survive.
FIGHT_HORIZON = 15
FLEE_HORIZON = 6
# Allies farther than this from us are ignored (they will not join in time).
ALLY_JOIN_RANGE = 6

_SIDE_ME, _SIDE_ALLY, _SIDE_ENEMY = 0, 1, 2


def _cooldown(ability):
    """Remaining cooldown, or 0 (assume ready) when the engine will not tell us."""
    try:
        return ability.cooldown()
    except (cambc.Error, ValueError):
        return 0


class Fighter:
    """Mutable snapshot of one champion used inside the simulation.

    `dist` meaning depends on side: for enemies it is the distance to *us*;
    for allies it is the distance to the nearest enemy. Our own distance to an
    enemy is read from that enemy's `dist`.
    """

    __slots__ = ('side', 'kind', 'hp', 'max_hp', 'shield', 'stunned', 'was_stunned',
                 'strength', 'reach', 'melee', 'stun_immune', 'retaliate', 'spells',
                 'reset_cd', 'dash_cd', 'shield_gain', 'shield_cd', 'max_cd', 'dist',
                 'mobile', 'is_camp')

    def __init__(self, champion, side, dist, scale=1.0):
        self.side = side
        self.mobile = True
        self.is_camp = False
        self.kind = champion.champion_name()
        self.hp = champion.health()
        self.max_hp = champion.max_health()
        buffs = champion.buffs()
        self.shield = buffs.get(cambc.BuffShield).value if buffs.has_shield() else 0.0
        self.stunned = buffs.has_stun()
        self.was_stunned = False
        self.strength = champion.strength() * scale
        focus = champion.focus()
        self.reach = champion.attack_range()
        self.melee = self.reach <= 1
        passive = champion.passive()
        self.stun_immune = passive == cambc.PassiveType.STUN_IMMUNITY
        self.retaliate = 0.0
        if passive == cambc.PassiveType.RETALIATION:
            self.retaliate = focus * constants.passive_abilities.REN_RETALIATION_FOCUS_RATIO
        # Damage spells: [damage, stuns, cast_range, cooldown_left, max_cooldown]
        self.spells = []
        self.reset_cd = self.dash_cd = self.shield_cd = None
        self.shield_gain = 0.0
        self.max_cd = 8
        for ability in champion.abilities():
            info = ability.info()
            if info is None:
                continue
            cd = _cooldown(ability)
            self.max_cd = info.max_cooldown
            if isinstance(info, (cambc.AbilityDamage, cambc.AbilityAoeDamage, cambc.AbilityCc)):
                stuns = isinstance(info, cambc.AbilityCc) or getattr(info, 'duration', 0) > 0
                self.spells.append([info.modifier * focus * scale, stuns, info.range, cd,
                                    info.max_cooldown])
            elif isinstance(info, cambc.AbilityAttackReset):
                self.reset_cd = cd
            elif isinstance(info, cambc.AbilityDash):
                self.dash_cd = cd
            elif isinstance(info, cambc.AbilityShield):
                self.shield_gain = info.modifier * focus
                self.shield_cd = cd
        self.dist = dist

    @classmethod
    def from_camp(cls, camp, dist, scale=1.0):
        """An awake camp monster: stationary, basic attacks only, never 'beaten'."""
        self = cls.__new__(cls)
        self.side, self.kind = _SIDE_ENEMY, None
        self.mobile, self.is_camp = False, True
        self.hp = camp.health()
        self.max_hp = camp.max_health()
        self.shield = 0.0
        self.stunned = self.was_stunned = False
        self.strength = camp.strength() * scale
        self.reach = camp.attack_range()
        self.melee = self.reach <= 1
        self.stun_immune = False
        self.retaliate = 0.0
        self.spells = []
        self.reset_cd = self.dash_cd = self.shield_cd = None
        self.shield_gain = 0.0
        self.max_cd = 8
        self.dist = dist
        return self

    def clone(self):
        """Cheap copy for a fresh simulation (no engine calls)."""
        other = Fighter.__new__(Fighter)
        for name in Fighter.__slots__:
            setattr(other, name, getattr(self, name))
        other.spells = [spell[:] for spell in self.spells]
        return other

    def alive(self):
        return self.hp > 0

    def tick(self):
        """Turn-end cooldown countdown."""
        for spell in self.spells:
            if spell[3] > 0:
                spell[3] -= 1
        if self.reset_cd:
            self.reset_cd -= 1
        if self.dash_cd:
            self.dash_cd -= 1
        if self.shield_cd:
            self.shield_cd -= 1


class Outcome:
    """Result of one simulated plan."""

    __slots__ = ('won', 'alive', 'hp_left', 'channel_ok', 'hp_after_channel', 'turns')

    def __init__(self):
        self.won = False              # every enemy dead and we are alive
        self.alive = True             # we are alive at the end of the horizon
        self.hp_left = 0.0
        self.channel_ok = False       # channel finished (alive, never stunned)
        self.hp_after_channel = 0.0
        self.turns = 0

    def __repr__(self):
        return (f'Outcome(won={self.won}, alive={self.alive}, hp={self.hp_left:.0f}, '
                f'channel_ok={self.channel_ok}, hp_after_channel={self.hp_after_channel:.0f})')


_NEVER = 10 ** 6


def _first_hit(e, gap):
    """Turn index (0 = this round) of the enemy's first basic attack on a still target."""
    if gap <= e.reach:
        return 0
    if not e.mobile:
        return _NEVER
    walk = gap - e.reach
    if e.dash_cd == 0 and walk >= 3:
        walk -= 2
    # Melee walks and swings in the same turn; ranged must stop first.
    return walk - 1 if e.melee else walk


def _casts(spell, gap, window):
    """(casts, first_turn) of one spell within `window` turns at distance `gap`."""
    first = max(spell[3], gap - spell[2], 0)
    if first >= window:
        return 0, _NEVER
    return 1 + (window - 1 - first) // spell[4], first


def _pressure(e, gap, window):
    """Damage `e` deals to a stationary target in `window` turns, and first stun turn."""
    if window <= 0 or e.stunned and window <= 1:
        return 0.0, _NEVER
    hit = _first_hit(e, gap)
    dmg = e.strength * max(0, window - hit)
    stun = _NEVER
    for spell in e.spells:
        n, first = _casts(spell, gap, window)
        if n:
            dmg += n * spell[0]
            if spell[1] and first < stun:
                stun = first
    return dmg, stun


def _rate(f):
    """Long-run damage per turn of a fighter (basic + spells averaged over cooldown)."""
    r = f.strength
    if f.reset_cd is not None:
        r += f.strength / f.max_cd
    for spell in f.spells:
        r += spell[0] / spell[4]
    return r


def _burst(f, gap):
    """Damage from spells that are ready and in range right now."""
    return sum(s[0] for s in f.spells if s[3] == 0 and s[2] >= gap)


def _incoming(me, foes, window, closed=0):
    """Total damage on a stationary `me` over `window` turns; also the first stun turn."""
    total, stun = 0.0, _NEVER
    for e in foes:
        dmg, st = _pressure(e, max(0, e.dist - closed), window)
        total += dmg
        if st < stun:
            stun = st
    if me.stun_immune:
        stun = _NEVER
    return total, stun


def _flee_damage(me, foes, closed):
    """Damage taken while walking/dashing away for FLEE_HORIZON turns."""
    my_dash = 2 if me.dash_cd == 0 else 0
    total = 0.0
    for e in foes:
        gap = max(0, e.dist - closed)
        # Parting shot: anything already in reach gets one swing / spell.
        if gap <= e.reach:
            total += e.strength
        total += _burst(e, gap)
        if not e.mobile:
            continue
        # Same walk speed: the gap only changes through dashes.
        chase = gap + 1 + my_dash - (2 if e.dash_cd == 0 else 0)
        if chase <= e.reach and e.melee:
            total += e.strength * (FLEE_HORIZON - 1)
        elif chase <= e.reach:
            total += e.strength * (FLEE_HORIZON - 1) / 2  # ranged must alternate walk/shoot
    return total


def _fight(me, allies, foes, closed, horizon):
    """Kill enemy champions weakest-first. Returns (won, damage_taken, turns)."""
    champs = sorted((e for e in foes if not e.is_camp), key=lambda e: e.hp + e.shield)
    camps = [e for e in foes if e.is_camp]
    gaps = [max(0, e.dist - closed) for e in champs]
    nearest = min(gaps) if gaps else 0
    rate = _rate(me) + sum(_rate(a) for a in allies)
    burst = _burst(me, nearest + me.reach) + sum(_burst(a, a.dist) for a in allies)
    if rate <= 0:
        return False, _NEVER, horizon
    t = max(0, nearest - me.reach)
    if not me.melee and t:
        t += 1
    taken = 0.0
    hits_per_turn = 1 + (1 / me.max_cd if me.reset_cd is not None else 0)
    for e, gap in zip(champs, gaps):
        need = max(0.0, e.hp + e.shield - burst)
        burst = max(0.0, burst - e.hp - e.shield)
        start = t
        t += -(-need // rate)                       # ceil
        dmg, stun = _pressure(e, gap, t + 1)        # +1: enemies swing before our killing blow lands
        if stun < t:
            t += 1                                  # we lose a turn to the stun
        taken += dmg + e.retaliate * (t - start) * hits_per_turn
    for c in camps:
        taken += _pressure(c, c.dist, max(t, 1))[0]
    taken -= me.shield + me.shield_gain * (1 + t // me.max_cd if me.shield_cd == 0 else t // me.max_cd)
    return t <= horizon, max(0.0, taken), t


def simulate(me, allies, enemies, channel_turns=0, then='fight', horizon=FIGHT_HORIZON):
    """Closed-form estimate of a plan (cheap: O(enemies), no turn loop).

    channel_turns: turns we stand still channelling first; any stun breaks it.
    then: 'fight' or 'flee' once the channel is over.
    """
    out = Outcome()
    hp = me.hp
    closed = 0
    if channel_turns > 0:
        dmg, stun = _incoming(me, enemies, channel_turns)
        dmg = max(0.0, dmg - me.shield)
        hp -= dmg
        out.channel_ok = hp > 0 and stun >= channel_turns
        out.hp_after_channel = max(hp, 0.0)
        closed = channel_turns                      # enemies walked in while we stood
        if hp <= 0:
            out.alive, out.turns = False, channel_turns
            return out
    else:
        out.channel_ok = True
        out.hp_after_channel = hp
    if then == 'flee':
        hp -= _flee_damage(me, enemies, closed)
        out.turns = channel_turns + FLEE_HORIZON
    elif then == 'fight':
        won, taken, turns = _fight(me, allies, enemies, closed, horizon - channel_turns)
        hp -= taken
        out.won = won and hp > 0
        out.turns = channel_turns + turns
    out.alive = hp > 0
    out.hp_left = max(hp, 0.0)
    return out


def _snapshot(champions, side, dist_fn, scale=1.0):
    fighters = []
    for champion in champions:
        try:
            if not champion.is_visible() or champion.health() <= 0:
                continue
            fighters.append(Fighter(champion, side, dist_fn(champion), scale))
        except cambc.Error:
            continue  # left vision mid-read
    return fighters


def threatening_camps(pos):
    """Awake camp monsters that can already hit `pos` (camps do not chase)."""
    out = []
    for camp in cambc.vision.camps():
        try:
            if (camp.is_visible() and camp.health() > 0 and camp.is_awake()
                    and camp.position().chebyshev_distance(pos) <= camp.attack_range()):
                out.append(camp)
        except cambc.Error:
            continue
    return out


def visible_enemies():
    out = []
    for enemy in cambc.vision.champions(Team.ENEMY):
        try:
            if enemy.is_visible() and enemy.health() > 0:
                out.append(enemy)
        except cambc.Error:
            continue
    return out


class Battlefield:
    """Snapshot of the local fight around us; build once per turn, simulate many times."""

    def __init__(self, enemies=None):
        me = cambc.me()
        pos = me.position()
        enemies = visible_enemies() if enemies is None else enemies
        self.enemy_units = enemies
        self.camps = threatening_camps(pos)
        self._enemy_args = enemies, pos
        self._me = me
        self._snapshot = None
        self._allies = []
        if enemies:
            enemy_pos = [e.position() for e in enemies]
            for ally in cambc.vision.champions(Team.ALLY):
                if int(ally) == int(me):
                    continue
                try:
                    if ally.position().chebyshev_distance(pos) > ALLY_JOIN_RANGE:
                        continue
                    if ally.is_recalling() or ally.is_submitting_gems():
                        continue
                except cambc.Error:
                    continue
                self._allies.append(ally)
            self._ally_dist = lambda a: min(a.position().chebyshev_distance(p) for p in enemy_pos)

    def has_threats(self):
        return bool(self.enemy_units or self.camps)

    def _fresh(self):
        # Read the engine once (expensive), then hand each simulation cheap clones.
        if self._snapshot is None:
            self._snapshot = self._read()
        me, friends, foes = self._snapshot
        return me.clone(), [f.clone() for f in friends], [f.clone() for f in foes]

    def _read(self):
        me = Fighter(self._me, _SIDE_ME, 0)
        enemies, pos = self._enemy_args
        foes = _snapshot(enemies, _SIDE_ENEMY, lambda e: e.position().chebyshev_distance(pos),
                         THREAT_SCALE)
        for camp in self.camps:
            try:
                foes.append(Fighter.from_camp(camp, camp.position().chebyshev_distance(pos),
                                              THREAT_SCALE))
            except cambc.Error:
                continue
        friends = _snapshot(self._allies, _SIDE_ALLY, self._ally_dist) if self._allies else []
        return me, friends, foes

    def fight(self):
        return simulate(*self._fresh())

    def channel(self, turns, then='fight'):
        horizon = turns + (FIGHT_HORIZON if then == 'fight' else FLEE_HORIZON)
        return simulate(*self._fresh(), channel_turns=turns, then=then, horizon=horizon)

    def flee(self):
        return simulate(*self._fresh(), then='flee', horizon=FLEE_HORIZON)


def can_i_beat(enemies=None):
    """Public helper: would we win a straight fight against `enemies` (default: all visible)?

    Returns an Outcome; `outcome.won` is the yes/no answer and `outcome.hp_left`
    says how costly the win is. Visible nearby allies are counted on our side.
    """
    field = Battlefield(enemies)
    if not field.has_threats():
        out = Outcome()
        out.won = True
        out.hp_left = cambc.me().health()
        return out
    return field.fight()
