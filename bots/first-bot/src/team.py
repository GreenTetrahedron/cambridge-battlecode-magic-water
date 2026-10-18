"""Team coordination: roster, groups, shared-memory status/plans, builds, camp timers.

Shared memory (8 bytes), replacing the old camp-claim table:
  bytes 0..5  one status byte per body (index = position in roster())
              bits 0-1  0 unknown, 1 alive (field), 2 dead, 3 alive on our spawn
              bit  2    ready: gold covers the rest of the current emblem
              bit  3    has gems to deposit (>= threshold, or > 0 while depositing)
              bit  4    first emblem complete
              bits 5-7  gold // 40 (capped at 7) – used to pick who captures
  byte 6      plan of group 0 (or the merged group)
  byte 7      plan of group 1
Plan byte: 0 none, 1..PLAN_CAMP_MAX = camp group index + 1,
           PLAN_ALTAR_BASE + i = deposit at altar i, PLAN_RECALL = go home and shop.
"""
import cambc
from cambc import game_map

Team, Item = cambc.Team, cambc.ItemType

# ChampionType ints.
RYTH, VESPER, VENDETTA, CASSI, ISSAC, STELLAR, PRISM, MARCELLA, WILLOW, REN, VARG, TAVI = range(12)
NAMES = ('Ryth', 'Vesper', 'Vendetta', 'Cassi', 'Issac', 'Stellar', 'Prism',
         'Marcella', 'Willow', 'Ren', 'Varg', 'Tavi')

# ChampionDraft value -> bodies (ChampionType) it creates.
_DRAFT_BODIES = {0: (RYTH,), 1: (VESPER,), 2: (VENDETTA,), 3: (CASSI, ISSAC), 4: (STELLAR,),
                 5: (PRISM,), 6: (MARCELLA,), 7: (WILLOW,), 8: (REN,), 9: (VARG,), 10: (TAVI,)}

ST_UNKNOWN, ST_ALIVE, ST_DEAD, ST_SPAWN = 0, 1, 2, 3
BIT_READY, BIT_GEMS, BIT_EMBLEM1 = 1 << 2, 1 << 3, 1 << 4

PLAN_NONE, PLAN_RECALL = 0, 254
PLAN_CAMP_MAX = 229
PLAN_ALTAR_BASE = 230             # 230 + altar index (up to 24 altars)
_PLAN_BYTE = 6

SHARD_COST = 30
SHARDS_PER_EMBLEM = 5

# Build order per champion: (shard, emblem) for the first and second emblem.
# After both are done the second shard keeps being bought (stats stack).
_BUILDS = {
    TAVI: ((Item.POWER_SHARD_OF_STRENGTH, Item.POWER_EMBLEM_OF_STRENGTH),
           (Item.POWER_SHARD_OF_HEALTH, Item.POWER_EMBLEM_OF_HEALTH)),
    VESPER: ((Item.TREASURE_SHARD_OF_STRENGTH, Item.TREASURE_EMBLEM_OF_STRENGTH),
             (Item.DURABILITY_SHARD_OF_HEALTH, Item.DURABILITY_EMBLEM_OF_HEALTH)),
    VENDETTA: ((Item.POWER_SHARD_OF_HEALTH, Item.POWER_EMBLEM_OF_HEALTH),
               (Item.JUNGLE_SHARD_OF_STRENGTH, Item.JUNGLE_EMBLEM_OF_STRENGTH)),
    CASSI: ((Item.DURABILITY_SHARD_OF_HEALTH, Item.DURABILITY_EMBLEM_OF_HEALTH),
            (Item.POWER_SHARD_OF_FOCUS, Item.POWER_EMBLEM_OF_FOCUS)),
    ISSAC: ((Item.DURABILITY_SHARD_OF_HEALTH, Item.DURABILITY_EMBLEM_OF_HEALTH),
            (Item.POWER_SHARD_OF_STRENGTH, Item.POWER_EMBLEM_OF_STRENGTH)),
    WILLOW: ((Item.HOME_SHARD_OF_FOCUS, Item.HOME_EMBLEM_OF_FOCUS),
             (Item.DURABILITY_SHARD_OF_FOCUS, Item.DURABILITY_EMBLEM_OF_FOCUS)),
}
_DEFAULT_BUILD = ((Item.POWER_SHARD_OF_STRENGTH, Item.POWER_EMBLEM_OF_STRENGTH),
                  (Item.POWER_SHARD_OF_HEALTH, Item.POWER_EMBLEM_OF_HEALTH))


# ---------------------------------------------------------------- roster / groups

_roster = None


def roster():
    """Bodies (ChampionType ints) in pick order, from the draft memory."""
    global _roster
    if _roster is None:
        bodies = []
        try:
            mem = cambc.draft_memory
            size = mem[0] if len(mem) > 0 else 0
            for i in range(min(size, 5)):
                p = mem[1 + i] - 1
                if p >= 0:
                    bodies.extend(_DRAFT_BODIES.get(p, ()))
        except Exception:
            bodies = []
        me = int(cambc.me().champion_name())
        if me not in bodies:            # draft memory missing / pick randomised
            bodies.append(me)
        _roster = bodies[:6]
    return _roster


def my_index():
    return roster().index(int(cambc.me().champion_name()))


def base_groups():
    """Two groups of three with six bodies (C&I + Willow / Vendetta, Vesper, Tavi);
    otherwise everyone in one group."""
    bodies = roster()
    if len(bodies) == 6:
        first = [i for i, b in enumerate(bodies) if b in (CASSI, ISSAC, WILLOW)]
        second = [i for i in range(6) if i not in first]
        if len(first) == 3:
            return [first, second]
    return [list(range(len(bodies)))]


