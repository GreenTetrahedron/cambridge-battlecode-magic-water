"""Low-health retreat: recall when safe, walk home when threatened, heal on spawn."""

from __future__ import annotations

from bot import Bot
from cambc import CampType, ItemType, Vec2, World


def hurt_world(hp: float, **kw: object) -> World:
    """Me at (8, 5) with ``hp`` of 100 health; our spawn is the left column."""
    world = World.from_ascii(
        """
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        S . . . . . . . . . . .
        """
    )
    world.champions.clear()
    world.act_as(world.add_ally((8, 5), hp=hp, max_hp=100, **kw))
    return world


def test_healthy_champion_does_not_recall() -> None:
    world = hurt_world(80)
    assert not Bot().retreat()
    assert world.recalls() == []


def test_low_health_and_safe_starts_a_recall() -> None:
    world = hurt_world(20)
    world.add_camp_group([(10, 5)])  # asleep: not a threat
    b = Bot()
    b.take_turn()
    assert world.recalls() == [0]
    assert world.moves() == [] and world.attacks() == []
    assert b.retreating


def test_recalling_blocks_every_action() -> None:
    world = hurt_world(20, recalling=True)
    world.add_enemy((9, 5))
    world.add_camp_group([(7, 5)])
    b = Bot()
    b.take_turn()
    assert world.actions == []
    assert b.retreating


def test_visible_enemy_means_walk_home_instead_of_recall() -> None:
    world = hurt_world(20)
    world.add_enemy((11, 5))
    Bot().take_turn()
    assert world.recalls() == []
    [(_, start, end)] = world.moves()
    assert end.x < start.x  # towards the spawn column


def test_awake_camp_nearby_means_walk_home_instead_of_recall() -> None:
    world = hurt_world(20)
    group = world.add_camp_group([(10, 5)], kind=CampType.WOLF)  # reaches 3 tiles
    for camp in group:
        camp.awake = True
    Bot().take_turn()
    assert world.recalls() == []
    assert world.attacks() == []  # never poke the camp while fleeing
    [(_, start, end)] = world.moves()
    assert end.x < start.x


def test_hurt_on_spawn_waits_to_heal() -> None:
    world = hurt_world(20)
    world.me_champion().pos = Vec2(0, 3)
    world.add_camp_group([(3, 3)])
    b = Bot()
    b.take_turn()
    assert world.actions == []
    assert b.retreating


def test_full_health_on_spawn_leaves() -> None:
    world = hurt_world(100)
    world.me_champion().pos = Vec2(0, 3)
    world.add_camp_group([(3, 3)])
    Bot().take_turn()
    assert len(world.moves()) == 1


def test_retreating_releases_our_camp_claim() -> None:
    world = hurt_world(20)
    world.shared[0] = 3  # we (rank 0) had claimed group 2
    b = Bot()
    b.target = 2
    b.take_turn()
    assert world.me_champion().recalling
    assert b.target is None and world.shared[0] == 0


def test_recalls_below_45_percent_like_mite() -> None:
    world = hurt_world(44)
    assert Bot().retreat() is True
    assert world.recalls() == [0]


def test_stays_out_at_46_percent() -> None:
    hurt_world(46)
    assert Bot().retreat() is False


def test_awake_camp_that_cannot_reach_us_does_not_stop_a_recall() -> None:
    world = hurt_world(20)
    for camp in world.add_camp_group([(11, 5)], kind=CampType.WOLF):  # reaches 3 tiles
        camp.awake = True
    world.me_champion().pos = Vec2(7, 5)  # 4 tiles from the wolf: out of its reach
    Bot().take_turn()
    assert world.recalls() == [0]


def test_far_enemy_does_not_stop_a_recall() -> None:
    world = World.from_ascii(" ".join("S" + "." * 19) + "\n" + " ".join("S" + "." * 19))
    world.act_as(world.add_ally((7, 1), hp=20, max_hp=100))
    world.add_enemy((19, 1))  # 12 tiles away: can't reach us before the recall lands
    Bot().take_turn()
    assert world.recalls() == [0]


def test_close_to_the_spawn_walks_instead_of_recalling() -> None:
    """04horseshoes: champions recalled a few tiles from the spawn and stood channelling for five turns."""
    world = hurt_world(20)
    world.me_champion().pos = Vec2(3, 5)  # three steps from the spawn column
    Bot().take_turn()
    assert world.recalls() == []
    assert world.me_champion().pos.x == 2


def test_home_emblem_shortens_the_walk_worth_taking() -> None:
    world = hurt_world(20)
    me = world.me_champion()
    me.pos = Vec2(4, 5)  # four steps: walk for a five-turn recall, recall for a three-turn one
    me.items[int(ItemType.HOME_EMBLEM_OF_HEALTH)] = 1
    Bot().take_turn()
    assert world.recalls() == [0]


def shopper_world(hp: float, gold: int) -> tuple[World, Bot]:
    """A gem cluster to farm, ``gold`` in the bag, and a bot past its first turn (the camp layout is read)."""
    world = hurt_world(hp)
    world.me_champion().gold = gold
    world.add_camp_group([(11, 1)])
    b = Bot()
    b.farm_camps()
    world.act_as(world.me_champion())
    return world, b


def test_some_gold_and_hurt_sends_us_home_to_heal_and_shop() -> None:
    world, b = shopper_world(60, 90)
    b.take_turn()
    assert world.recalls() == [0]
    assert b.retreating


def test_gold_and_healthy_keeps_farming() -> None:
    world, b = shopper_world(90, 300)
    b.take_turn()
    assert world.recalls() == []


def test_hurt_without_gold_keeps_farming() -> None:
    world, b = shopper_world(60, 60)
    b.take_turn()
    assert world.recalls() == []


def test_no_shopping_trip_while_capturing() -> None:
    world = hurt_world(60)
    world.me_champion().gold = 90
    world.add_camp_group([(8, 5)], kind=CampType.WOLF).set_reward_available()  # we stand on its tile
    b = Bot()
    b.farm_camps()
    world.act_as(world.me_champion())
    b.take_turn()
    assert world.recalls() == []


def awake_wolf_towards_home(world: World) -> None:
    """An awake wolf (range 3) at (6, 5), between us at (8, 5) and our spawn: it reaches x 3-9."""
    world.vision_radius = 8
    group = world.add_camp_group([(6, 5)], hp=1350, kind=CampType.WOLF)
    for camp in group._camps:
        camp.awake = True


def test_only_a_camp_in_the_way_steps_out_of_its_reach_then_recalls() -> None:
    """Walking straight home would cross the wolf's reach (Cassi died that way); camps don't chase, so one step
    out of reach and the recall is safe."""
    world = hurt_world(20)
    awake_wolf_towards_home(world)
    me = world.me_champion()
    b = Bot()
    for _ in range(2):  # two steps from 2 tiles away to 4, away from the wolf
        b.take_turn()
        world.round += 1
        world.act_as(me)
    assert me.pos.chebyshev_distance(Vec2(6, 5)) == 4  # just out of reach
    assert world.recalls() == []
    b.take_turn()
    assert world.recalls() == [0]


def test_with_an_enemy_near_walks_home_rather_than_out_of_camp_reach() -> None:
    """The nearest tile out of the camp's reach may be towards the enemy, and the enemy would cancel the recall."""
    world = hurt_world(20)
    awake_wolf_towards_home(world)
    world.add_enemy((11, 5), hp=500)
    me = world.me_champion()
    Bot().take_turn()
    assert me.pos.x == 7  # towards our spawn
    assert world.recalls() == []
