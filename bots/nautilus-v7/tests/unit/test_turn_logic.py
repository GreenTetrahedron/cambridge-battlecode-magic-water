"""Bot.play_turn and Bot.take_turn: priority order (channels, retreat, enemies in range, deposit, farm)."""

from __future__ import annotations

from unittest import mock

import pytest

from bot import Bot
from cambc import CampType, Vec2, World


def open_world(width: int = 14, height: int = 12) -> World:
    return World(width=width, height=height)


# ======================================================================= play_turn


def test_dead_champion_does_nothing_but_drop_its_claim(world: World) -> None:
    world.add_ally((1, 1))
    me = world.act_as(world.add_ally((2, 2), alive=False))
    world.shared[1] = 5  # an old claim of ours (rank 1)
    world.add_enemy((3, 3))
    with mock.patch.object(Bot, "take_turn", autospec=True) as spy:
        Bot().play_turn()
    spy.assert_not_called()
    assert world.actions == []
    assert list(world.shared) == [0] * 8
    assert not me.is_alive()


def test_living_champion_takes_a_turn(world: World) -> None:
    world.act_as(world.add_ally((2, 2)))
    with mock.patch.object(Bot, "take_turn", autospec=True) as spy:
        Bot().play_turn()
    spy.assert_called_once()


# ======================================================================= take_turn


@pytest.fixture
def spies():
    """Patch deposit/farm_camps with spies that fall through to the real code."""
    with (
        mock.patch.object(Bot, "deposit", autospec=True, side_effect=Bot.deposit) as dep,
        mock.patch.object(Bot, "farm_camps", autospec=True, side_effect=Bot.farm_camps) as farm,
    ):
        yield dep, farm


def test_channeling_blocks_every_action(spies) -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5), submitting=True, gems=40))
    world.add_enemy((6, 5))
    world.add_camp_group([(4, 4)])
    Bot().take_turn()
    assert world.actions == []
    assert spies[0].call_count == spies[1].call_count == 0


def test_stunned_champion_does_nothing(spies) -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5), stunned=True, gems=40))
    world.add_enemy((6, 5))
    world.add_camp_group([(4, 4)])
    Bot().take_turn()
    assert world.actions == []
    assert spies[0].call_count == spies[1].call_count == 0


def lane(enemy_at: tuple[int, int], allies: list[tuple[int, int]] | None = None, **me: object) -> World:
    """14x12, vision 8, our spawn on the left column and theirs on the right; me at (5, 5)."""
    world = World(width=14, height=12, vision_radius=8)
    for y in range(12):
        world.spawns[0].set(Vec2(0, y))
        world.spawns[1].set(Vec2(13, y))
    stats: dict = {"hp": 900, "max_hp": 900, "strength": 40}
    stats.update(me)
    world.act_as(world.add_ally((5, 5), **stats))
    for ally in allies or []:
        world.add_ally(ally)
    world.add_enemy(enemy_at, hp=500)
    return world


def test_outnumbered_and_close_backs_off_towards_spawn_hitting_on_the_way(spies) -> None:
    world = lane(enemy_at=(6, 5))
    enemy = world.champions[-1]
    world.add_enemy((7, 6), hp=500)  # two of them, one of us
    Bot().take_turn()
    assert world.me_champion().pos.x == 4  # stepped home
    assert world.attacks() == [(0, int(enemy))] or world.attacks() == []
    assert spies[0].call_count == spies[1].call_count == 0


def test_an_even_fight_is_taken(spies) -> None:
    """One against one with at least the enemy's health: fight (Mite takes even fights; backing off from one only
    got us hit all the way home, and 52% of our deaths to champions came when we weren't outnumbered)."""
    world = lane(enemy_at=(7, 5))
    enemy = world.champions[-1]
    Bot().take_turn()
    assert world.me_champion().pos.chebyshev_distance(enemy.pos) == 1  # stepped in
    assert world.attacks() == [(0, int(enemy))]
    assert spies[0].call_count == spies[1].call_count == 0


