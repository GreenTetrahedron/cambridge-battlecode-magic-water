"""Pure-Python stand-in for the Cambridge Battlecode engine, used only by tests.

The real ``cambc`` package needs the native ``_cambc`` module, which only exists
inside the engine's WASI sandbox. This fake copies the engine's observable rules
so bot code can be unit-tested on a normal Python interpreter.

Every rule marked ``[measured]`` was checked against the real engine by the probe
bot in ``tests/contract/probe_bot``; ``tests/contract/test_engine_contract.py``
re-checks them, so if the engine changes, that test fails and this file must be
updated.

The fake is deliberately *strict*: wherever the engine raises (moving onto an
occupied tile, reading a unit out of vision, attacking out of range, ...) the
fake raises the same ``cambc.Error``. Tests therefore catch the crashes that
would otherwise only show up as ``bot error:`` lines in a real match.

Coordinates: ``Vec2(x, y)``; bitboards are row-major (y ascending, then x).
"""

from __future__ import annotations

from array import array
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, ClassVar, Union

UNREACHED = 65535  # [measured] DistanceField value for unvisited tiles and walls
SHARED_MEMORY_SIZE = 8  # [measured]


# --------------------------------------------------------------------------- errors


class Error(Exception):
    """Mirror of ``cambc.Error``: engine failures raise this."""

    def __init__(self, code: int = 0, message: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self) -> str:
        return self.message


NOT_IN_VISION = "Unit is not in vision."  # [measured] exact engine message


class StopSimulation(Exception):
    """Raised by ``end_turn`` once ``World.turn_limit`` turns have passed.

    Lets tests drive ``main()``'s infinite loop for a fixed number of turns.
    """


# --------------------------------------------------------------------------- Vec2


class Vec2:
    __slots__ = ("_x", "_y")

    NORTH: Vec2
    NORTH_EAST: Vec2
    EAST: Vec2
    SOUTH_EAST: Vec2
    SOUTH: Vec2
    SOUTH_WEST: Vec2
    WEST: Vec2
    NORTH_WEST: Vec2

    def __init__(self, x: int, y: int) -> None:
        self._x = int(x)
        self._y = int(y)

    @property
    def x(self) -> int:
        return self._x

    @property
    def y(self) -> int:
        return self._y

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Vec2) and self._x == other._x and self._y == other._y

    def __hash__(self) -> int:
        return hash((self._x, self._y))

    def __repr__(self) -> str:
        return f"Vec2({self._x}, {self._y})"

    def __add__(self, other: Vec2) -> Vec2:
        return Vec2(self._x + other._x, self._y + other._y)

    def __sub__(self, other: Vec2) -> Vec2:
        return Vec2(self._x - other._x, self._y - other._y)

    def __mul__(self, n: int) -> Vec2:
        return Vec2(self._x * n, self._y * n)

    __rmul__ = __mul__

    def __floordiv__(self, n: int) -> Vec2:
        return Vec2(self._x // n, self._y // n)

    def __neg__(self) -> Vec2:
        return Vec2(-self._x, -self._y)

    def __pos__(self) -> Vec2:
        return self

    def dot(self, other: Vec2) -> int:
        return self._x * other._x + self._y * other._y

    def cross(self, other: Vec2) -> int:
        return self._x * other._y - self._y * other._x

    def length_squared(self) -> int:
        return self._x * self._x + self._y * self._y

    def chebyshev_distance(self, other: Vec2) -> int:
        return max(abs(self._x - other._x), abs(self._y - other._y))


Vec2.NORTH, Vec2.NORTH_EAST, Vec2.EAST, Vec2.SOUTH_EAST = Vec2(0, 1), Vec2(1, 1), Vec2(1, 0), Vec2(1, -1)
Vec2.SOUTH, Vec2.SOUTH_WEST, Vec2.WEST, Vec2.NORTH_WEST = Vec2(0, -1), Vec2(-1, -1), Vec2(-1, 0), Vec2(-1, 1)
_DIRECTIONS = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)]


# --------------------------------------------------------------------------- Bitboard


