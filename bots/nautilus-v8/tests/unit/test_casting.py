"""Ability casting (casting.py and its hooks in bot.py), per champion, against the fake engine's kits.

Kits and casting rules in the fake were measured with a throwaway probe bot on 00expanse: one cast per turn, a dash
doesn't use the walk, a spell that excludes walking ends the walk, an attack reset gives the attack back.
"""

from __future__ import annotations

import pytest

import bot
import cambc
import casting
from bot import Bot
from cambc import CampType as C
from cambc import ChampionType as T
from cambc import Vec2, World


def kit_world(kind: T, me_at: tuple[int, int], width: int = 20, height: int = 11, **kw: object) -> World:
    """An open map with one champion of ``kind`` carrying its real ability kit."""
    world = World(width=width, height=height, vision_radius=8)
    stats: dict = {"hp": 1000, "max_hp": 1000, "strength": 40, "focus": 100, "kind": kind, "kit": True}
    stats.update(kw)
    world.act_as(world.add_ally(me_at, **stats))
    return world


def next_turn(world: World) -> None:
    world.round += 1
    me = world.me_champion()
    me.cooldowns = [max(0, c - 1) for c in me.cooldowns]
    world.act_as(me)


def slots_cast(world: World) -> list[int]:
    return [slot for _, slot, _ in world.casts()]


# ----------------------------------------------------------------- what each kit is worth


@pytest.mark.parametrize(
    ("kind", "profile"),
    [
        (T.VENDETTA, (1, 0.0)),  # attack reset + plain dash
        (T.HEART_OF_RUIN, (0, 1.5)),  # shield + landing dash 1.5x focus
        (T.CASSI, (0, 2.0)),  # 2x focus spell + a stun that doesn't hurt
        (T.MARCELLA, (1, 2.0)),  # enhanced reset + 2x focus spell
    ],
)
def test_damage_profile_counts_only_casts_that_hurt(kind: T, profile: tuple[int, float]) -> None:
    kit_world(kind, (5, 5))
    assert casting.Caster(cambc.me()).damage_profile() == profile


def test_no_kit_means_no_casts_and_no_errors() -> None:
    world = World(width=10, height=10)
    world.act_as(world.add_ally((5, 5)))
    caster = casting.Caster(cambc.me())
    caster.begin_turn(cambc.me())
    assert caster.ready == []
    assert caster.reset() is False


# ----------------------------------------------------------------- Heart of Ruin


def test_heart_of_ruin_opens_with_a_dash_onto_the_most_camps_then_shields() -> None:
    world = kit_world(T.HEART_OF_RUIN, (2, 5))
    world.add_camp_group([(5, 5), (5, 6)], hp=500)
    b = Bot()
    b.take_turn()
    assert world.casts()[0][1] == 1  # the dash
    landing: Vec2 = world.casts()[0][2]
    assert landing.chebyshev_distance(Vec2(5, 5)) <= 1 and landing.chebyshev_distance(Vec2(5, 6)) <= 1
    next_turn(world)
    b.take_turn()
    assert slots_cast(world) == [1, 0]  # shield on the next turn (one cast per turn)


def test_heart_of_ruin_keeps_its_dash_for_a_close_target() -> None:
    world = kit_world(T.HEART_OF_RUIN, (2, 5))
    world.add_camp_group([(10, 5)], hp=500)  # 8 tiles: walk, keep the dash for the opener
    Bot().take_turn()
    assert world.casts() == []
    assert world.me_champion().pos.x == 3  # one step closer


def test_heart_of_ruin_never_lands_next_to_a_sleeping_group_it_doesnt_farm() -> None:
    world = kit_world(T.HEART_OF_RUIN, (2, 5))
    world.add_camp_group([(5, 5)], hp=500)
    world.add_camp_group([(5, 3)], hp=500, kind=C.GOLD_CLUSTER)  # another group, asleep
    b = Bot()
    b.take_turn()
    for _, slot, target in world.casts():
        if slot == 1:
            assert target.chebyshev_distance(Vec2(5, 3)) > 1


# ----------------------------------------------------------------- attack resets


@pytest.mark.parametrize("kind", [T.VENDETTA, T.ISSAC, T.VESPER_VALE])
def test_attack_reset_gives_a_second_attack(kind: T) -> None:
    world = kit_world(kind, (4, 5))
    world.add_camp_group([(5, 5)], hp=500)
    Bot().take_turn()
    assert 0 in slots_cast(world)
    assert len(world.attacks()) == 2


def test_marcella_casts_her_spell_then_resets_on_the_next_turn() -> None:
    world = kit_world(T.MARCELLA, (4, 5))
    world.add_camp_group([(5, 5)], hp=2000)
    b = Bot()
    b.take_turn()
    assert slots_cast(world) == [1]  # spell (she stands next to the camp anyway)
    next_turn(world)
    b.take_turn()
    assert slots_cast(world) == [1, 0]
    assert len(world.attacks()) == 3  # one attack on the spell turn, two on the reset turn