def test_even_numbers_with_less_health_back_off(spies) -> None:
    """Heads alone don't make it even: a lone Issac against a full-health Vendetta backs off."""
    world = lane(enemy_at=(7, 5), hp=600)  # 600 of 900: healthy enough to fight, but the enemy has more
    world.champions[-1].hp = 900
    world.champions[-1].max_hp = 900
    world.champions[-1].strength_value = 40.0  # ...and hits as hard as we do
    Bot().take_turn()
    assert world.me_champion().pos.x == 4


def test_outnumbered_but_far_keeps_farming(spies) -> None:
    world = lane(enemy_at=(11, 5))  # 6 tiles away: outside DANGER_RADIUS
    camp = world.add_camp_group([(4, 4)]).camps()[0]
    Bot().take_turn()
    assert world.attacks() == [(0, int(camp))]
    assert world.moves() == []


def test_far_enemies_do_not_count_when_we_weigh_a_fight(spies) -> None:
    """Walk straight: two enemies, but only one can reach us soon, and with an ally we take that fight."""
    world = lane(enemy_at=(7, 5), allies=[(4, 4)])
    near = world.champions[-1]
    world.add_enemy((12, 2), hp=500)  # 7 tiles away: can't reach us this turn or next
    Bot().take_turn()
    assert world.me_champion().pos.x >= 5  # no step back towards our spawn
    assert world.me_champion().pos.chebyshev_distance(near.pos) <= 2
    assert spies[0].call_count == spies[1].call_count == 0


def test_with_an_ally_near_we_engage_and_chase(spies) -> None:
    world = lane(enemy_at=(8, 5), allies=[(4, 4)])
    enemy = world.champions[-1]
    Bot().take_turn()
    assert world.me_champion().pos.chebyshev_distance(enemy.pos) == 2
    assert spies[0].call_count == spies[1].call_count == 0


def test_low_enemy_is_attacked_even_alone(spies) -> None:
    world = lane(enemy_at=(6, 5))
    enemy = world.champions[-1]
    enemy.hp = 60  # two of our 40-strength hits
    Bot().take_turn()
    assert world.attacks() == [(0, int(enemy))]
    assert world.moves() == []


def test_never_chases_into_the_enemy_third(spies) -> None:
    world = lane(enemy_at=(12, 5), allies=[(4, 4)])
    world.me_champion().pos = Vec2(9, 5)
    Bot().take_turn()
    assert world.moves() == []  # the enemy stands deep on their side: we keep farming instead


def test_deposit_beats_farming(spies) -> None:
    world = World.from_ascii(
        """
        . . . . . . .
        . . A M . . .
        . . . . . . .
        """
    )
    world.me_champion().gems = 15
    world.add_camp_group([(4, 2)])
    Bot().take_turn()
    assert world.submits() == [(0, Vec2(2, 1))]
    assert world.attacks() == []
    spies[1].assert_not_called()


def test_idle_champion_does_nothing() -> None:
    world = open_world()
    world.act_as(world.add_ally((5, 5)))
    Bot().take_turn()
    assert world.actions == []


def test_nothing_to_farm_with_gold_recalls_to_shop() -> None:
    world = lane(enemy_at=(13, 11))
    world.champions[-1].alive = False  # no enemy around
    world.me_champion().gold = 150
    world.me_champion().pos = Vec2(7, 5)  # 7 steps from the spawn: a recall (5 turns) is quicker
    Bot().take_turn()
    assert world.recalls() == [0]


def test_nothing_to_farm_with_gold_walks_home_when_that_is_as_quick() -> None:
    world = lane(enemy_at=(13, 11))
    world.champions[-1].alive = False
    world.me_champion().gold = 150  # me at (5, 5): five steps from the spawn column
    Bot().take_turn()
    assert world.recalls() == []
    assert world.me_champion().pos.x == 4


