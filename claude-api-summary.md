I'll start by reading the file-reading skill, then open your three files.These are plain text and code files, so I'll check their sizes first and then read them.The API doc is large (about 140 KB), so I'll start with the bot code to see which parts of the API it uses.The middle of the file was truncated, so I'll read lines 217–444.I've now read all of bot.py. Next is the game rules (about 33 KB), which I'll read in chunks.The game rules are clear now. For the API doc, I'll first get its structure and then read the parts bot.py actually uses.Now the API pieces bot.py depends on. The pathfinding helper `DistanceField` is the least obvious, so I'll start there.Next the `Bitboard` methods bot.py relies on.Now the `game_map` module (static terrain) and `CampGroup`.Now `cambc.vision`, the "what can I see right now" module.Now the `Champion` class, the biggest one. I'll list its methods and then read the ones bot.py calls.`attack_tiles()` and `buffs()` weren't in that list, so they probably live on `Unit`. I'll check `Unit`, `Camp` and `BuffCollection`.Now `Ability`, then `Vec2`, `ItemType`, shared memory, errors and constants.`SUBMIT_GEMS_RANGE` and `randomness.below` aren't in the API doc, which I'll flag later. Now `ItemType`, shared memory, `me()`, `Team` and `Error`.I've read everything I need. One thing I want to verify before writing: how the bot gets to an altar. A quick search of bot.py will confirm.This is the turn-by-turn code for one champion in CAMBC, called once per turn. Here's the game in brief so the code makes sense. The map has monster camps that drop gold and gems. You kill a camp, stand on its spawn tiles for 5 rounds to capture the loot, then carry the gems to an altar and tribute them. The first team to tribute 1,000 gems wins. Drafting isn't in this file. `main.py`, which you didn't send, hands control to `bot.py` after the draft.

### SDK ideas you'll see everywhere

- `cambc.me()` is this champion. You read from it (`health()`, `position()`, `gem_count()`) and act through it (`move_absolute`, `attack`, `buy`, `recall`, `submit_gems`).
- `game_map` holds facts that never change: walls, holes, altars, spawn regions, and where camps live.
- `cambc.vision` is what this champion can see right now: nearby champions, camps, visible tiles. Allies don't share vision.
- `Bitboard` is a yes/no mask over every tile. `a | b` is union, `a & b` is intersection, `~a` is the inverse. `.is_set(tile)`, `.set(tile, True/False)`, `.positions()`, `.count()` and `.is_empty()` query or edit one.
- `Vec2` is a tile coordinate or a one-tile step. `Vec2.NORTH` is +y, and `tile + direction * 3` means three tiles that way.
- Visibility errors: many getters (`health()`, `position()`) raise `cambc.Error` for things you can't currently see. The code checks `is_visible()` first or wraps calls in `try/except cambc.Error`.
- Turn allowances: each turn gives one move, one basic attack and one ability cast. `can_move()`, `can_attack()` and `can_cast()` report what's left. Ranged champions must choose between moving and attacking, while melee champions can do both.

### 1. Header, imports and constants (lines 1–29)

The docstring states one rule worth remembering. Camp loot isn't lying on the floor. You must stand on a spawn tile of the dead group while its state is `CampGroupRewardAvailable`.

- `from randomness import below` is a project helper, not part of the SDK docs. It returns a deterministic random number.
- `Team, Item, Vec2 = ...` are just shorter names. `Team.ALLY` and `Team.ENEMY` are relative to this bot.
- `DIRECTIONS` is the eight compass steps, used for exploring.
- `_CLAIM_BYTES = 8` and `_MAX_CLAIMANTS = 2` configure the team's shared-memory claim board (section 7). Eight bytes is all the memory the team shares, and at most two allies may work the same camp.

### 2. Geometry helpers (lines 32–41)

`distance(a, b)` is Chebyshev distance, where a diagonal step costs 1. Range is therefore a square, not a circle, which matches how attack range works (melee 1, ranged 3).

