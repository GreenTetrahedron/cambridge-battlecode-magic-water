"""Ability casting, copied from Mite's replays (115 wins, per-round damage and shield deltas).

What Mite does, and so what we do:
- Every ability goes out about as soon as its 8-turn cooldown ends (spike gaps of 8 for every champion).
- Attack resets (Vesper Vale, Vendetta, Issac, Marcella): attack, reset, attack again. Marcella's reset is enhanced:
  the second attack stuns, so against champions it comes first.
- Damage spells (Cassi, Marcella, Prism, Stellar): on cooldown at the camp or champion we are fighting. They stop our
  walk for the turn, so a melee champion only casts once it is next to its target (it would stand still anyway).
- Stuns: first on an enemy channelling a recall or tribute (a stun cancels both), then on the enemy we fight,
  then on the awake camp hitting a hurt champion.
- Heart of Ruin: the dash landing (AoE + stun) opens 48% of its fights and then goes out on cooldown onto the tile
  next to the most camps or enemies; the shield goes out whenever combat is close (2/3 of its shields).
- Dashes also cover ground: Mite's dashers walk between camps faster than one tile a turn half the time.
  A dash doesn't use the turn's walk [measured], so it is two free tiles.

One successful cast per turn [measured]; every method returns True when it cast. Casts that fail (a hidden unit,
an unreachable dash tile) raise or return False in the engine: that is "no cast", and the turn carries on.
"""

from __future__ import annotations  # annotations are never evaluated -> zero fuel cost

from typing import TYPE_CHECKING, Optional

import cambc

if TYPE_CHECKING:
    from cambc import Ability, Bitboard, Champion, Unit, Vec2

# Slot kinds, read once from the engine.
RESET, DAMAGE, AOE, CC, HEAL, DASH, SHIELD = range(7)

SHIELD_RADIUS: int = 5          # awake camps or enemies this close: shield up
TRAVEL_DASH_MIN: int = 4        # dash along a walk only when the goal is further than this
OPENER_KEEP: int = 10           # a landing dash (Heart of Ruin) is kept for the opener when the goal is this close
HURT_SHARE: float = 0.6         # stun the camp hitting a champion below this share of health
HEAL_SHARE: float = 0.8         # heal an ally below this share of health...
HEAL_RANGE_DEFAULT: int = 4


def square(position: Vec2, radius: float) -> Bitboard:
    """Every tile within Chebyshev ``radius`` of ``position``."""
    tiles: Bitboard = cambc.Bitboard()
    tiles.draw_chebyshev(position, radius)
    return tiles


class Slot:
    """What one ability slot does, read once (kinds and stats never change; focus scaling is the engine's)."""

    __slots__ = ("index", "kind", "exclusive", "reach", "radius", "modifier", "enhanced")

    def __init__(self, index: int, kind: int, info: object) -> None:
        self.index = index
        self.kind = kind
        self.exclusive: bool = bool(getattr(info, "exclusive_with_movement", False))
        self.reach: int = int(getattr(info, "range", 0) or 0)
        self.radius: int = int(getattr(info, "radius", 0) or 0)
        self.modifier: float = float(getattr(info, "modifier", 0.0) or 0.0)
        self.enhanced: bool = bool(getattr(info, "enhanced_attack", False))


def slot_kind(ability: Ability) -> int:
    if ability.is_attack_reset():
        return RESET
    if ability.is_damage():
        return DAMAGE
    if ability.is_aoe_damage():
        return AOE
    if ability.is_cc():
        return CC
    if ability.is_heal():
        return HEAL
    if ability.is_dash():
        return DASH
    return SHIELD


