"""Altar locks, used like Mite (consumables.py): break an enemy lock by tributing at it, buy one with the change
once the opponent is a third of the way, place it only when an enemy at the altar is about to win."""

from __future__ import annotations

import consumables
from bot import NEAR_ALTAR_THRESHOLD, Bot
from cambc import ChampionType, ConsumableType, Team, Vec2, World

LOCK = int(ConsumableType.ALTAR_LOCK)


def at_altar(art: str = ". . M A .", gems: int = NEAR_ALTAR_THRESHOLD, **me: object) -> tuple[World, Bot]:
    world = World.from_ascii(art)
    champion = world.me_champion()
    champion.gems = gems
    for name, value in me.items():
        setattr(champion, name, value)
    return world, Bot()


def lock(world: World, altar: tuple[int, int], team: int = Team.ENEMY, hits: int = 5) -> None:
    world.altar_locks[Vec2(*altar)] = [team, hits]


# ======================================================================= an enemy lock on our altar


def test_tribute_at_a_locked_altar_hits_the_lock() -> None:
    world, b = at_altar()
    lock(world, (3, 0))
    assert b.deposit() is True
    assert world.lock_hits() == [(0, Vec2(3, 0))]
    assert world.submits() == []
    assert world.altar_locks[Vec2(3, 0)][1] == 4


def test_no_error_when_our_attack_is_already_used() -> None:
    """The lost match (01a1c28a): "Altar is locked and champion cannot attack it" seven times."""
    world, b = at_altar(attacked=True)
    lock(world, (3, 0))
    assert b.deposit() is True  # still banking: we hit it next turn
    assert world.lock_hits() == []


def test_an_attack_reset_gives_a_second_hit() -> None:
    world, b = at_altar(kit=True, kind_value=ChampionType.VENDETTA)
    lock(world, (3, 0))
    b.kit().begin_turn(world.me_champion())
    assert b.deposit() is True
    assert world.lock_hits() == [(0, Vec2(3, 0))] * 2


def test_the_hit_that_breaks_the_lock_is_followed_by_the_tribute() -> None:
    world, b = at_altar(kit=True, kind_value=ChampionType.VENDETTA)
    lock(world, (3, 0), hits=1)
    b.kit().begin_turn(world.me_champion())
    assert b.deposit() is True
    assert world.lock_hits() == [(0, Vec2(3, 0))]
    assert world.submits() == [(0, Vec2(3, 0))]


def test_our_own_lock_does_not_stop_our_tribute() -> None:
    world, b = at_altar()
    lock(world, (3, 0), team=Team.ALLY)
    assert b.deposit() is True
    assert world.submits() == [(0, Vec2(3, 0))]


# ======================================================================= buying one


def shop(gold: int, enemy_score: int, **me: object) -> World:
    world = World.from_ascii("S S . .\nS S . .")
    world.act_as(world.add_ally((0, 0), gold=gold, kind=ChampionType.VENDETTA, **me))
    world.submitted_gems[Team.ENEMY] = enemy_score
    return world


def consumable_buys(world: World) -> list[int]:
    return [a[2] for a in world.actions if a[0] == "buy_consumable"]


def test_change_buys_a_lock_once_the_opponent_is_a_third_of_the_way() -> None:
    world = shop(gold=45, enemy_score=consumables.LOCK_BUY_SCORE)  # one shard, 15 left
    Bot().buy_items()
    assert consumable_buys(world) == [LOCK]
    assert world.me_champion().gold == 5


def test_change_alone_buys_a_lock() -> None:
    world = shop(gold=12, enemy_score=500)  # under a shard's price: the lock is all we can buy
    Bot().buy_items()
    assert consumable_buys(world) == [LOCK]


def test_no_lock_while_the_opponent_is_far_from_winning() -> None:
    world = shop(gold=45, enemy_score=consumables.LOCK_BUY_SCORE - 1)
    Bot().buy_items()
    assert consumable_buys(world) == []


def test_only_one_lock_is_carried() -> None:
    world = shop(gold=45, enemy_score=500, lock=True)
    Bot().buy_items()
    assert consumable_buys(world) == []


def test_shards_come_before_the_lock() -> None:
    world = shop(gold=30, enemy_score=500)  # exactly one shard: nothing left for a lock
    Bot().buy_items()
    assert consumable_buys(world) == []
    assert world.me_champion().gold == 0


# ======================================================================= placing ours

SHARED_ALTAR = """
    . . . . . . .
    . M . A . . .
    . . . . . . .
"""


def facing(enemy_at: tuple[int, int], enemy_score: int, enemy_gems: int, carry: bool = True) -> tuple[World, Bot]:
    world = World.from_ascii(SHARED_ALTAR)
    world.vision_radius = 8
    if carry:
        world.me_champion().consumable_counts[LOCK] = 1
    world.add_enemy(enemy_at, gems=enemy_gems)
    world.submitted_gems[Team.ENEMY] = enemy_score
    return world, Bot()


def place(world: World, b: Bot) -> bool:
    me = world.me_champion()
    return b.lock_altar(me, [c for c in world.champions if c is not me])


def test_locks_the_altar_when_the_enemy_tribute_would_win() -> None:
    world, b = facing((4, 1), enemy_score=960, enemy_gems=40)
    assert place(world, b) is True
    assert world.locks_placed() == [(0, Vec2(3, 1))]
    assert world.me_champion().consumable_counts[LOCK] == 0