`tiles_around(position, radius)` builds a `Bitboard` and calls `draw_chebyshev` to fill that square. With radius 0 you get a single tile, a trick the pathfinding uses below.

### 3. Tiles you can't step on (lines 44–60)

`blocked_tiles()` ORs together:
- walls, holes and altars
- the enemy spawn region, which you can't enter
- every tile holding something visible: champions, camps, teleport reservations

The last line unblocks the bot's own tile. The champion mask includes the bot itself, so pathfinding would otherwise think it's boxed in. `dash_blocked_tiles()` is the same without holes, because a dash can fly over them.

### 4. Walking: `move_towards_closest` (lines 63–86)

This takes a `Bitboard` of goal tiles and steps toward the nearest one.

1. It returns False if the bot can't move or already stands on a goal.
2. `goals &= ~blocked | cambc.vision.camp_tiles()` keeps only free goals, but lets camp tiles through. You can't stand on a camp, but you do want to walk up next to one.
3. If exactly one free goal remains, it hands off to the SDK's built-in `me.move_towards(tile)`.
4. Otherwise it builds a `DistanceField`, a map where each tile stores its walking distance to the nearest goal. `compute_to(walls, roots, destinations, visited)` runs a breadth-first search outward from the goals through free tiles. It stops once it reaches the bot's own tile (`tiles_around(origin, 0)`). The goals are subtracted from the walls so the search can start on a goal even when a camp stands there. The empty `Bitboard` is a required output slot the code ignores.
5. `blocked.reachable_tiles(origin, speed)` lists the tiles the bot can step onto this turn. It picks the one with the smallest distance (`field.get`), counting its own tile so it can choose to stay, then calls `move_absolute(step)` if that's an improvement.

A move returns False rather than raising when an unseen enemy (say, in a bush) occupies the destination. The code treats that as "didn't move" and retries next turn.

### 5. Dashing (lines 89–124)

Some champions have a dash ability that moves up to 2 tiles. Each champion has two `Ability` slots, and each goes on an 8-turn cooldown after use.

- `ready_dash()` returns a dash ability if the bot `can_cast()` and an ability `is_dash()` and `is_ready()`, otherwise None.
- `dash_towards_closest(goals)` starts from `ability.valid_tiles()`, the tiles in dash range. It removes the dash-blocked tiles and its own tile, then builds the same kind of distance field. It picks the landing tile closest to a goal, breaking ties by closeness to itself. It dashes with `ability.use(step)` only if that tile is strictly closer than where it stands.

A dash is a cast, not a move, so the bot often dashes and then walks in the same turn.

### 6. Attacking and the spawn check (lines 127–143)

`attack_first_in_range(targets)` walks a list of units and basic-attacks the first one that is visible, alive, and inside `me.attack_tiles()`. That mask already accounts for melee range 1 versus ranged range 3. It returns whether it attacked. `is_visible()` is checked first because `position()` and `health()` would raise otherwise.

`at_ally_spawn()` asks whether the bot stands in its team's spawn region, where champions can shop and heal.

Nothing in this file casts a damage, stun, heal or shield ability. The only `ability.use` call is the dash.

### 7. The shared-memory claim board (lines 146–227)

Allies can't see each other's view, but the team shares 8 bytes of memory. The bot uses them as a board saying which camp group someone is already fighting, so champions spread out instead of stacking on one camp.

- Each of the 8 slots holds 0 (empty) or a group tag. `group_claim_byte` returns `(int(group) % 255) + 1`, which is never 0. `int(group)` works because a camp group converts to its engine handle number.
- `read_claims()` copies the 8 bytes into a `bytearray` with `cambc.shared_memory.read(0, data)`. Writes look like `cambc.shared_memory[slot] = value`. `claim_count()` counts slots holding a given tag.
- `claim_group(bot, group)` reserves a group. It returns True if the champion already holds it, False if two claims already exist, and otherwise writes the tag into its own slot (or the first empty one).
- `release_claim(bot)` zeroes the slot and forgets it.
- `allies_engaging_count(camp)` counts other visible allies already in attack range of the camp. It tells champions apart with `int(ally) == int(me)`.
- `ally_on_tiles(tiles)` asks whether a visible ally stands on any tile in a mask.
- `camp_already_taken(bot, camp)` combines these. A camp is taken when two claims exist or two allies are engaging, unless one of the claims is the bot's own.