def read_status():
    data = bytearray(8)
    cambc.shared_memory.read(0, data)
    return data


def is_dead(byte):
    return (byte & 3) == ST_DEAD


def groups(status):
    """Live grouping. A group that drops below 3 living members merges into the other."""
    base = base_groups()
    if len(base) == 2:
        alive = [sum(1 for i in g if not is_dead(status[i])) for g in base]
        if min(alive) < 3:
            return [base[0] + base[1]]
    return base


def my_group(status):
    """(group slot 0/1, member indices) for this champion."""
    me = my_index()
    for slot, g in enumerate(groups(status)):
        if me in g:
            return slot, g
    return 0, [me]


def living(members, status):
    return [i for i in members if not is_dead(status[i])]


def leader(members, status):
    alive = living(members, status)
    return alive[0] if alive else members[0]


def read_plan(slot):
    return cambc.shared_memory[_PLAN_BYTE + slot]


def write_plan(slot, plan):
    if cambc.shared_memory[_PLAN_BYTE + slot] != plan:
        cambc.shared_memory[_PLAN_BYTE + slot] = plan


# ---------------------------------------------------------------- builds / status

def build():
    return _BUILDS.get(int(cambc.me().champion_name()), _DEFAULT_BUILD)


def stage():
    """(index of the current build stage, shard to buy, shards still needed)."""
    counts = cambc.me().item_count()
    stages = build()
    for i, (shard, emblem) in enumerate(stages):
        if counts[emblem] < 1:
            held = counts[shard] % SHARDS_PER_EMBLEM
            return i, shard, SHARDS_PER_EMBLEM - held
    shard = stages[-1][0]
    return len(stages), shard, SHARDS_PER_EMBLEM - counts[shard] % SHARDS_PER_EMBLEM


def first_emblem_done():
    counts = cambc.me().item_count()
    return counts[build()[0][1]] >= 1


def is_tavi():
    return int(cambc.me().champion_name()) == TAVI


def ready_to_shop():
    """Gold covers the rest of the current emblem. Tavi shops in the field: always ready."""
    if is_tavi():
        return True
    _, _, needed = stage()
    return cambc.me().gold_count() >= needed * SHARD_COST


def buy_items():
    """Buy shards for the current stage(s) with all the gold we have (spawn/dead/Tavi)."""
    me = cambc.me()
    for _ in range(4):
        _, shard, needed = stage()
        count = min(needed, me.gold_count() // SHARD_COST)
        if count <= 0 or not me.can_buy(shard, count):
            return
        me.buy(shard, count)


def write_status(has_gems):
    me = cambc.me()
    if not me.is_alive():
        byte = ST_DEAD
    elif game_map.spawn_region(Team.ALLY).is_set(me.position()):
        byte = ST_SPAWN
    else:
        byte = ST_ALIVE
    if ready_to_shop():
        byte |= BIT_READY
    if has_gems:
        byte |= BIT_GEMS
    if first_emblem_done():
        byte |= BIT_EMBLEM1
    byte |= min(7, me.gold_count() // 40) << 5
    idx = my_index()
    if cambc.shared_memory[idx] != byte:
        cambc.shared_memory[idx] = byte


def gold_bucket(byte):
    return byte >> 5


# ---------------------------------------------------------------- camp timers

class CampMemory:
    """When each camp group is next alive, from what this champion has seen.
    Unseen groups are assumed alive."""

    def __init__(self):
        self.groups = list(game_map.camp_groups())
        self.ready_at = [0] * len(self.groups)
        self.reward = [False] * len(self.groups)
        self.kinds = [int(g.camps()[0].kind()) if len(g) else -1 for g in self.groups]
        self.centres = []
        for g in self.groups:
            tiles = g.spawn_tiles().positions()
            self.centres.append(tiles[0])

    def update(self):
        visible = cambc.vision.visible_tiles()
        rnd = cambc.round_number()
        for i, g in enumerate(self.groups):
            if (g.spawn_tiles() & visible).is_empty():
                continue
            try:
                state = g.state()
            except cambc.Error:
                continue
            if isinstance(state, game_map.CampGroupRespawning):
                self.ready_at[i] = rnd + state.timer
                self.reward[i] = False
            elif isinstance(state, game_map.CampGroupRewardAvailable):
                self.ready_at[i] = rnd
                self.reward[i] = True
            else:
                self.ready_at[i] = rnd
                self.reward[i] = False

    def available(self, i):
        return self.ready_at[i] <= cambc.round_number()


# Camp kinds (CampType ints).
WOLF, ELK, GEM_CLUSTER, GOLD_CLUSTER, MONOLITH = range(5)


_spawn_centres = None


def spawn_centres():
    global _spawn_centres
    if _spawn_centres is None:
        res = []
        for team in (Team.ALLY, Team.ENEMY):
            tiles = game_map.spawn_region(team).positions()
            x = sum(p.x for p in tiles) // len(tiles)
            y = sum(p.y for p in tiles) // len(tiles)
            res.append(cambc.Vec2(x, y))
        _spawn_centres = tuple(res)
    return _spawn_centres


def on_our_half(pos):
    ours, theirs = spawn_centres()
    return pos.chebyshev_distance(ours) <= pos.chebyshev_distance(theirs)


_altars = None


def altars():
    """Altar positions in a fixed order shared by every champion."""
    global _altars
    if _altars is None:
        _altars = sorted(game_map.altars().positions(), key=lambda p: (p.x, p.y))[:24]
    return _altars


def is_deposit_plan(plan):
    return PLAN_ALTAR_BASE <= plan < PLAN_ALTAR_BASE + len(altars())