class Caster:
    """Our champion's two ability slots and this turn's ready ones."""

    slots: list[Slot]
    ready: list[Slot]          # slots we may cast this turn (empty once we cast: one cast per turn)
    handles: tuple             # this turn's engine ability views
    landing_dash: bool         # our dash hits what it lands next to (Heart of Ruin): keep it for fights

    def __init__(self, me: Champion) -> None:
        self.slots = []
        try:
            for index, ability in enumerate(me.abilities()):
                self.slots.append(Slot(index, slot_kind(ability), ability.info()))
        except cambc.Error:
            pass
        self.ready = []
        self.handles = ()
        self.landing_dash = any(s.kind == DASH and s.radius > 0 and s.modifier > 0 for s in self.slots)

    # ------------------------------------------------------------------ bookkeeping

    def damage_profile(self) -> tuple[int, float]:
        """(attack-reset slots, summed focus multiplier of damaging slots) for farming.damage_per_turn."""
        resets: int = sum(1 for s in self.slots if s.kind == RESET)
        multiplier: float = sum(s.modifier for s in self.slots if s.kind in (DAMAGE, AOE, CC, DASH))
        return resets, multiplier

    def begin_turn(self, me: Champion) -> None:
        """Read which slots are ready. Most turns nothing is (8-turn cooldowns), and this is all we pay."""
        self.ready = []
        if not self.slots:
            return
        try:
            if not me.can_cast():
                return
            handles: tuple = me.abilities()
            self.ready = [s for s in self.slots if handles[s.index].is_ready()]
            self.handles = handles
        except cambc.Error:
            self.ready = []

    def has(self, kind: int) -> Optional[Slot]:
        for slot in self.ready:
            if slot.kind == kind:
                return slot
        return None

    def use(self, slot: Slot, target: object = None) -> bool:
        """Cast ``slot``; False (and nothing spent) if the engine refuses."""
        try:
            done: bool = bool(self.handles[slot.index].use(target))
        except (cambc.Error, ValueError, IndexError):
            return False
        if done:
            self.ready = []
        return done

    # ------------------------------------------------------------------ casts

    def reset(self) -> bool:
        """Attack reset, right after a basic attack (the caller attacks again)."""
        slot: Optional[Slot] = self.has(RESET)
        return slot is not None and self.use(slot)

    def interrupt(self, me: Champion, enemies: list[tuple[Champion, Vec2]]) -> bool:
        """Stun an enemy channelling a recall or tribute in reach: the stun cancels it."""
        slot: Optional[Slot] = self.has(CC)
        if slot is None or not enemies:
            return False
        position: Vec2 = me.position()
        for enemy, tile in enemies:
            if position.chebyshev_distance(tile) > slot.reach:
                continue
            try:
                channelling: bool = enemy.is_recalling() or enemy.is_submitting_gems()
            except cambc.Error:
                continue
            if channelling and self.use(slot, enemy):
                return True
        return False

    def strike(self, me: Champion, targets: list[tuple[Unit, Vec2]], melee_reach: int, pvp: bool) -> bool:
        """Spell damage or a stun on what we fight. ``targets``: (unit, tile), best target first.

        Order: stun (champions only: it stops their escape; Cassi stuns then damages), single-target damage,
        area damage (needs two hits unless it is our only damaging slot). A spell that stops our walk is only
        cast when we would stand still anyway: we are ranged, or a target is already within ``melee_reach``.
        """
        if not targets:
            return False
        position: Vec2 = me.position()
        ranged: bool = melee_reach > 1
        close: bool = any(position.chebyshev_distance(tile) <= melee_reach for _, tile in targets)

        order: list[Slot] = []
        cc: Optional[Slot] = self.has(CC)
        if cc is not None and (pvp or cc.modifier > 0):
            order.append(cc)  # a stun that hurts goes on camps too; a pure stun is kept for champions
        order += [s for s in self.ready if s.kind == DAMAGE]
        order += [s for s in self.ready if s.kind == AOE]
        damaging: int = sum(1 for s in self.slots if s.kind in (DAMAGE, AOE, CC) and s.modifier > 0)
        for slot in order:
            if slot.exclusive and not (ranged or close or not me.can_move()):
                continue
            if slot.kind == AOE:
                tile: Optional[Vec2] = best_area(position, slot, [t for _, t in targets],
                                                 2 if damaging > 1 else 1)
                if tile is not None and self.use(slot, tile):
                    return True
                continue
            for unit, spot in targets:
                if position.chebyshev_distance(spot) <= slot.reach and self.use(slot, unit):
                    return True
        return False

    def stun_attacker(self, me: Champion, attackers: list[tuple[Unit, Vec2]], hurt: bool) -> bool:
        """Pure stun (Cassi) on the awake camp nearest a hurt champion: one turn without its hit."""
        slot: Optional[Slot] = self.has(CC)
        if slot is None or slot.modifier > 0 or not hurt or not attackers:
            return False
        position: Vec2 = me.position()
        for unit, tile in sorted(attackers, key=lambda pair: position.chebyshev_distance(pair[1])):
            if position.chebyshev_distance(tile) <= slot.reach:
                return self.use(slot, unit)
        return False

    def shield(self, threatened: bool) -> bool:
        """Self-shield (Heart of Ruin, Varg) whenever combat is close."""
        slot: Optional[Slot] = self.has(SHIELD)
        return slot is not None and threatened and self.use(slot, None)

    def heal(self, me: Champion, allies: list[Champion]) -> bool:
        """Heal (Willow) the most hurt ally in reach that is missing at least the heal."""
        slot: Optional[Slot] = self.has(HEAL)
        if slot is None:
            return False
        position: Vec2 = me.position()
        reach: int = slot.reach or HEAL_RANGE_DEFAULT
        best: Optional[Champion] = None
        best_share: float = HEAL_SHARE
        for ally in allies:
            try:
                if int(ally) == int(me) or position.chebyshev_distance(ally.position()) > reach:
                    continue
                share: float = ally.health() / ally.max_health()
            except cambc.Error:
                continue
            if share < best_share:
                best, best_share = ally, share
        return best is not None and self.use(slot, best)

    def land_dash(self, me: Champion, hits: Bitboard, avoid: Bitboard, free: Bitboard) -> bool:
        """Heart of Ruin: dash onto the free tile whose landing hits the most of ``hits`` and none of ``avoid``.

        ``free``: tiles we may land on. Needs at least one hit.
        Fuel: works from the few hits and tiles to avoid near us (a board per unit), not from every landing tile
        (several boards per tile: ~0.25M fuel a cast).
        """
        slot: Optional[Slot] = self.has(DASH)
        if slot is None or not self.landing_dash or hits.is_empty():
            return False
        position: Vec2 = me.position()
        near: Bitboard = square(position, slot.reach + slot.radius)
        targets: list[Vec2] = (hits & near).positions()
        if not targets:
            return False
        landing: Bitboard = square(position, slot.reach) & free
        landing.set(position, False)
        for bad in (avoid & near).positions():
            landing &= ~square(bad, slot.radius)  # would wake a sleeping group we don't farm
        counts: dict[Vec2, int] = {}
        for target in targets:
            for tile in (landing & square(target, slot.radius)).positions():
                counts[tile] = counts.get(tile, 0) + 1
        ranked: list[tuple[Vec2, int]] = sorted(
            counts.items(), key=lambda pair: (-pair[1], position.chebyshev_distance(pair[0])))
        return any(self.use(slot, tile) for tile, _ in ranked[:2])

    def dash_to(self, tiles: list[Vec2]) -> bool:
        """Dash to the first of ``tiles`` the engine accepts (tries two)."""
        slot: Optional[Slot] = self.has(DASH)
        return slot is not None and any(self.use(slot, tile) for tile in tiles[:2])


def best_area(position: Vec2, slot: Slot, tiles: list[Vec2], need: int) -> Optional[Vec2]:
    """Centre tile in reach whose radius covers the most of ``tiles`` (at least ``need``)."""
    marks: Bitboard = cambc.Bitboard()
    for tile in tiles:
        marks.set(tile)
    best: Optional[Vec2] = None
    most: int = need - 1
    for centre in tiles:
        if position.chebyshev_distance(centre) > slot.reach:
            continue
        count: int = (square(centre, slot.radius) & marks).count()
        if count > most:
            best, most = centre, count
    return best