One quirk: if a champion holding a claim on group A calls `claim_group` for group B, it writes B into a different slot and overwrites `claim_slot`. A's byte is then never cleared. This can happen in the targetting state when a nearer camp comes into view, and stale bytes make camps look busier than they are.

### 8. Finding camps and rewards (lines 230–323)

- `free_visible_camps(bot)` returns living, visible camps that aren't taken. Each is re-checked because a camp can leave vision between listing and reading.
- `nearest_free_camp(bot)` returns the closest of those, or None.
- `camp_goals(bot)` is the bot's memory of where camps are. `game_map.camp_groups()` lists every group with its `spawn_tiles()`. The code merges those into one `Bitboard` and caches it in `bot.camp_layout`, since bots have a per-turn compute budget. Each call returns a copy minus any group that is visible and respawning (`group.state()` is `CampGroupRespawning`). Unseen groups stay in, because `state()` can only be read when a spawn tile is in view.
- `nearest_camp_goals(bot)` decides what to walk toward: the nearest free visible camp, else the nearest living camp of the group it claimed, else the remembered camp tiles.
- `visible_reward_groups(bot)` returns groups in view whose monsters are all dead and whose loot is waiting. It skips any group where an ally already stands. Per the rules, extra champions don't speed capture up, they only split the payout.
- `nearest_reward_goals(bot)` returns the closest of those as a `(group, spawn_tiles)` pair, or None.

### 9. Altars and danger checks (lines 326–362)

- `altar_in_deposit_range()` returns the first altar within `cambc.constants.SUBMIT_GEMS_RANGE`, or None. That constant isn't in the API doc you sent. The rules say tributing needs you within 1 tile.
- `threat_in_attack_range()` is True if a visible enemy champion can reach the bot (distance within its `attack_range()`), or if a visible, living, awake camp can. Awake matters because monsters are friendly until hit.
- `can_safely_recall()` exists because recall is a 5-turn channel that damage or a stun cancels. It returns True only if the bot isn't stunned (`me.buffs().has_stun()`) and nothing can hit it.

### 10. The state machine (lines 365–377)

An `Enum` defines seven states, and `Bot.state` remembers the current one between turns. The code spells it "targetting", so the diagram does too. `_FREE_STATES` are the two states where the champion is idle enough to jump onto a newly spotted camp.The top row is the normal life cycle: explore, walk to a camp, fight it, then hold its spawn tiles to collect the loot.

- **Shortcuts:** Searching and Targetting can jump straight to Attacking or Capturing when a camp or reward comes into view.
- **Fallback:** Attacking drops back to Targetting if it can't reach its camp.
- **Overrides:** The bottom three are overrides that `play_turn` applies before running the current state's handler.

### 11. The `Bot` class: memory and helpers (lines 380–422)

`__init__` sets the fields that persist between turns, since each champion has its own `Bot` object. They are:
- `chosen_stat`
- `camp_layout`, the cache from section 8
- `explored`, a `Bitboard` of every tile ever seen
- `map_tile_count`
- `state`
- `claim_slot`
- `claimed_group`

The three helper methods:
- `buy_items()` only works on the spawn tile. It picks a Power shard type from `chosen_stat` (0 strength, 1 focus, 2 health) and buys as many as the gold allows (`gold_count() // item.cost()`, confirmed with `can_buy`). Shards cost 30 gold, and five of the same kind merge into an emblem. A Power emblem counts as six shards' worth of that stat, with no passive. So each champion puts all its gold into one randomly chosen stat, picked via `below(3)` on its first turn.
- `mark_explored()` ORs the currently visible tiles into `explored` (`|=` updates in place) and records the map size once.
- `try_opportunistic_camp()` only runs in free states. If a reward is visible it switches to CAPTURING. Otherwise, if a free camp is visible and `claim_group` succeeds, it switches to ATTACKING. It returns True if it took over.