def test_nothing_to_farm_and_little_gold_stays() -> None:
    world = lane(enemy_at=(13, 11))
    world.champions[-1].alive = False
    world.me_champion().gold = 50
    Bot().take_turn()
    assert world.recalls() == []


def test_healthy_champion_banks_past_an_enemy_camping_the_altar() -> None:
    """00quarry: CB stood by the altars and our back-off rule kept us from ever tributing."""
    world = lane(enemy_at=(9, 4), gems=50)
    world.altars.set(Vec2(9, 5))
    Bot().take_turn()
    assert world.me_champion().pos.x == 6  # kept walking to the altar instead of backing off


def test_healthy_champion_next_to_the_altar_tributes_under_fire() -> None:
    world = lane(enemy_at=(7, 4), gems=50)
    world.altars.set(Vec2(6, 5))
    Bot().take_turn()
    assert world.submits() == [(0, Vec2(6, 5))]


def test_hurt_champion_with_gems_still_backs_off() -> None:
    world = lane(enemy_at=(7, 5), gems=50, hp=500)  # 500 / 900 = 56%: below BANK_UNDER_FIRE_HEALTH
    world.champions[-1].hp = 900  # and less health than the enemy, which hits as hard: no fight to take
    world.champions[-1].strength_value = 40.0
    world.altars.set(Vec2(9, 5))
    Bot().take_turn()
    assert world.me_champion().pos.x == 4  # stepped towards our spawn
    assert world.submits() == []


# ======================================================================= spawn camping (00interlock)


def on_spawn(enemies: list[tuple[int, int]], allies: list[tuple[int, int]] | None = None, **me: object) -> World:
    """Me on our spawn column at (0, 5), CB champions camping next to it."""
    world = lane(enemy_at=enemies[0], **me)
    world.me_champion().pos = Vec2(0, 5)
    for enemy in enemies[1:]:
        world.add_enemy(enemy, hp=500)
    for ally in allies or []:
        world.add_ally(ally, hp=900, max_hp=900)
    return world


def test_hurt_champion_on_spawn_still_hits_an_adjacent_camper() -> None:
    world = on_spawn([(1, 5)], hp=300)
    camper = world.champions[1]
    Bot().take_turn()
    assert world.attacks() == [(0, int(camper))]
    assert world.moves() == []  # keeps healing on the spawn


def test_alone_on_spawn_against_two_campers_waits() -> None:
    world = on_spawn([(2, 5), (2, 6)])
    Bot().take_turn()
    assert world.moves() == []


def test_two_ready_champions_go_out_together_against_two_campers() -> None:
    world = on_spawn([(2, 5), (2, 6)], allies=[(0, 6)])
    Bot().take_turn()
    me = world.me_champion()
    assert me.pos.x == 1 and me.pos.chebyshev_distance(Vec2(2, 5)) == 1  # stepped out next to a camper
    assert len(world.attacks()) == 1


def test_hurt_ally_does_not_count_as_ready() -> None:
    world = on_spawn([(2, 5), (2, 6)], allies=[(0, 6)])
    ally = next(c for c in world.champions if c.team_value == 0 and c.pos == Vec2(0, 6))
    ally.hp = 300
    Bot().take_turn()
    assert world.moves() == []


def test_hurt_champion_never_leaves_the_spawn_to_fight() -> None:
    world = on_spawn([(2, 5)], hp=300)
    Bot().take_turn()
    assert world.moves() == []


def test_killing_the_only_camper_does_not_crash() -> None:
    """Real engine (02treasure-box, 01elk-arena, 04yin-yang): our hit killed the camper, then we read its position."""
    world = on_spawn([(1, 5)])
    camper = world.champions[1]
    camper.hp = 10
    Bot().take_turn()
    assert world.attacks() == [(0, int(camper))]
    assert not camper.is_alive()
    assert world.moves() == []  # nobody left to step out to