def test_melee_spell_that_stops_walking_waits_until_next_to_the_camp() -> None:
    world = kit_world(T.MARCELLA, (2, 5))
    world.add_camp_group([(5, 5)], hp=500)  # 3 tiles: in spell range, but she must walk
    Bot().take_turn()
    assert 1 not in slots_cast(world)
    assert world.me_champion().pos.x == 3  # one step closer


def test_ranged_spell_casts_from_range() -> None:
    world = kit_world(T.CASSI, (1, 5), attack_range=3)
    world.add_camp_group([(5, 5)], hp=500)  # 4 tiles: spell range
    Bot().take_turn()
    assert slots_cast(world) == [0]


# ----------------------------------------------------------------- stuns


def test_cassi_stuns_a_recalling_enemy_first() -> None:
    world = kit_world(T.CASSI, (5, 5), attack_range=3)
    enemy = world.add_enemy((8, 5), recalling=True)
    Bot().take_turn()
    assert world.casts()[0][:2] == (int(world.me_champion()), 1)
    assert world.casts()[0][2] is enemy
    assert enemy.stunned


def test_cassi_keeps_her_stun_for_a_hurt_champion() -> None:
    world = kit_world(T.CASSI, (4, 5), attack_range=3, cooldowns=[8, 0])  # spell on cooldown
    group = world.add_camp_group([(6, 5)], hp=500, kind=C.WOLF)
    for camp in group._camps:
        camp.awake = True
    me = world.me_champion()
    b = Bot()
    b.take_turn()
    assert world.casts() == []  # healthy: no stun on a camp
    next_turn(world)
    me.hp = 300
    b.target = None
    caster = b.kit()
    caster.begin_turn(me)
    b.farm_camps()
    assert slots_cast(world) == [1]


# ----------------------------------------------------------------- dashes along a walk


def test_far_target_gets_a_dash_and_a_walk() -> None:
    world = kit_world(T.VENDETTA, (1, 5), width=24)
    world.add_camp_group([(15, 5)], hp=500)
    Bot().take_turn()
    assert slots_cast(world) == [1]
    assert world.me_champion().pos.x == 4  # two tiles dashed, one walked


def test_no_travel_dash_on_a_turn_short_of_fuel() -> None:
    world = kit_world(T.VENDETTA, (1, 5), width=24)
    world.add_camp_group([(15, 5)], hp=500)
    world.fuel = bot.OPTIONAL_FUEL - 1
    Bot().take_turn()
    assert world.casts() == []
    assert world.me_champion().pos.x == 2  # walked only


def test_heart_of_ruin_skips_the_landing_search_on_a_turn_short_of_fuel() -> None:
    world = kit_world(T.HEART_OF_RUIN, (2, 5))
    world.add_camp_group([(5, 5), (5, 6)], hp=500)
    world.fuel = bot.OPTIONAL_FUEL - 1
    Bot().take_turn()
    assert 1 not in slots_cast(world)


def test_close_target_is_walked() -> None:
    world = kit_world(T.VENDETTA, (1, 5))
    world.add_camp_group([(5, 5)], hp=500)
    Bot().take_turn()
    assert 1 not in slots_cast(world)


def test_hurt_champion_steps_out_of_camp_reach_then_recalls() -> None:
    world = World.from_ascii(
        """
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        S . . . . . . . . . . .
    """,
        vision_radius=8,
    )
    me = world.act_as(world.add_ally((7, 1), hp=100, max_hp=1000, kind=T.VESPER_VALE, kit=True))
    group = world.add_camp_group([(10, 1)], hp=500, kind=C.WOLF)
    for camp in group._camps:
        camp.awake = True
    b = Bot()
    b.take_turn()
    # One step takes us out of the wolf's reach (camps don't chase): no dash needed, and we recall from there.
    assert me.pos.chebyshev_distance(Vec2(10, 1)) == 4
    world.round += 1
    world.act_as(me)
    b.take_turn()
    assert me.is_recalling()


def test_hurt_champion_dashes_towards_spawn_when_out_of_camp_reach_but_threatened() -> None:
    """With no camp in reach, an enemy that blocks the recall still sends us home on foot, dash first."""
    world = World.from_ascii(
        """
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        S . . . . . . . . . . .
    """,
        vision_radius=8,
    )
    me = world.act_as(world.add_ally((7, 1), hp=100, max_hp=1000, kind=T.VESPER_VALE, kit=True))
    world.add_enemy((11, 1), hp=900)
    Bot().take_turn()
    assert slots_cast(world) == [1]
    assert me.pos.x == 4  # dashed two, walked one