### 12. State handlers (lines 424–601)

- `recall` (424–447): Recall teleports the champion to spawn after a 5-turn channel.
  - On arrival (on spawn, no longer recalling) it shops, drops its claim and goes to SEARCHING.
  - While channelling it does nothing.
  - If recalling stops being safe it switches to FLEEING. Otherwise it calls `me.recall()`, and flees if the SDK raises an error.
- `flee` (449–465): It dashes and walks toward the ally spawn. It returns to SEARCHING once HP is at least 50% or it's on spawn, and upgrades to RECALLING if the coast clears. Fleeing starts below 35% (set in `play_turn`) and stops at 50%, which prevents flip-flopping.
- `deposit` (467–490): With gems in the bag:
  - If the altar is out of range, it goes back to searching.
  - If an enemy altar lock sits on the altar and is hittable, it attacks the lock (three hits clear it).
  - Otherwise `me.submit_gems(altar)` starts the tribute channel.

  Once the bag is empty, it fights any enemy in range, otherwise it returns to searching.
- `search` (492–542): It explores until half the map has been seen.
  - After a quick check for a camp to jump on, it moves to TARGETTING if `explored.count()` is at least half of `map_tile_count`.
  - Otherwise it defines `unexplored` as walkable tiles never seen, meaning not walls, holes or altars.
  - It scores each of the 8 compass directions by how many unexplored tiles lie within 8 steps along that ray. `game_map.is_in_bounds` stops the ray at the map edge.
  - The unexplored tiles on the best ray become the goals, or all unexplored tiles if no ray has any.
  - It dashes and walks toward them, then checks for a camp again.
- `targetting` (544–559): It picks the nearest free camp, claims its group, and approaches. The condition `A or (B and C)` reads as: attack if something is already in range; otherwise step toward a camp and, if the step happened, try attacking in the same turn (melee can do both). If either works the state becomes ATTACKING.
- `attack` (561–583): It hits camps in range, preferring the group it claimed. If nothing is in range but a reward is waiting, it switches to CAPTURING. Otherwise it walks toward camp goals and attacks if now in range. If it can't move toward one, it releases the claim and goes back to TARGETTING.
- `capture` (585–601): It finds the nearest reward group, claims it, and walks onto one of its spawn tiles. Once on it, it stays put, because the 5-round capture timer only counts while the tile is held. If no reward is visible any more (collected, or out of view), it releases the claim and goes back to SEARCHING.

### 13. `play_turn`, the per-turn dispatcher (lines 603–660)

Everything above is called from here, once per turn, in this order:

1. On the first turn only, it chooses the stat to invest in.
2. It takes early exits and skips the turn when the champion is:
   - dead or teleporting
   - mid-tribute (it sets DEPOSITING and leaves the channel alone)
   - mid-recall while the state isn't RECALLING
   - unable to do anything this turn, for example when stunned (RECALLING and FLEEING are exempt from this last check)
3. It updates the explored map.
4. Low-HP override: under 35% health and not on spawn, it drops the claim, then goes to RECALLING if safe, else FLEEING.
5. Deposit override: if it carries gems and is next to an altar, it goes to DEPOSITING ahead of everything else.
6. On the spawn tile, it shops.
7. In a free state, `try_opportunistic_camp()` may take over and end the turn.
8. Finally, a `match` statement (Python's switch) calls the handler for the current state. Anything unrecognised falls through to `search()`.

### What to take away

A champion's loop is: explore, claim a camp, kill it, hold its tiles for 5 rounds, repeat. Recall and flee act as safety valves, and shards are bought whenever it's on spawn.

Two things stand out when reading it. First, nothing in this file walks a champion to an altar. DEPOSITING only triggers if the champion happens to come within range of an altar while carrying gems, even though tributing is how you win. Second, the bot uses only a small slice of the SDK: basic attacks, dash, shards, recall, tribute and shared memory. It never uses damage, stun, heal or shield abilities, wards, altar locks or teleport crystals.