class Bitboard:
    """Map-sized tile set stored as a Python int (bit ``y * width + x``)."""

    __slots__ = ("_w", "_h", "_bits")

    def __init__(self) -> None:
        world = current_world()
        self._w = world.width
        self._h = world.height
        self._bits = 0

    # -- helpers
    def _full(self) -> int:
        return (1 << (self._w * self._h)) - 1

    def _index(self, position: Vec2) -> int:
        if not (0 <= position.x < self._w and 0 <= position.y < self._h):
            raise Error(96, "Position is outside the map.")  # [measured] raises cambc.Error
        return position.y * self._w + position.x

    def _new(self, bits: int) -> Bitboard:
        out = Bitboard.__new__(Bitboard)
        out._w, out._h, out._bits = self._w, self._h, bits
        return out

    @classmethod
    def from_positions(cls, positions: Iterable[Vec2]) -> Bitboard:
        """Test helper (not in the real API)."""
        board = cls()
        for p in positions:
            board.set(p)
        return board

    # -- operators [measured: &=, |= mutate and return the same object; & | make new boards]
    def __eq__(self, other: object) -> bool:
        return isinstance(other, Bitboard) and self._bits == other._bits

    __hash__ = None  # type: ignore[assignment]  # mutable, like the native board

    def __invert__(self) -> Bitboard:
        return self._new(~self._bits & self._full())

    def __and__(self, other: Bitboard) -> Bitboard:
        return self._new(self._bits & other._bits)

    def __or__(self, other: Bitboard) -> Bitboard:
        return self._new(self._bits | other._bits)

    def __xor__(self, other: Bitboard) -> Bitboard:
        return self._new(self._bits ^ other._bits)

    def __iand__(self, other: Bitboard) -> Bitboard:
        self._bits &= other._bits
        return self

    def __ior__(self, other: Bitboard) -> Bitboard:
        self._bits |= other._bits
        return self

    def __ixor__(self, other: Bitboard) -> Bitboard:
        self._bits ^= other._bits
        return self

    def __repr__(self) -> str:
        return f"Bitboard({[(p.x, p.y) for p in self.positions()]})"

    # -- queries
    def copy(self) -> Bitboard:
        return self._new(self._bits)

    def width(self) -> int:
        return self._w

    def height(self) -> int:
        return self._h

    def is_set(self, position: Vec2) -> bool:
        return bool(self._bits >> self._index(position) & 1)

    def set(self, position: Vec2, value: bool = True) -> None:
        bit = 1 << self._index(position)
        self._bits = self._bits | bit if value else self._bits & ~bit

    def toggle(self, position: Vec2) -> None:
        self._bits ^= 1 << self._index(position)

    def clear(self) -> None:
        self._bits = 0

    def fill(self) -> None:
        self._bits = self._full()

    def is_empty(self) -> bool:
        return self._bits == 0

    def count(self) -> int:
        return self._bits.bit_count()

    def _indices(self) -> Iterator[int]:
        bits = self._bits
        while bits:
            low = bits & -bits
            yield low.bit_length() - 1
            bits ^= low

    def positions(self) -> list[Vec2]:
        """Row-major order: y ascending, then x ascending. [measured]"""
        w = self._w
        return [Vec2(i % w, i // w) for i in self._indices()]

    def print(self) -> None:
        for y in range(self._h):
            print("".join("#" if self._bits >> (y * self._w + x) & 1 else "." for x in range(self._w)))

    # -- drawing
    def draw_chebyshev(self, center: Vec2, radius: float) -> None:
        """Square of half-width floor(radius), clipped to the map. [measured: 1.5 -> 3x3]"""
        r = int(radius)
        for y in range(max(0, center.y - r), min(self._h, center.y + r + 1)):
            for x in range(max(0, center.x - r), min(self._w, center.x + r + 1)):
                self._bits |= 1 << (y * self._w + x)

    def draw_circle(self, center: Vec2, radius: float) -> None:
        r = int(radius)
        for y in range(max(0, center.y - r), min(self._h, center.y + r + 1)):
            for x in range(max(0, center.x - r), min(self._w, center.x + r + 1)):
                if (x - center.x) ** 2 + (y - center.y) ** 2 <= radius * radius:
                    self._bits |= 1 << (y * self._w + x)

    def reachable_tiles(
        self, origin: Vec2, distance: int, frontier: Bitboard | None = None, scratch: Bitboard | None = None
    ) -> Bitboard:
        """8-way flood fill treating this board as walls.

        [measured] includes ``origin``; returns an empty board if ``origin`` is a wall.
        """
        out = self._new(0)
        start = self._index(origin)
        if self._bits >> start & 1:
            return out
        seen = {start}
        layer = [start]
        for _ in range(distance):
            nxt = []
            for i in layer:
                for j in _neighbours(i, self._w, self._h):
                    if j not in seen and not self._bits >> j & 1:
                        seen.add(j)
                        nxt.append(j)
            layer = nxt
        for i in seen:
            out._bits |= 1 << i
        return out


def _neighbours(i: int, w: int, h: int) -> Iterator[int]:
    x, y = i % w, i // w
    for dx, dy in _DIRECTIONS:
        nx, ny = x + dx, y + dy
        if 0 <= nx < w and 0 <= ny < h:
            yield ny * w + nx


# --------------------------------------------------------------------------- DistanceField


class DistanceField:
    """8-way BFS distances. Fresh fields read 0; after a search unvisited tiles read 65535. [measured]"""

    def __init__(self) -> None:
        world = current_world()
        self._w, self._h = world.width, world.height
        self._values = [0] * (self._w * self._h)

    def width(self) -> int:
        return self._w

    def height(self) -> int:
        return self._h

    def copy(self) -> DistanceField:
        out = DistanceField.__new__(DistanceField)
        out._w, out._h, out._values = self._w, self._h, list(self._values)
        return out

    def __eq__(self, other: object) -> bool:
        return isinstance(other, DistanceField) and self._values == other._values

    def _index(self, position: Vec2) -> int:
        if not (0 <= position.x < self._w and 0 <= position.y < self._h):
            raise Error(96, "Position is outside the map.")
        return position.y * self._w + position.x

    def get(self, position: Vec2) -> int:
        return self._values[self._index(position)]

    def set(self, position: Vec2, value: int) -> None:
        self._values[self._index(position)] = value

    def export_linear_buffer(self) -> memoryview:
        """Row-major, one 16-bit value per tile: the engine returns a memoryview of format "H". [measured]"""
        return memoryview(array("H", self._values))

    def compute(self, walls: Bitboard, roots: Bitboard, visited: Bitboard, max_distance: int = UNREACHED - 1) -> None:
        _check_no_alias(walls, roots, visited)
        self._search(walls, roots, None, visited, max_distance)

    def compute_to(
        self,
        walls: Bitboard,
        roots: Bitboard,
        destinations: Bitboard,
        visited: Bitboard,
        max_distance: int = UNREACHED - 1,
    ) -> None:
        """Search from ``roots`` until *every* destination is visited.

        [measured] Rules copied from the engine:
        * passing the same Bitboard object twice raises Error;
        * roots inside ``walls`` are ignored;
        * ``visited`` is cleared first;
        * the search finishes whole distance layers, then stops once all
          destinations are visited (an empty destination set stops after layer 0);
          unreachable destinations make it explore everything reachable.
        """
        _check_no_alias(walls, roots, destinations, visited)
        self._search(walls, roots, destinations, visited, max_distance)

    def _search(
        self, walls: Bitboard, roots: Bitboard, destinations: Bitboard | None, visited: Bitboard, max_distance: int
    ) -> None:
        w, h = self._w, self._h
        values = self._values
        for i in range(len(values)):
            values[i] = UNREACHED
        visited.clear()
        wall_bits = walls._bits
        dest_bits = destinations._bits if destinations is not None else None
        layer = [i for i in roots._indices() if not wall_bits >> i & 1]
        seen_bits = 0
        for i in layer:
            values[i] = 0
            seen_bits |= 1 << i
        distance = 0
        while layer:
            if dest_bits is not None and dest_bits & ~seen_bits == 0:
                break
            if distance >= max_distance:
                break
            distance += 1
            nxt = []
            for i in layer:
                for j in _neighbours(i, w, h):
                    if not (seen_bits >> j & 1) and not (wall_bits >> j & 1):
                        seen_bits |= 1 << j
                        values[j] = distance
                        nxt.append(j)
            layer = nxt
        visited._bits = seen_bits


def _check_no_alias(*boards: Bitboard) -> None:
    ids = [id(b) for b in boards]
    if len(set(ids)) != len(ids):
        raise Error(90, "Invalid metadata, alignment, overlap or argument.")  # [measured]


# --------------------------------------------------------------------------- enums


class Team:
    """Relative team. At runtime the real SDK uses plain ints too."""

    ALLY = 0
    ENEMY = 1

    @staticmethod
    def opponent(team: int) -> int:
        return 1 - team


class ChampionDraft(IntEnum):
    """Draft pick ids, copied from the SDK."""

    RYTH = 0
    VESPER_VALE = 1
    VENDETTA = 2
    CASSI_AND_ISSAC = 3
    STELLAR = 4
    PRISM = 5
    MARCELLA = 6
    WILLOW = 7
    REN = 8
    VARG = 9
    TAVI = 10
    HEART_OF_RUIN = 11


class ChampionType(IntEnum):
    """Champion bodies, copied from the SDK (Cassi and Issac are separate)."""

    RYTH = 0
    VESPER_VALE = 1
    VENDETTA = 2
    CASSI = 3
    ISSAC = 4
    STELLAR = 5
    PRISM = 6
    MARCELLA = 7
    WILLOW = 8
    REN = 9
    VARG = 10
    TAVI = 11
    HEART_OF_RUIN = 12


class CampType(IntEnum):
    """Neutral camp types, copied from the SDK."""

    WOLF = 0
    ELK = 1
    GEM_CLUSTER = 2
    GOLD_CLUSTER = 3
    MONOLITH = 4
    GOLEM = 5


# Same order as the SDK: per family, shard/emblem for Strength, Focus, Health (6 items per family).
_ITEM_FAMILIES = (
    "MONSTER", "POWER", "DURABILITY", "TREASURE", "JUNGLE", "HOME", "BRUISER",
    "TRIBUTE", "CAPTURE", "PROSPECTOR", "HUNTER", "SKIRMISH", "GREED", "COLLECTORS",
)  # fmt: skip
_ITEM_NAMES = tuple(
    f"{family}_{part}_OF_{stat}"
    for family in _ITEM_FAMILIES
    for stat in ("STRENGTH", "FOCUS", "HEALTH")
    for part in ("SHARD", "EMBLEM")
)
SHARD_COST = 30  # [measured] for strength shards; GameRules says every shard costs 30
ITEM_COSTS = {i: SHARD_COST for i, name in enumerate(_ITEM_NAMES) if "_SHARD_" in name}


def combine_count(item: int) -> int:
    """Shards that combine into the item's emblem (GameRules: 5, or 25 for Greed)."""
    return 25 if _ITEM_NAMES[item].startswith("GREED") else 5


class ItemType(int):
    """Item ids; members are set from _ITEM_NAMES below (e.g. ItemType.JUNGLE_SHARD_OF_FOCUS)."""

    COUNT = len(_ITEM_NAMES)

    def __repr__(self) -> str:
        return f"ItemType.{_ITEM_NAMES[self]}"

    @property
    def name(self) -> str:
        return _ITEM_NAMES[self]

    def cost(self) -> int:
        return ITEM_COSTS[int(self)]


for _i, _n in enumerate(_ITEM_NAMES):
    setattr(ItemType, _n, ItemType(_i))


class ConsumableType(int):
    """Consumable ids. [measured in replays] the engine's purchase records use 0 for the crystal, 2 for the lock."""

    COUNT = 3
    TP_CRYSTAL: ClassVar[ConsumableType]
    ALTAR_LOCK: ClassVar[ConsumableType]

    def __repr__(self) -> str:
        return f"ConsumableType.{self.name}"

    @property
    def name(self) -> str:
        return {0: "TP_CRYSTAL", 2: "ALTAR_LOCK"}.get(int(self), "UNKNOWN")

    def cost(self) -> int:
        return 10  # GameRules: every consumable costs 10 gold

    def carry_limit(self) -> int:
        return 1


ConsumableType.TP_CRYSTAL = ConsumableType(0)
ConsumableType.ALTAR_LOCK = ConsumableType(2)
ALTAR_LOCK_HITS = 5  # GameRules: five basic attacks remove a lock
ALTAR_LOCK_RANGE = 2
TELEPORT_RANGE = 3
TELEPORT_TURNS = 3


# --------------------------------------------------------------------------- shared memory


class SharedMemoryBuffer:
    """8 team bytes. [measured] index outside 0..7 -> IndexError; value outside 0..255 -> ValueError."""

    @staticmethod
    def size() -> int:
        return SHARED_MEMORY_SIZE

    def __len__(self) -> int:
        return SHARED_MEMORY_SIZE

    def __getitem__(self, offset: int) -> int:
        if offset < 0 or offset >= SHARED_MEMORY_SIZE:
            raise IndexError("shared memory access outside buffer")
        return current_world().shared[offset]

    def __setitem__(self, offset: int, value: int) -> None:
        if offset < 0 or offset >= SHARED_MEMORY_SIZE:
            raise IndexError("shared memory access outside buffer")
        if not 0 <= value <= 255:
            raise ValueError("byte must be in range(0, 256)")
        current_world().shared[offset] = value

    def write(self, offset: int, data: Union[bytes, bytearray, memoryview]) -> None:
        data = bytes(data)
        _check_shared_range(offset, len(data))
        current_world().shared[offset : offset + len(data)] = data

    def read(self, offset: int, out: Union[bytearray, memoryview]) -> None:
        n = memoryview(out).nbytes
        _check_shared_range(offset, n)
        out[:] = current_world().shared[offset : offset + n]


def _check_shared_range(offset: int, length: int) -> None:
    if offset < 0 or offset > SHARED_MEMORY_SIZE or length > SHARED_MEMORY_SIZE - offset:
        raise IndexError("shared memory access outside buffer")


DRAFT_MEMORY_SIZE = 1024  # GameRules


class DraftMemoryBuffer:
    def submit(self, data: Union[bytes, bytearray, memoryview]) -> None:
        # [assumed, not measured] the engine refuses more than 1,024 bytes (its error list has
        # INVALID_ACTION_MEMORY_BAD_RANGE); being strict here makes tests catch an oversized plan.
        if len(data) > DRAFT_MEMORY_SIZE:
            raise Error(19, "Draft memory write out of range.")
        # [measured] champions read it back padded with zeros to the full 1,024 bytes.
        current_world().draft_memory = bytes(data) + bytes(DRAFT_MEMORY_SIZE - len(data))

    def __bytes__(self) -> bytes:
        return current_world().draft_memory

    def __len__(self) -> int:
        return len(current_world().draft_memory)

    def __getitem__(self, offset: int) -> int:
        return current_world().draft_memory[offset]

    def is_empty(self) -> bool:
        return not current_world().draft_memory


# --------------------------------------------------------------------------- units


@dataclass
class ChampionStats:
    base_move_speed: int = 1


class Unit:
    """Shared visibility rules: live stats need vision. [measured]"""

    _world: World
    id: int
    pos: Vec2
    hp: float
    max_hp: float
    strength_value: float
    range_value: int

    def __index__(self) -> int:
        return self.id

    def __int__(self) -> int:
        return self.id

    def _alive(self) -> bool:
        raise NotImplementedError

    def is_visible(self) -> bool:
        world = self._world
        if world.me_id is not None and self is world.me_champion():
            return True
        return self._alive() and world.visible_tiles().is_set(self.pos)

    def _require_visible(self) -> None:
        if not self.is_visible():
            raise Error(97, NOT_IN_VISION)

    def position(self) -> Vec2:
        self._require_visible()
        return self.pos

    def health(self) -> float:
        self._require_visible()
        return self.hp

    def max_health(self) -> float:
        self._require_visible()
        return self.max_hp

    def strength(self) -> float:
        self._require_visible()
        return self.strength_value

    def focus(self) -> float:
        self._require_visible()
        return self.focus_value

    def attack_range(self) -> int:
        self._require_visible()
        return self.range_value

    def attack_tiles(self) -> Bitboard:
        """Chebyshev square of the attack range (engine also removes some tiles; good enough here)."""
        tiles = Bitboard()
        tiles.draw_chebyshev(self.position(), self.range_value)
        return tiles


class BuffCollection:
    """The only buff the bot checks so far: stun."""

    def __init__(self, stun: bool = False) -> None:
        self.stun = stun

    def has_stun(self) -> bool:
        return self.stun


# --------------------------------------------------------------------------- abilities
# Field values [measured] on 00expanse (see the casting probe in the casting tests' docstring).


@dataclass
class AbilityAttackReset:
    max_cooldown: int = 8
    exclusive_with_movement: bool = False
    enhanced_attack: bool = False


@dataclass
class AbilityDamage:
    max_cooldown: int = 8
    exclusive_with_movement: bool = True
    range: float = 4.0
    modifier: float = 2.0


@dataclass
class AbilityAoeDamage:
    max_cooldown: int = 8
    exclusive_with_movement: bool = True
    range: float = 4.0
    modifier: float = 1.0
    radius: float = 1.0
    duration: int = 0


@dataclass
class AbilityCc:
    max_cooldown: int = 8
    exclusive_with_movement: bool = False
    range: float = 4.0
    modifier: float = 0.0
    duration: int = 1


@dataclass
class AbilityHeal:
    max_cooldown: int = 8
    exclusive_with_movement: bool = False
    range: float = 4.0
    modifier: float = 3.0


@dataclass
class AbilityDash:
    max_cooldown: int = 8
    exclusive_with_movement: bool = False
    range: float = 2.0
    radius: float = 0.0
    modifier: float = 0.0
    duration: int = 0


@dataclass
class AbilityShield:
    max_cooldown: int = 8
    exclusive_with_movement: bool = False
    range: float = 4.0
    modifier: float = 1.5
    duration: int = 5


AbilityInfo = Union[
    AbilityAttackReset, AbilityDamage, AbilityAoeDamage, AbilityCc, AbilityHeal, AbilityDash, AbilityShield
]


def _kit(kind: int) -> tuple:
    """Both ability slots of a champion type (GameRules roster; drafted champions [measured])."""
    T = ChampionType
    kits: dict[int, tuple] = {
        T.VESPER_VALE: (AbilityAttackReset(), AbilityDash()),
        T.VENDETTA: (AbilityAttackReset(), AbilityDash()),
        T.ISSAC: (AbilityAttackReset(), AbilityDash()),
        T.HEART_OF_RUIN: (AbilityShield(modifier=1.5), AbilityDash(radius=1.0, modifier=1.5, duration=1)),
        T.MARCELLA: (AbilityAttackReset(enhanced_attack=True), AbilityDamage(modifier=2.0)),
        T.CASSI: (AbilityDamage(modifier=2.0), AbilityCc()),
        T.PRISM: (AbilityCc(exclusive_with_movement=True, modifier=1.5), AbilityAoeDamage(modifier=1.0)),
        T.STELLAR: (AbilityDamage(modifier=2.0), AbilityAoeDamage(modifier=1.4)),
        T.TAVI: (AbilityAttackReset(), AbilityCc(exclusive_with_movement=True, modifier=1.6)),
        T.WILLOW: (AbilityHeal(modifier=3.0), AbilityAttackReset()),
        T.REN: (AbilityCc(exclusive_with_movement=True, modifier=1.1), AbilityDash()),
        T.VARG: (AbilityAttackReset(), AbilityShield(modifier=2.5)),
        T.RYTH: (AbilityAoeDamage(modifier=1.0, duration=1), AbilityAttackReset()),
    }
    return kits[kind]


class Ability:
    """One ability slot. Casting rules [measured]: one cast per turn; a dash moves without using the walk;
    a spell that excludes walking ends the walk for the turn; an attack reset gives the attack back;
    a reset has no casting range (valid_tiles raises ValueError); a bad dash tile raises Error."""

    def __init__(self, owner: Champion, slot: int, info: AbilityInfo) -> None:
        self._owner = owner
        self._slot = slot
        self._info: Any = info  # one of the Ability* payloads; their fields differ by kind

    def slot(self) -> int:
        return self._slot

    def info(self, kind: object = None) -> AbilityInfo:
        return self._info

    def cooldown(self) -> int:
        return self._owner.cooldowns[self._slot]

    def is_ready(self) -> bool:
        return self.cooldown() == 0

    def is_on_cooldown(self) -> bool:
        return self.cooldown() > 0

    def is_attack_reset(self) -> bool:
        return isinstance(self._info, AbilityAttackReset)

    def is_damage(self) -> bool:
        return isinstance(self._info, AbilityDamage)

    def is_aoe_damage(self) -> bool:
        return isinstance(self._info, AbilityAoeDamage)

    def is_cc(self) -> bool:
        return isinstance(self._info, AbilityCc)

    def is_heal(self) -> bool:
        return isinstance(self._info, AbilityHeal)

    def is_dash(self) -> bool:
        return isinstance(self._info, AbilityDash)

    def is_shield(self) -> bool:
        return isinstance(self._info, AbilityShield)

    def damage_amount(self, target: object = None) -> float:
        return getattr(self._info, "modifier", 0.0) * self._owner.focus_value if not self.is_shield() else 0.0

    def shield_amount(self, target: object = None) -> float:
        return self._info.modifier * self._owner.focus_value if self.is_shield() else 0.0

    def valid_tiles(self) -> Bitboard:
        if self.is_attack_reset():
            raise ValueError("ability has no casting range")  # [measured]
        tiles = Bitboard()
        tiles.draw_chebyshev(self._owner.pos, int(self._info.range))
        return tiles

    def use(self, target: object = None) -> bool:
        owner = self._owner
        owner._require_self()
        world = owner._world
        if not owner.can_cast():
            raise Error(26, "Champion cannot cast.")
        if not self.is_ready():
            raise Error(28, "Ability is on cooldown.")
        info = self._info
        if self.is_attack_reset():
            owner.attacked = False
            if info.enhanced_attack:
                owner.enhanced = True
        elif self.is_shield():
            owner.shield += self.shield_amount()
        elif self.is_dash():
            if not isinstance(target, Vec2):
                raise Error(32, "Bad dash destination.")
            blocked = world.blocked_for_me()
            if blocked.is_set(target):
                raise Error(22, "Known occupied destination.")
            paths = (blocked & ~world.holes).reachable_tiles(owner.pos, int(info.range)) & ~world.holes
            if not paths.is_set(target):
                raise Error(38, "Destination is unreachable within movement range.")  # [measured]
            owner.pos = target
            if info.radius > 0:
                for unit in world.units_near(target, int(info.radius), owner.team_value):
                    world.hurt(unit, self.damage_amount(), stun=info.duration > 0)
        elif self.is_aoe_damage():
            if not isinstance(target, Vec2) or owner.pos.chebyshev_distance(target) > info.range:
                raise Error(31, "Out of range.")
            for unit in world.units_near(target, int(info.radius), owner.team_value):
                world.hurt(unit, self.damage_amount(), stun=info.duration > 0)
        elif self.is_heal():
            if not isinstance(target, Champion) or target.team_value != owner.team_value or target is owner:
                raise Error(30, "Bad target.")
            target.hp = min(target.max_hp, target.hp + self.damage_amount())
        else:  # damage / cc on a unit
            if not isinstance(target, Unit) or not target.is_visible():
                raise Error(97, NOT_IN_VISION)
            if owner.pos.chebyshev_distance(target.pos) > info.range:
                raise Error(31, "Out of range.")
            if isinstance(target, Champion) and target.team_value == owner.team_value:
                raise Error(30, "Bad target.")
            world.hurt(target, self.damage_amount(), stun=self.is_cc())
        if info.exclusive_with_movement:
            owner.moved = True
        owner.cast = True
        owner.cooldowns[self._slot] = info.max_cooldown
        world.actions.append(("cast", owner.id, self._slot, target))
        return True


class Consumable:
    """One consumable slot of a champion (``me.consumables()[int(kind)]``)."""

    def __init__(self, owner: Champion, kind: ConsumableType) -> None:
        self._owner = owner
        self._kind = kind

    def kind(self) -> ConsumableType:
        return self._kind

    def count(self) -> int:
        self._owner._require_visible()
        return self._owner.consumable_counts.get(int(self._kind), 0)

    def use(self, destination: Vec2 | None = None) -> bool:
        owner, world = self._owner, self._owner._world
        owner._require_self()
        if self.count() < 1:
            raise Error(61, "Consumable is not owned.")
        if owner.submitting or owner.recalling or owner.stunned or not owner.alive or owner.teleporting:
            raise Error(33, "Champion cannot act.")
        if destination is None:
            raise Error(5, "A destination is required.")
        if self._kind == ConsumableType.ALTAR_LOCK:
            if not world.altars.is_set(destination):
                raise Error(118, "Not an altar.")
            if owner.pos.chebyshev_distance(destination) > ALTAR_LOCK_RANGE:
                raise Error(119, "Altar is out of range.")
            if destination in world.altar_locks:
                raise Error(120, "Altar is already locked.")
            world.altar_locks[destination] = [owner.team_value, ALTAR_LOCK_HITS]
            for champion in world.champions:  # a new lock cancels the tributes under way at that altar
                if champion.submitting and champion.pos.chebyshev_distance(destination) <= 1:
                    champion.submitting = False
            world.actions.append(("lock", owner.id, destination))
        else:
            if owner.pos.chebyshev_distance(destination) > TELEPORT_RANGE:
                raise Error(82, "Teleport out of range.")
            if not world.in_bounds(destination) or world.blocked_for_me().is_set(destination):
                raise Error(82, "Invalid teleport destination.")
            owner.teleporting = True
            world.teleports.set(destination)
            world.actions.append(("teleport", owner.id, destination))
        owner.consumable_counts[int(self._kind)] -= 1
        return True


class Champion(Unit):
    def __init__(self, world: World, cid: int, team: int, pos: Vec2, **kw: object) -> None:
        self._world = world
        self.id = cid
        self.team_value = team
        self.pos = pos
        self.hp = float(kw.pop("hp", 100))  # type: ignore[arg-type]
        self.max_hp = float(kw.pop("max_hp", self.hp))  # type: ignore[arg-type]
        self.strength_value = float(kw.pop("strength", 10))  # type: ignore[arg-type]
        self.focus_value = float(kw.pop("focus", 100))  # type: ignore[arg-type]
        self.range_value = int(kw.pop("attack_range", 1))  # type: ignore[arg-type]
        self.move_speed = int(kw.pop("move_speed", 1))  # type: ignore[arg-type]
        self.alive = bool(kw.pop("alive", True))
        self.gems = int(kw.pop("gems", 0))  # type: ignore[arg-type]
        self.gold = int(kw.pop("gold", 0))  # type: ignore[arg-type]
        self.submitting = bool(kw.pop("submitting", False))
        self.recalling = bool(kw.pop("recalling", False))
        self.stunned = bool(kw.pop("stunned", False))
        self.kind_value = ChampionType(kw.pop("kind", ChampionType.VESPER_VALE))  # type: ignore[arg-type]
        self.ward_cd = int(kw.pop("ward_cooldown", 0))  # type: ignore[arg-type]
        self.wards: list[Vec2] = []
        self.items: dict[int, int] = {}
        self.consumable_counts: dict[int, int] = {}
        if kw.pop("lock", False):
            self.consumable_counts[int(ConsumableType.ALTAR_LOCK)] = 1
        if kw.pop("crystal", False):
            self.consumable_counts[int(ConsumableType.TP_CRYSTAL)] = 1
        self.teleporting = bool(kw.pop("teleporting", False))
        # Abilities are opt-in (``kit=True``) so tests that predate casting keep their exact moves.
        self.kit = bool(kw.pop("kit", False))
        self.cooldowns = list(kw.pop("cooldowns", [0, 0]))  # type: ignore[call-overload]
        self.shield = 0.0
        self.enhanced = False  # Marcella: the next basic attack stuns
        self.cast = False
        self.moved = False
        self.attacked = False
        if kw:
            raise TypeError(f"unknown champion options: {sorted(kw)}")

    def abilities(self) -> tuple:
        self._require_self()
        if not self.kit:
            return ()
        return tuple(Ability(self, slot, info) for slot, info in enumerate(_kit(self.kind_value)))

    def can_cast(self) -> bool:
        self._require_self()
        return (
            self.kit
            and self.alive
            and not self.cast
            and not self.submitting
            and not self.recalling
            and not self.stunned
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Champion) and self.id == other.id

    def __hash__(self) -> int:
        return hash(("champion", self.id))

    def champion_name(self) -> ChampionType:
        return self.kind_value

    def buffs(self) -> BuffCollection:
        return BuffCollection(stun=self.stunned)

    # wards (GameRules: one ward, placed within 2 tiles, charge recharges over 10 turns)
    def ward_cooldown(self) -> int:
        self._require_self()
        return self.ward_cd

    def ward_positions(self) -> list[Vec2]:
        self._require_self()
        return list(self.wards)

    def ward_placement_tiles(self) -> Bitboard:
        self._require_self()
        if self.ward_cd > 0 or not self.alive:
            return Bitboard()
        tiles = Bitboard()
        tiles.draw_chebyshev(self.pos, 2)
        return tiles & ~(self._world.walls | self._world.holes | self._world.altars)

    def place_ward(self, destination: Vec2) -> bool:
        if not self.ward_placement_tiles().is_set(destination):
            raise Error(64, "Invalid ward destination.")
        self.wards = [destination]
        self.ward_cd = 10
        self._world.actions.append(("ward", self.id, destination))
        return True

    def __repr__(self) -> str:
        side = "ally" if self.team_value == Team.ALLY else "enemy"
        return f"Champion({self.id}, {side}, {self.pos})"

    def _alive(self) -> bool:
        return self.alive

    def _require_self(self) -> None:
        if self._world.me_id != self.id:
            raise Error(112, "Only your own champion can do this.")

    # readable without vision [measured]
    def team(self) -> int:
        return self.team_value

    def is_ally(self) -> bool:
        return self.team_value == Team.ALLY

    def is_enemy(self) -> bool:
        return self.team_value == Team.ENEMY

    def is_alive(self) -> bool:
        return self.alive

    # own-champion state
    def base_stats(self) -> ChampionStats:
        return ChampionStats(base_move_speed=self.move_speed)

    def can_move(self) -> bool:
        self._require_self()
        return self.alive and not self.moved and not self.submitting and not self.recalling and not self.stunned

    def can_attack(self) -> bool:
        self._require_self()
        return self.alive and not self.attacked and not self.submitting and not self.recalling and not self.stunned

    def is_submitting_gems(self) -> bool:
        return self.submitting

    def is_recalling(self) -> bool:
        return self.recalling

    def is_teleporting(self) -> bool:
        return self.teleporting

    def consumables(self) -> tuple[Consumable, ...]:
        return tuple(Consumable(self, ConsumableType(kind)) for kind in range(ConsumableType.COUNT))

    def gem_count(self) -> int:
        self._require_visible()  # [API] needs the champion in vision, not to be us
        return self.gems

    def gold_count(self) -> int:
        self._require_self()
        return self.gold

    def item_count(self) -> list[int]:
        self._require_self()
        return [self.items.get(i, 0) for i in range(len(_ITEM_NAMES))]

    # actions
    def move_absolute(self, destination: Vec2) -> bool:
        self._require_self()
        world = self._world
        if not self.can_move():
            raise Error(21, "Champion cannot move.")
        if not world.in_bounds(destination):
            raise Error(22, "Destination is outside the map.")
        blocked = world.blocked_for_me()
        if blocked.is_set(destination):
            raise Error(22, "Known occupied destination.")  # [measured]
        if not blocked.reachable_tiles(self.pos, self.move_speed).is_set(destination):
            raise Error(38, "Destination is unreachable within movement range.")  # [measured]
        world.actions.append(("move", self.id, self.pos, destination))
        self.pos = destination
        self.moved = True
        if self.range_value > 1:
            self.attacked = True  # GameRules: a ranged champion's walk uses its basic attack (a reset gives it back)
        return True

    def move(self, delta: Vec2) -> bool:
        return self.move_absolute(self.position() + delta)

    def move_towards(self, target: Vec2) -> bool:
        """Straight port of the SDK's Python implementation."""
        self._require_self()
        origin = self.position()
        if origin == target or not self.can_move():
            return False
        blocked = self._world.blocked_for_me()
        blocked.set(origin, False)
        blocked.set(target, False)
        roots = Bitboard()
        roots.set(target)
        destinations = Bitboard()
        destinations.set(origin)
        distances = DistanceField()
        distances.compute_to(blocked, roots, destinations, Bitboard())
        reachable = blocked.reachable_tiles(origin, self.move_speed).positions()
        best = min(reachable, key=distances.get, default=origin)
        if distances.get(best) >= distances.get(origin):
            return False
        return self.move_absolute(best)

    def attack(self, target: Unit) -> None:
        self._require_self()
        world = self._world
        if not self.can_attack():
            raise Error(40, "Champion cannot attack.")
        if not target.is_visible():
            raise Error(97, NOT_IN_VISION)
        if not self.attack_tiles().is_set(target.pos):
            raise Error(43, "Target is out of range.")
        if isinstance(target, Champion) and target.team_value == Team.ALLY:
            raise Error(42, "Bad attack target.")
        world.actions.append(("attack", self.id, int(target)))
        self.attacked = True
        if self.range_value > 1:
            self.moved = True  # ...and its basic attack uses the walk
        if self.enhanced and isinstance(target, Champion):
            target.stunned = True
        self.enhanced = False
        if isinstance(target, Camp):
            for camp in target.group._camps:  # damage wakes the whole group
                camp.awake = True
        target.hp -= self.strength_value
        if target.hp <= 0:
            target.hp = 0
            world.kill(target)

    def submit_gems(self, altar: Vec2) -> None:
        self._require_self()
        world = self._world
        if self.gems < 1:
            raise Error(46, "No gems to submit.")  # [measured]
        if self.submitting:
            raise Error(35, "Already submitting gems.")
        if not world.altars.is_set(altar):
            raise Error(47, "Not an altar.")
        if self.pos.chebyshev_distance(altar) > 1:
            raise Error(48, "Altar is out of range.")
        lock = world.altar_locks.get(altar)
        if lock is not None and lock[0] != self.team_value:
            # [measured, lost match 01a1c28a] a tribute at an enemy-locked altar is a basic attack on the lock.
            if not self.can_attack():
                raise Error(125, "Altar is locked and champion cannot attack it.")
            self.attacked = True
            lock[1] -= 1
            if lock[1] <= 0:
                del world.altar_locks[altar]
            world.actions.append(("lock_hit", self.id, altar))
            return
        world.actions.append(("submit", self.id, altar))
        self.submitting = True

    def cancel_submit_gems(self) -> None:
        self._require_self()
        if not self.submitting:
            raise Error(36, "Not submitting gems.")
        self._world.actions.append(("cancel_submit", self.id))
        self.submitting = False

    def cancel_recall(self) -> None:
        self._require_self()
        if not self.recalling:
            raise Error(45, "Not recalling.")
        self._world.actions.append(("cancel_recall", self.id))
        self.recalling = False

    def recall(self) -> None:
        self._require_self()
        if self.recalling or self.submitting or self.stunned or not self.alive:
            raise Error(44, "Cannot start a recall channel.")
        self._world.actions.append(("recall", self.id))
        self.recalling = True

    def can_buy(self, item: Union[ItemType, ConsumableType], count: int = 1) -> bool:
        self._require_self()
        on_spawn = self._world.spawns[Team.ALLY].is_set(self.pos) or not self.alive
        if isinstance(item, ConsumableType):
            held = self.consumable_counts.get(int(item), 0)
            return count == 1 and on_spawn and self.gold >= item.cost() and held < item.carry_limit()
        if int(item) not in ITEM_COSTS:
            return False  # emblems only come from combining shards
        return count > 0 and on_spawn and self.gold >= item.cost() * count

    def buy(self, item: Union[ItemType, ConsumableType], count: int = 1) -> None:
        if not self.can_buy(item, count):
            raise Error(52, "Cannot buy item.")
        self.gold -= item.cost() * count
        if isinstance(item, ConsumableType):
            self.consumable_counts[int(item)] = self.consumable_counts.get(int(item), 0) + 1
            self._world.actions.append(("buy_consumable", self.id, int(item)))
            return
        shards = self.items.get(int(item), 0) + count
        # GameRules: matching shards combine into the emblem automatically.
        emblems, shards = divmod(shards, combine_count(int(item)))
        self.items[int(item)] = shards
        if emblems:
            self.items[int(item) + 1] = self.items.get(int(item) + 1, 0) + emblems
        self._world.actions.append(("buy", self.id, int(item), count))


CAMP_COMBAT: dict[int, tuple[float, int]] = {
    CampType.WOLF: (20.0, 3),
    CampType.ELK: (60.0, 4),
    CampType.GOLEM: (120.0, 4),
    CampType.MONOLITH: (200.0, 5),
    CampType.GEM_CLUSTER: (0.0, 0),
    CampType.GOLD_CLUSTER: (0.0, 0),
}


class Camp(Unit):
    def __init__(
        self, world: World, cid: int, pos: Vec2, hp: float, group: CampGroup, kind: CampType = CampType.GEM_CLUSTER
    ) -> None:
        self._world = world
        self.kind_value = CampType(kind)
        self.id = cid
        self.pos = pos
        self.spawn = pos
        self.hp = self.max_hp = float(hp)
        # GameRules camp table: strength and attack range by type.
        self.strength_value, self.range_value = CAMP_COMBAT.get(self.kind_value, (20.0, 3))
        self.alive = True
        self.awake = False  # test knob: camps wake when hit
        self.group = group

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Camp) and self.id == other.id

    def __hash__(self) -> int:
        return hash(("camp", self.id))

    def __repr__(self) -> str:
        return f"Camp({self.id}, {self.pos}, hp={self.hp})"

    def _alive(self) -> bool:
        return self.alive

    def is_alive(self) -> bool:
        return self.alive

    def is_dead(self) -> bool:
        return not self.alive

    def spawn_position(self) -> Vec2:
        return self.spawn

    def camp_group(self) -> CampGroup:
        return self.group

    def kind(self) -> CampType:
        return self.kind_value


# camp group states (mirrors cambc.game_map)
class CampGroupAlive:
    def __repr__(self) -> str:
        return "CampGroupAlive()"


class CampGroupRewardAvailable:
    def __repr__(self) -> str:
        return "CampGroupRewardAvailable()"


@dataclass
class CampGroupRespawning:
    timer: int


class CampGroup:
    def __init__(self, world: World, gid: int) -> None:
        self._world = world
        self.id = gid
        self._camps: list[Camp] = []
        self._mask: Bitboard | None = None
        self.state_value: Union[CampGroupAlive, CampGroupRewardAvailable, CampGroupRespawning] = CampGroupAlive()
        self.gold = 10
        self.gems = 10
        self.respawn = 50

    def __index__(self) -> int:
        return self.id

    def __repr__(self) -> str:
        return f"CampGroup({self.id}, {self.state_value})"

    def camps(self) -> tuple[Camp, ...]:
        return tuple(self._camps)

    def __iter__(self) -> Iterator[Camp]:
        return iter(self._camps)

    def __len__(self) -> int:
        return len(self._camps)

    def gold_value(self) -> int:
        return self.gold

    def gem_value(self) -> int:
        return self.gems

    def max_respawn_timer(self) -> int:
        return self.respawn

    def spawn_tiles(self) -> Bitboard:
        """[measured] cached: returns the same object every call. copy() before mutating."""
        if self._mask is None:
            self._mask = Bitboard.from_positions(c.spawn for c in self._camps)
        return self._mask

    def state(self) -> Union[CampGroupAlive, CampGroupRewardAvailable, CampGroupRespawning]:
        vision = self._world.visible_tiles()
        if not any(vision.is_set(c.spawn) for c in self._camps):
            raise Error(97, "camp group is not in vision")  # [measured]
        if isinstance(self.state_value, CampGroupAlive) and not any(c.alive for c in self._camps):
            return CampGroupRewardAvailable()  # every camp dead: reward waits to be captured
        return self.state_value

    def set_respawning(self, timer: int) -> None:
        """Test helper: clear the group's camps and start a respawn timer."""
        for camp in self._camps:
            camp.alive = False
        self.state_value = CampGroupRespawning(timer)

    def set_reward_available(self) -> None:
        """Test helper: every camp defeated, reward not yet captured."""
        for camp in self._camps:
            camp.alive = False
        self.state_value = CampGroupRewardAvailable()


# --------------------------------------------------------------------------- world


@dataclass
class World:
    """Everything the fake engine knows. One fresh World per test.

    Terrain boards are cached objects, exactly like the engine [measured]: if bot
    code mutates ``game_map.walls()`` in place, the world changes and tests notice.
    """

    width: int = 20
    height: int = 20
    round: int = 1
    vision_radius: int = 4
    vision_override: Bitboard | None = None
    me_id: int | None = None
    turn_limit: int | None = None
    turns_ended: int = 0
    fuel: int = 2_500_000  # what fuel_remaining() reports (a normal turn's budget; tests lower it)
    actions: list[tuple] = field(default_factory=list)
    shared: bytearray = field(default_factory=lambda: bytearray(SHARED_MEMORY_SIZE))
    draft_memory: bytes = b""
    draft_picks: dict[int, list[int]] = field(default_factory=lambda: {0: [], 1: []})
    team_size: int = 5
    submitted_gems: dict[int, int] = field(default_factory=lambda: {0: 0, 1: 0})
    printed: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        set_current_world(self)
        self.walls = Bitboard()
        self.holes = Bitboard()
        self.bushes = Bitboard()
        self.altars = Bitboard()
        self.teleports = Bitboard()
        self.altar_locks: dict[Vec2, list[int]] = {}  # altar -> [owning team, hits left]
        self.spawns = [Bitboard(), Bitboard()]
        self.champions: list[Champion] = []
        self.groups: list[CampGroup] = []
        self._next_camp_id = 1000

    # ---- construction helpers
    @classmethod
    def from_ascii(cls, art: str, **kw: object) -> World:
        """Build terrain from a picture. Row 0 of the text is y = 0; spaces are ignored.

        ``.`` floor  ``#`` wall  ``o`` hole  ``A`` altar  ``S`` ally spawn  ``E`` enemy spawn
        ``M`` me (an ally champion, made the acting champion)
        """
        rows = [line.replace(" ", "") for line in art.strip("\n").splitlines() if line.strip()]
        world = cls(width=len(rows[0]), height=len(rows), **kw)  # type: ignore[arg-type]
        me_at: Vec2 | None = None
        for y, row in enumerate(rows):
            if len(row) != world.width:
                raise ValueError(f"row {y} has width {len(row)}, expected {world.width}")
            for x, ch in enumerate(row):
                p = Vec2(x, y)
                if ch == "#":
                    world.walls.set(p)
                elif ch == "o":
                    world.holes.set(p)
                elif ch == "A":
                    world.altars.set(p)
                elif ch == "S":
                    world.spawns[Team.ALLY].set(p)
                elif ch == "E":
                    world.spawns[Team.ENEMY].set(p)
                elif ch == "M":
                    me_at = p
                elif ch != ".":
                    raise ValueError(f"unknown map character {ch!r}")
        if me_at is not None:
            world.act_as(world.add_ally(me_at))
        return world

    def add_champion(
        self, pos: Union[Vec2, tuple[int, int]], team: int = Team.ALLY, cid: int | None = None, **kw: object
    ) -> Champion:
        pos = pos if isinstance(pos, Vec2) else Vec2(*pos)
        if cid is None:
            same = [c.id for c in self.champions if c.team_value == team]
            base = 0 if team == Team.ALLY else 100
            cid = max(same, default=base - 1) + 1
        if any(c.id == cid for c in self.champions):
            raise ValueError(f"champion id {cid} already used")
        champ = Champion(self, cid, team, pos, **kw)
        self.champions.append(champ)
        self.champions.sort(key=int)
        return champ

    def add_ally(self, pos: Union[Vec2, tuple[int, int]], **kw: object) -> Champion:
        return self.add_champion(pos, Team.ALLY, **kw)

    def add_enemy(self, pos: Union[Vec2, tuple[int, int]], **kw: object) -> Champion:
        return self.add_champion(pos, Team.ENEMY, **kw)

    def add_camp_group(
        self, positions: Iterable[Union[Vec2, tuple[int, int]]], hp: float = 50, kind: CampType = CampType.GEM_CLUSTER
    ) -> CampGroup:
        group = CampGroup(self, len(self.groups))
        for p in positions:
            p = p if isinstance(p, Vec2) else Vec2(*p)
            group._camps.append(Camp(self, self._next_camp_id, p, hp, group, kind))
            self._next_camp_id += 1
        self.groups.append(group)
        return group

    def act_as(self, champion: Champion) -> Champion:
        """Make ``champion`` the bot's own champion and start a fresh turn for it."""
        self.me_id = champion.id
        champion.moved = False
        champion.attacked = False
        champion.cast = False
        return champion

    def start_draft(self) -> None:
        self.me_id = None

    # ---- queries used by the API modules
    def in_bounds(self, p: Vec2) -> bool:
        return 0 <= p.x < self.width and 0 <= p.y < self.height

    def me_champion(self) -> Champion:
        for c in self.champions:
            if c.id == self.me_id:
                return c
        raise ValueError("there is no champion during the draft")

    def camps(self) -> list[Camp]:
        return [camp for g in self.groups for camp in g._camps]

    def visible_tiles(self) -> Bitboard:
        if self.vision_override is not None:
            return self.vision_override.copy()
        tiles = Bitboard()
        if self.me_id is not None:
            tiles.draw_chebyshev(self.me_champion().pos, self.vision_radius)
        return tiles

    def visible_champions(self, team: int | None = None) -> list[Champion]:
        vis = self.visible_tiles()
        me = self.me_champion() if self.me_id is not None else None
        out = [
            c
            for c in self.champions
            if c.alive and (c is me or vis.is_set(c.pos)) and (team is None or c.team_value == team)
        ]
        return sorted(out, key=lambda c: (c.pos.y, c.pos.x))  # engine returns tile (row-major) order

    def visible_camps(self) -> list[Camp]:
        vis = self.visible_tiles()
        out = [c for c in self.camps() if c.alive and vis.is_set(c.pos)]
        return sorted(out, key=lambda c: (c.pos.y, c.pos.x))

    def blocked_for_me(self) -> Bitboard:
        """What the engine treats as known-blocked for movement (own tile excluded)."""
        blocked = self.walls | self.holes | self.altars | self.spawns[Team.ENEMY] | self.teleports
        for c in self.visible_champions():
            blocked.set(c.pos)
        for camp in self.visible_camps():
            blocked.set(camp.pos)
        if self.me_id is not None:
            blocked.set(self.me_champion().pos, False)
        return blocked

    def units_near(self, center: Vec2, radius: int, team: int) -> list[Unit]:
        """Living enemy champions and camps within ``radius`` of ``center`` (what a spell from ``team`` hits)."""
        units: list[Unit] = [c for c in self.champions if c.alive and c.team_value != team]
        units += [camp for camp in self.camps() if camp.alive]
        return [u for u in units if u.pos.chebyshev_distance(center) <= radius]

    def hurt(self, unit: Unit, damage: float, stun: bool = False) -> None:
        """Spell damage: wakes a camp's group, may stun a champion, kills at 0 health."""
        if isinstance(unit, Camp):
            for camp in unit.group._camps:
                camp.awake = True
        elif stun and isinstance(unit, Champion):
            unit.stunned = True
        unit.hp -= damage
        if unit.hp <= 0:
            unit.hp = 0
            self.kill(unit)

    def casts(self) -> list[tuple]:
        """(champion id, slot, target) of each successful cast."""
        return [(a[1], a[2], a[3]) for a in self.actions if a[0] == "cast"]

    def kill(self, unit: Unit) -> None:
        if isinstance(unit, (Champion, Camp)):
            unit.alive = False
        self.actions.append(("kill", int(unit)))

    # ---- assertions helpers
    def moves(self) -> list[tuple[int, Vec2, Vec2]]:
        return [(a[1], a[2], a[3]) for a in self.actions if a[0] == "move"]

    def attacks(self) -> list[tuple[int, int]]:
        return [(a[1], a[2]) for a in self.actions if a[0] == "attack"]

    def submits(self) -> list[tuple[int, Vec2]]:
        return [(a[1], a[2]) for a in self.actions if a[0] == "submit"]

    def ward_placements(self) -> list[tuple[int, Vec2]]:
        return [(a[1], a[2]) for a in self.actions if a[0] == "ward"]

    def lock_hits(self) -> list[tuple[int, Vec2]]:
        return [(a[1], a[2]) for a in self.actions if a[0] == "lock_hit"]

    def locks_placed(self) -> list[tuple[int, Vec2]]:
        return [(a[1], a[2]) for a in self.actions if a[0] == "lock"]

    def recalls(self) -> list[int]:
        return [a[1] for a in self.actions if a[0] == "recall"]


_current: World | None = None


def current_world() -> World:
    if _current is None:
        raise RuntimeError("no fake World is active; use the `world` fixture or World(...)")
    return _current


def set_current_world(world: World) -> None:
    global _current
    _current = world


# --------------------------------------------------------------------------- module-level API


shared_memory = SharedMemoryBuffer()
draft_memory = DraftMemoryBuffer()


def me() -> Champion:
    return current_world().me_champion()


def is_draft() -> bool:
    return current_world().me_id is None


def champions(team: int | None = None) -> list[Champion]:
    """All champions of a team, including those outside vision (id order)."""
    world = current_world()
    allies = [c for c in world.champions if c.team_value == Team.ALLY]
    enemies = [c for c in world.champions if c.team_value == Team.ENEMY]
    if team is None:
        return allies + enemies
    return allies if team == Team.ALLY else enemies


def round_number() -> int:
    return current_world().round


def end_turn() -> None:
    world = current_world()
    world.turns_ended += 1
    if world.turn_limit is not None and world.turns_ended >= world.turn_limit:
        raise StopSimulation


def fuel_remaining() -> int:
    return current_world().fuel


def global_submitted_gems(team: int) -> int:
    return current_world().submitted_gems[team]


def resign() -> None:
    raise StopSimulation