def test_killed_by_our_own_dash_ends_the_walk_without_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Heart of Ruin's landing can hit a Ren whose retaliation kills us: we are then at (-1, -1)."""
    world = kit_world(T.VENDETTA, (1, 5), width=24)
    me = world.me_champion()
    real_use = cambc.Ability.use

    def fatal(self, target=None):
        done = real_use(self, target)
        me.alive, me.pos = False, Vec2(-1, -1)
        return done

    monkeypatch.setattr(cambc.Ability, "use", fatal)
    b = Bot()
    b.kit().begin_turn(me)
    assert bot.move_towards_closest(bot.tiles_around(Vec2(15, 5), 1), caster=b.kit(), dash_far=4) is True


def test_a_refused_cast_does_not_stop_the_turn(monkeypatch: pytest.MonkeyPatch) -> None:
    world = kit_world(T.VENDETTA, (1, 5), width=24)
    world.add_camp_group([(15, 5)], hp=500)

    def refuse(self, target=None):
        raise cambc.Error(38, "Destination is unreachable within movement range.")

    monkeypatch.setattr(cambc.Ability, "use", refuse)
    Bot().take_turn()
    assert world.casts() == []
    assert world.me_champion().pos.x == 2  # still walked


# ----------------------------------------------------------------- champion fights


def test_fight_with_numbers_casts_the_damage_spell_on_the_weakest_enemy() -> None:
    world = kit_world(T.CASSI, (5, 5), attack_range=3, cooldowns=[0, 8])
    world.add_ally((5, 6), hp=1000)
    world.add_ally((5, 4), hp=1000)
    weak = world.add_enemy((8, 5), hp=300)
    world.add_enemy((8, 7), hp=900)
    Bot().take_turn()
    assert world.casts()[0][1:] == (0, weak)


def test_marcella_resets_into_a_stunning_attack_on_a_champion() -> None:
    world = kit_world(T.MARCELLA, (5, 5), cooldowns=[0, 8])
    world.add_ally((5, 6), hp=1000)
    enemy = world.add_enemy((6, 5), hp=600)
    Bot().take_turn()
    assert slots_cast(world) == [0]
    assert enemy.stunned


def test_heart_of_ruin_shields_when_an_enemy_is_close() -> None:
    world = kit_world(T.HEART_OF_RUIN, (5, 5), cooldowns=[0, 8])
    world.add_ally((5, 6), hp=1000)
    world.add_enemy((8, 5), hp=900)
    Bot().take_turn()
    assert slots_cast(world) == [0]
    assert world.me_champion().shield > 0


def test_dash_never_lands_on_tiles_to_avoid() -> None:
    world = kit_world(T.VENDETTA, (1, 5), width=24)
    avoid = cambc.Bitboard()
    for y in range(11):
        avoid.set(Vec2(3, y))  # e.g. a respawning group's spawn tiles
    b = Bot()
    b.kit().begin_turn(world.me_champion())
    bot.move_towards_closest(bot.tiles_around(Vec2(15, 5), 1), avoid=avoid, caster=b.kit(), dash_far=4)
    for _, slot, target in world.casts():
        assert slot != 1 or not avoid.is_set(target)
    assert not avoid.is_set(world.me_champion().pos)


# ----------------------------------------------------------------- ranged gap-close (v7, from Mite's Vesper Vale)


def vesper(me_at: tuple[int, int], enemy_at: tuple[int, int], **kw: object) -> tuple[World, object]:
    """Vesper Vale (range 3, attack reset in slot 0, dash in slot 1) and one weak enemy: a fight we take."""
    world = kit_world(T.VESPER_VALE, me_at, attack_range=3, **kw)
    return world, world.add_enemy(enemy_at, hp=300)


def test_ranged_steps_into_range_and_still_shoots_with_its_reset() -> None:
    """The enemy is one tile out of range: walk in, reset (the walk used our attack), shoot. Mite: walk, cast, hit."""
    world, enemy = vesper((5, 5), (9, 5))
    bot.Bot().take_turn()
    assert world.me_champion().pos.chebyshev_distance(enemy.pos) == 3
    assert slots_cast(world) == [0]
    assert world.attacks() == [(0, int(enemy))]
    kinds = [action[0] for action in world.actions if action[0] in ("move", "cast", "attack")]
    assert kinds == ["move", "cast", "attack"]


def test_ranged_dashes_into_range_and_shoots() -> None:
    """Two tiles out of range: the dash covers them and is no walk, so the attack is still there."""
    world, enemy = vesper((5, 5), (10, 5))
    bot.Bot().take_turn()
    assert world.me_champion().pos.chebyshev_distance(enemy.pos) == 3
    assert slots_cast(world) == [1]
    assert world.attacks() == [(0, int(enemy))]


def test_ranged_without_a_cast_ready_just_walks_closer() -> None:
    world, enemy = vesper((5, 5), (9, 5), cooldowns=[5, 5])
    bot.Bot().take_turn()
    assert world.attacks() == []
    assert world.me_champion().pos.chebyshev_distance(enemy.pos) == 3