def test_hurt_on_spawn_with_no_heal_moves_out_of_an_awake_camps_reach_but_stays_on_spawn() -> None:
    """04plaza: on a spawn tile in a golem's range a champion got no healing for 60+ rounds (and kept it awake)."""
    world = on_spawn([(12, 5)], hp=600)
    world.add_camp_group([(4, 5)], kind=CampType.GOLEM).camps()[0].awake = True  # reaches spawn rows 0-10
    me = world.me_champion()
    b = Bot()
    b.take_turn()
    assert me.pos == Vec2(0, 5)  # first turn: wait for the heal
    world.round += 1
    world.act_as(me)
    b.take_turn()
    assert me.pos == Vec2(0, 6)  # no heal came (the fake never heals): towards spawn row 11, out of reach


def test_hurt_on_spawn_with_no_camp_in_reach_stays_put() -> None:
    world = on_spawn([(12, 5)], hp=600)
    world.add_camp_group([(9, 5)])
    me = world.me_champion()
    b = Bot()
    for _ in range(2):
        b.take_turn()
        world.round += 1
        world.act_as(me)
    assert me.pos == Vec2(0, 5)


def test_no_campers_means_normal_turn_on_spawn() -> None:
    world = on_spawn([(12, 5)])
    world.add_camp_group([(3, 5)])
    Bot().take_turn()
    assert world.me_champion().pos == Vec2(1, 5) or world.me_champion().pos.x == 1  # walked out to farm


def test_hurt_champion_does_not_start_a_fight_even_with_an_ally() -> None:
    world = lane(enemy_at=(8, 5), allies=[(4, 4)], hp=400)  # 44% health
    world.champions[-1].hp = world.champions[-1].max_hp = 900
    world.champions[-1].strength_value = 60.0  # a full-health Vendetta: not a fight that is clearly ours
    Bot().take_turn()
    assert world.me_champion().pos.x == 4  # backed off instead of chasing


def test_hurt_ally_does_not_count_towards_numbers() -> None:
    world = lane(enemy_at=(8, 5), allies=[(4, 4)])
    world.add_enemy((8, 6), hp=500)  # two against our two, but...
    ally = next(c for c in world.champions if c.team_value == 0 and c.pos == Vec2(4, 4))
    ally.hp = 30  # of 100
    Bot().take_turn()
    assert world.me_champion().pos.x == 4  # outnumbered: backed off


def test_never_chases_an_enemy_far_away() -> None:
    world = lane(enemy_at=(11, 5), allies=[(4, 4)])  # 6 tiles: beyond CHASE_RANGE
    Bot().take_turn()
    assert world.me_champion().pos.chebyshev_distance(Vec2(11, 5)) == 6


def test_backing_off_from_enemies_at_our_camp_gives_the_camp_up() -> None:
    """00anvil: Marcella stepped to her camp and back from the enemy guarding it for 500 rounds."""
    world = lane(enemy_at=(8, 5))
    world.add_enemy((9, 5), hp=500)  # two of them
    world.add_camp_group([(9, 6)], kind=CampType.GEM_CLUSTER)
    b = Bot()
    b.target, b.opened, b.target_round = 0, True, world.round
    b.camp_layout = None
    b.farm_camps()  # builds the layout; keeps the target
    world.actions.clear()
    b.take_turn()
    assert b.target is None
    assert b.avoid_until[0] > world.round