def test_locks_when_the_opponent_is_nearly_there_whatever_the_bag() -> None:
    world, b = facing((4, 1), enemy_score=consumables.LOCK_USE_SCORE, enemy_gems=1)
    assert place(world, b) is True


def test_keeps_the_lock_while_the_opponent_cannot_win_yet() -> None:
    world, b = facing((4, 1), enemy_score=800, enemy_gems=40)
    assert place(world, b) is False
    assert world.locks_placed() == []


def test_keeps_the_lock_when_no_enemy_is_at_the_altar() -> None:
    world, b = facing((6, 2), enemy_score=990, enemy_gems=40)  # three tiles from the altar
    assert place(world, b) is False


def test_nothing_to_place_without_a_lock() -> None:
    world, b = facing((4, 1), enemy_score=990, enemy_gems=40, carry=False)
    assert place(world, b) is False


def test_an_altar_already_locked_is_left_alone() -> None:
    world, b = facing((4, 1), enemy_score=990, enemy_gems=40)
    lock(world, (3, 1), team=Team.ALLY)
    assert place(world, b) is False


def test_a_new_lock_cancels_the_enemy_tribute() -> None:
    world, b = facing((4, 1), enemy_score=990, enemy_gems=40)
    enemy = world.champions[-1]
    enemy.submitting = True
    assert place(world, b) is True
    assert enemy.submitting is False


def test_rules_are_mites() -> None:
    assert consumables.wants_lock(10, 318, 10) and not consumables.wants_lock(9, 500, 10)
    assert consumables.must_lock(931, 0) and consumables.must_lock(700, 300) and not consumables.must_lock(700, 299)


# ======================================================================= teleport crystals (switched off by default)

# A wall with a gap far below: the altar is 2 tiles away through the wall, 19 steps away on foot.
WALLED = """
    . . # . . . . .
    . M # A . . . .
    . . # . . . . .
    . . # . . . . .
    . . # . . . . .
    . . # . . . . .
    . . # . . . . .
    . . # . . . . .
    . . # . . . . .
    . . . . . . . .
"""


def walled(crystal: bool, monkeypatch, enabled: bool = True) -> tuple[World, Bot]:
    monkeypatch.setattr(consumables, "HOPS_ENABLED", enabled)
    world = World.from_ascii(WALLED)
    world.vision_radius = 8
    me = world.me_champion()
    me.gems = 50
    if crystal:
        me.consumable_counts[int(ConsumableType.TP_CRYSTAL)] = 1
    b = Bot()
    b.crystal = crystal
    return world, b


def teleports(world: World) -> list[tuple[int, Vec2]]:
    return [(a[1], a[2]) for a in world.actions if a[0] == "teleport"]


def test_hops_through_a_wall_that_costs_a_long_walk(monkeypatch) -> None:
    world, b = walled(crystal=True, monkeypatch=monkeypatch)
    assert b.deposit() is True
    assert len(teleports(world)) == 1
    landing = teleports(world)[0][1]
    assert landing.x > 2 and landing.chebyshev_distance(Vec2(1, 1)) <= consumables.HOP_RANGE
    assert world.moves() == []  # the hop is the move
    assert b.crystal is False


def test_no_hop_with_an_enemy_in_sight(monkeypatch) -> None:
    world, b = walled(crystal=True, monkeypatch=monkeypatch)
    world.add_enemy((0, 5))
    assert b.deposit() is True
    assert teleports(world) == []


def test_without_a_crystal_the_hop_is_noted_for_the_team(monkeypatch) -> None:
    world, b = walled(crystal=False, monkeypatch=monkeypatch)
    assert b.deposit() is True
    assert teleports(world) == []
    assert consumables.hops_pay() is True
    assert len(world.moves()) == 1  # and we walk on


def test_no_hop_across_open_ground(monkeypatch) -> None:
    monkeypatch.setattr(consumables, "HOPS_ENABLED", True)
    world, b = at_altar(". M . . . . . . . . . . . . A .", gems=50)
    world.me_champion().consumable_counts[int(ConsumableType.TP_CRYSTAL)] = 1
    b.crystal = True
    assert b.deposit() is True
    assert teleports(world) == []


def test_crystal_is_bought_before_the_shards_once_hops_pay(monkeypatch) -> None:
    monkeypatch.setattr(consumables, "HOPS_ENABLED", True)
    world = shop(gold=40, enemy_score=0)
    consumables.note_hop()
    b = Bot()
    b.buy_items()
    assert consumable_buys(world) == [int(ConsumableType.TP_CRYSTAL)]
    assert world.me_champion().gold == 0 and b.crystal is True  # 10 for the crystal, 30 for a shard


def test_no_crystal_on_a_map_without_hops(monkeypatch) -> None:
    monkeypatch.setattr(consumables, "HOPS_ENABLED", True)
    world = shop(gold=40, enemy_score=0)
    Bot().buy_items()
    assert consumable_buys(world) == []


def test_hops_are_switched_off_by_default() -> None:
    assert consumables.HOPS_ENABLED is False
    world = World.from_ascii(WALLED)
    world.vision_radius = 8
    me = world.me_champion()
    me.gems = 50
    me.consumable_counts[int(ConsumableType.TP_CRYSTAL)] = 1
    b = Bot()
    b.crystal = True
    assert b.deposit() is True
    assert teleports(world) == [] and consumables.hops_pay() is False


def test_nothing_is_done_while_teleporting() -> None:
    world, b = at_altar(teleporting=True)
    b.take_turn()
    assert world.actions == []
