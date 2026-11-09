import cambc, json
from cambc import game_map, vision
def facts():
    f = {}; V = cambc.Vec2
    roots = cambc.Bitboard(); roots.set(V(5,5))
    dest = cambc.Bitboard(); dest.set(V(7,5)); dest.set(V(10,5))
    vis = cambc.Bitboard(); df = cambc.DistanceField(); df.compute_to(cambc.Bitboard(), roots, dest, vis)
    f["any_or_all_near"] = df.get(V(7,5)); f["any_or_all_far"] = df.get(V(10,5)); f["vis"] = vis.count()
    # destinations partially unreachable
    walls = cambc.Bitboard(); 
    for p in [V(19,19),V(20,19),V(21,19),V(19,20),V(21,20),V(19,21),V(20,21),V(21,21)]: walls.set(p)
    dest2 = cambc.Bitboard(); dest2.set(V(7,5)); dest2.set(V(20,20))
    vis = cambc.Bitboard(); df = cambc.DistanceField(); df.compute_to(walls, roots, dest2, vis)
    f["unreach_dest_vis"] = vis.count(); f["near_with_unreach"] = df.get(V(7,5))
    # visited pre-filled: cleared or OR'd?
    vis = cambc.Bitboard(); vis.set(V(70,70)); df.compute_to(cambc.Bitboard(), roots, dest, vis); f["visited_cleared"] = not vis.is_set(V(70,70))
    # dest is root
    vis = cambc.Bitboard(); r9 = roots.copy(); df.compute_to(cambc.Bitboard(), roots, r9, vis); f["dest_is_root_vis"] = vis.count()
    # compute full
    vis = cambc.Bitboard(); df.compute(walls, roots, vis); f["compute_vis"] = vis.count(); f["compute_far"] = df.get(V(79,79))
    vis = cambc.Bitboard(); df.compute(walls, roots, vis, 3); f["compute_max3"] = vis.count(); f["compute_max3_4"] = df.get(V(9,5))
    # destination in walls
    w2 = cambc.Bitboard(); w2.set(V(7,5)); d3 = cambc.Bitboard(); d3.set(V(7,5)); vis = cambc.Bitboard()
    df.compute_to(w2, roots, d3, vis); f["dest_in_wall_vis"] = vis.count()
    # two roots
    r2 = cambc.Bitboard(); r2.set(V(5,5)); r2.set(V(15,5)); d = cambc.Bitboard(); d.set(V(11,5)); vis = cambc.Bitboard()
    df.compute_to(cambc.Bitboard(), r2, d, vis); f["two_roots"] = df.get(V(11,5))
    e = cambc.champions(cambc.Team.ENEMY)[0]
    for name in ["health", "is_alive", "team", "attack_range", "max_health"]:
        try: f["unseen_"+name] = str(getattr(e, name)())
        except Exception as ex: f["unseen_"+name] = "raise " + type(ex).__name__
    me = cambc.me()
    f["can_attack"] = me.can_attack(); f["can_move"] = me.can_move()
    f["gems"] = me.gem_count(); f["gold"] = me.gold_count(); f["is_sub"] = me.is_submitting_gems()
    try: me.submit_gems(game_map.altars().positions()[0]); f["submit_far"] = "ok"
    except Exception as ex: f["submit_far"] = type(ex).__name__ + ":" + str(ex)
    g = game_map.camp_groups()[0]
    try: g.state(); f["unseen_group_state"] = "ok"
    except Exception as ex: f["unseen_group_state"] = type(ex).__name__
    f["spawn_tiles_cached"] = g.spawn_tiles() is g.spawn_tiles(); f["walls_cached"] = game_map.walls() is game_map.walls()
    f["altars_cached"] = game_map.altars() is game_map.altars()
    try: me.move_absolute(me.position() + V(3,0)); f["move_far"] = "ok"
    except Exception as ex: f["move_far"] = type(ex).__name__ + ":" + str(ex)
    a = vision.champions(cambc.Team.ALLY)
    other = [c for c in a if c != me]
    if other:
        try: f["move_onto_ally"] = str(me.move_absolute(other[0].position())) if me.position().chebyshev_distance(other[0].position()) <= 1 else "notadj"
        except Exception as ex: f["move_onto_ally"] = type(ex).__name__ + ":" + str(ex)
    f["s1"] = str(cambc.ItemType.POWER_SHARD_OF_STRENGTH.cost())
    f["camps_seen"] = len(vision.camps())
    f["vt_cached"] = vision.visible_tiles() is vision.visible_tiles()
    f["ct_cached"] = vision.champion_tiles() is vision.champion_tiles()
    return f
done = False
def main():
    global done
    while True:
        try:
            if cambc.is_draft():
                d = cambc.draft.current_draft(cambc.Team.ALLY)
                cambc.draft.pick([p for p in range(11) if p not in d][0])
            elif not done:
                done = True
                print("PROBE " + json.dumps(facts()), flush=True)
        except Exception as e:
            import traceback; print("PROBE_ERR", traceback.format_exc(), flush=True)
        cambc.end_turn()
main()