def test_too_hurt_to_fight_goes_home_instead_of_hovering() -> None:
    world = lane(enemy_at=(9, 5), hp=420)  # 47%: above the recall line, below the fight line
    world.champions[-1].hp = world.champions[-1].max_hp = 900
    world.champions[-1].strength_value = 40.0  # as strong as us and healthier: no fight to take
    world.add_camp_group([(13, 0)], kind=CampType.GEM_CLUSTER)
    b = Bot()
    b.take_turn()
    assert world.me_champion().pos.x == 4  # walks away while the enemy can still hit a recall
    assert world.recalls() == []
    world.champions[-1].alive = False  # out of sight now
    world.round += 1
    world.act_as(world.me_champion())
    b.take_turn()
    assert world.recalls() == []  # still heading home, on foot: four steps beat a five-turn recall
    assert world.me_champion().pos.x == 3


def test_melee_backing_off_swings_before_it_steps() -> None:
    """A melee champion backing off hits the enemy next to it first: after the step it is out of reach."""
    world = lane(enemy_at=(6, 5), hp=600)
    enemy = world.champions[-1]
    enemy.hp = enemy.max_hp = 900
    enemy.strength_value = 60.0
    world.add_enemy((7, 6), hp=900, strength=60)  # two strong ones: back off
    Bot().take_turn()
    assert world.attacks() == [(0, int(enemy))]
    assert world.me_champion().pos.x == 4


def test_retreat_does_not_walk_through_the_enemy() -> None:
    """Hurt, with a strong enemy between us and our spawn: the walk home goes around it, never next to it."""
    world = lane(enemy_at=(3, 5), hp=300)  # our spawn is the x = 0 column: the enemy stands in the way
    enemy = world.champions[-1]
    enemy.hp = enemy.max_hp = 900
    enemy.strength_value = 20.0  # (too soft to make the walk home hopeless)
    Bot().take_turn()
    assert world.me_champion().pos.chebyshev_distance(enemy.pos) >= 2


# ======================================================================= spawns next to each other (00reverse-spiral)


def touching_spawns(enemies: list[tuple[int, int]], **me: object) -> World:
    """Our spawn x 0-1, theirs x 2-3 (rows 3-7): me at (1, 5), the enemies on their own spawn."""
    world = World(width=14, height=12, vision_radius=8)
    for y in range(3, 8):
        for x in (0, 1):
            world.spawns[0].set(Vec2(x, y))
        for x in (2, 3):
            world.spawns[1].set(Vec2(x, y))
    stats: dict = {"hp": 900, "max_hp": 900, "strength": 40}
    stats.update(me)
    world.act_as(world.add_ally((1, 5), **stats))
    for enemy in enemies:
        world.add_enemy(enemy, hp=500)
    world.add_camp_group([(9, 5)])
    return world


def test_an_enemy_on_its_own_spawn_is_not_camping_ours() -> None:
    world = touching_spawns([(2, 5), (2, 6), (3, 5)])
    Bot().take_turn()
    assert world.me_champion().pos != Vec2(1, 5)  # goes out to farm instead of standing guard


def test_hit_every_turn_from_their_spawn_steps_out_of_reach_on_ours() -> None:
    world = touching_spawns([(2, 5)], hp=600)
    me = world.me_champion()
    b = Bot()
    b.spawn_health = 500.0  # on our spawn last turn too, and the heal didn't stick
    assert b.retreat() is True
    assert me.pos.x == 0 and me.pos.chebyshev_distance(Vec2(2, 5)) > 1  # out of the melee reach, still on spawn


def test_hit_every_turn_with_nowhere_safe_leaves_the_spawn() -> None:
    world = touching_spawns([(2, 3), (2, 5), (2, 7)], hp=600)
    for enemy in world.champions[1:]:
        enemy.range_value = 3  # ranged: they reach all of our spawn
    b = Bot()
    b.spawn_health = 500.0
    assert b.retreat() is False  # don't wait for a heal that never comes: take the turn


def test_too_hurt_from_their_spawn_stays_to_heal() -> None:
    world = touching_spawns([(2, 3), (2, 5), (2, 7)], hp=300)
    for enemy in world.champions[1:]:
        enemy.range_value = 3
    b = Bot()
    b.spawn_health = 500.0
    assert b.retreat() is True
