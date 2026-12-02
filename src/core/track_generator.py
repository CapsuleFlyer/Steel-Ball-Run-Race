"""Procedural circuit generator for Smart Racing Championship (Act 4 / Challenge 1).

Pipeline (all steps deterministic for a given seed):
 1. place vertices (free scatter or hand-shaped 'palm' layout)
 2. candidate undirected roads: k-nearest neighbours, crossing roads rejected
 3. Kruskal MST backbone over the candidate graph (must be connected)
 4. extra roads that close long cycles; two become shortcuts
 5. BACKTRACKING places ordered checkpoints (one per equal angular group, so they spread evenly
    round the map), fuel stations, nitro pickups, obstacles
 6. DFS finds bridge edges; one-way roads are added and kept only if the
    directed graph still passes validation
 7. validate(); if invalid, record the reasons and retry with the next attempt seed
Uses the same TrackGraph / Kruskal / backtracking / shortest-path code as the game.
"""
from __future__ import annotations
import json, math, random
from collections import deque
from src.core.algorithms import (TrackGraph, Vertex, Edge, kruskal_mst, backtracking_place,
                                 shortest_path, checkpoint_route, dfs)

CANVAS = (700, 520)
FUEL_PER_LEG_LIMIT = 80.0      # max fuel between two refuel points on a lap (tank = 100)

# ---------------------------------------------------------------- geometry
def _ccw(a, b, c): return (c[1]-a[1])*(b[0]-a[0]) > (b[1]-a[1])*(c[0]-a[0])
def segments_cross(p1, p2, p3, p4):
    """Proper crossing only (shared endpoints are fine)."""
    if len({p1, p2, p3, p4}) < 4: return False
    return _ccw(p1, p3, p4) != _ccw(p2, p3, p4) and _ccw(p1, p2, p3) != _ccw(p1, p2, p4)

def dist(a, b): return math.hypot(a[0]-b[0], a[1]-b[1])

# ---------------------------------------------------------------- step 1
def place_vertices(rng, n, layout, big=False):
    pts = []
    if layout == 'palm':
        cx, cy = 350, 330
        for i in range(7):                                   # palm ring
            a = math.radians(200 + i*(140/6)*1.0) if False else math.radians(-170 + i*(160/6))
            pts.append((cx + 105*math.cos(a), cy + 80*math.sin(a) + 30))
        for f, ang in enumerate((-160, -125, -90, -55, -20)):  # five finger canyons
            a = math.radians(ang)
            for r in ((150, 192, 234, 276) if big else (160, 215, 270)):
                spread = (f-2)*7
                pts.append((cx + (r+(0 if f in (1,2,3) else -25))*math.cos(a) + spread,
                            cy + (r+(0 if f in (1,2,3) else -25))*math.sin(a)*0.95))
        pts += [(cx-190, cy+70), (cx-235, cy+25)]            # thumb
        pts += [(cx-30, 480), (cx+35, 490)]                  # wrist
        pts = [(min(max(x+rng.uniform(-9, 9), 30), CANVAS[0]-30),
                min(max(y+rng.uniform(-9, 9), 30), CANVAS[1]-25)) for x, y in pts]
        return pts
    for _ in range(6000):
        p = (rng.uniform(45, CANVAS[0]-45), rng.uniform(45, CANVAS[1]-45))
        if all(dist(p, q) >= 62 for q in pts): pts.append(p)
        if len(pts) == n: break
    return pts

# ---------------------------------------------------------------- steps 2-4
def build_graph(rng, pts, name, k=4):
    n = len(pts)
    start = max(range(n), key=lambda i: pts[i][1])           # lowest vertex is the start line
    order = [start] + [i for i in range(n) if i != start]
    pts = [pts[i] for i in order]
    near = set()
    for i in range(n):
        for j in sorted(range(n), key=lambda j: dist(pts[i], pts[j]))[1:k+1]:
            if dist(pts[i], pts[j]) <= 210: near.add((min(i, j), max(i, j)))
    cand = []
    for i, j in sorted(near, key=lambda e: dist(pts[e[0]], pts[e[1]])):
        if not any(segments_cross(pts[i], pts[j], pts[a], pts[b]) for a, b in cand):
            cand.append((i, j))                              # no crossing roads
    verts = [Vertex(i, round(x, 1), round(y, 1)) for i, (x, y) in enumerate(pts)]
    edges = [Edge(eid, i, j, round(dist(pts[i], pts[j]), 1), 0, 0)
             for eid, (i, j) in enumerate(cand)]
    g = TrackGraph(name, verts, edges)
    mst = kruskal_mst(g)
    return g, mst

def hops_from(adj, s):
    d = {s: 0}; q = deque([s])
    while q:
        u = q.popleft()
        for v in adj[u]:
            if v not in d: d[v] = d[u]+1; q.append(v)
    return d

def undirected_adj(g):
    adj = {v: set() for v in g.vertices}
    for e in g.edges.values(): adj[e.u].add(e.v); adj[e.v].add(e.u)
    return adj

def finish_edges(g, rng, mst, shortcut_ids):
    for e in g.edges.values():
        d = e.distance
        e.base_time = round(d/8+1, 2); e.fuel_cost = round(d/65+0.3, 2)
        e.difficulty = rng.choice((1, 1, 2, 2, 3, 3, 4))
        e.shortcut = e.id in shortcut_ids
        if e.shortcut: e.difficulty = rng.choice((4, 5)); e.base_time = round(e.base_time*0.85, 2)

# ---------------------------------------------------------------- bridges (DFS low-link)
def bridges(g):
    adj = {v: [] for v in g.vertices}
    for e in g.edges.values(): adj[e.u].append((e.v, e.id)); adj[e.v].append((e.u, e.id))
    disc, low, out, t = {}, {}, set(), [0]
    for root in g.vertices:
        if root in disc: continue
        disc[root] = low[root] = t[0]; t[0] += 1
        stack = [(root, -1, iter(adj[root]))]
        while stack:
            u, pe, it = stack[-1]
            try: v, eid = next(it)
            except StopIteration:
                stack.pop()
                if stack:
                    p = stack[-1][0]; low[p] = min(low[p], low[u])
                    if low[u] > disc[p]: out.add(pe)
                continue
            if eid == pe: continue
            if v in disc: low[u] = min(low[u], disc[v])
            else:
                disc[v] = low[v] = t[0]; t[0] += 1; stack.append((v, eid, iter(adj[v])))
    return out

# ---------------------------------------------------------------- validation
def fuel_of(e): return e.fuel_cost*(1+0.1*(e.difficulty-1))

def lap_route(g, preset='Balanced'):
    cps = sorted((v for v in g.vertices.values() if v.checkpoint_order), key=lambda v: v.checkpoint_order)
    return checkpoint_route(g, 0, [v.id for v in cps], 0, preset)

BIG_LAP_FUEL = 35.0            # long tracks: one shortest-distance lap uses this much of the tank

def scale_fuel(g):
    """Scale every road's base fuel so long laps stay raceable on the same 100-unit tank."""
    path = lap_route(g, 'Distance')['path']
    used = sum(fuel_of(g.edge_between(a, b)) for a, b in zip(path, path[1:]))
    if used:
        for e in g.edges.values(): e.fuel_cost = round(e.fuel_cost*BIG_LAP_FUEL/used, 3)

MAX_CP_OFFSET = 0.10           # checkpoint centroid may sit at most 10% of the map diagonal off-centre

def checkpoint_spread(g):
    """(offset, empty) - offset: distance between the checkpoint centroid and the vertex centroid as a
    fraction of the map diagonal; empty: quadrants (around the vertex centroid) that hold at least
    4 vertices but no checkpoint. Both are 0 for a perfectly even spread."""
    vs = list(g.vertices.values()); cps = [v for v in vs if v.checkpoint_order]
    if not cps: return 1.0, 4
    cx = sum(v.x for v in vs)/len(vs); cy = sum(v.y for v in vs)/len(vs)
    mx = sum(v.x for v in cps)/len(cps); my = sum(v.y for v in cps)/len(cps)
    quad = lambda v: (v.x > cx) + 2*(v.y > cy)
    pop = {q: sum(1 for v in vs if quad(v) == q) for q in range(4)}
    have = {quad(v) for v in cps}
    return dist((mx, my), (cx, cy))/math.hypot(*CANVAS), sum(1 for q in range(4) if pop[q] >= 4 and q not in have)

def validate(g, min_checkpoints=10):
    why = []
    adj = undirected_adj(g)
    if len(hops_from(adj, 0)) != len(g.vertices): why.append('undirected graph is disconnected')
    cps = sorted((v for v in g.vertices.values() if v.checkpoint_order), key=lambda v: v.checkpoint_order)
    if len(cps) < min_checkpoints: why.append(f'only {len(cps)} checkpoints (<{min_checkpoints})')
    off, empty = checkpoint_spread(g)
    if off > MAX_CP_OFFSET: why.append(f'checkpoints bunched to one side (centroid {off:.0%} of the map diagonal off-centre, limit {MAX_CP_OFFSET:.0%})')
    if empty: why.append(f'{empty} populated map quadrant(s) hold no checkpoint')
    r = lap_route(g)
    if not r['path']:
        why.append(f"ordered checkpoint route breaks at vertex {r.get('failed_at')} (directed reachability)")
        return why
    if not dfs(g, 0)['cycle']: why.append('no cycle')
    if not any(len(adj[v]) == 1 and g.vertices[v].type == 'DeadEnd' for v in adj): why.append('no dead end')
    if sum(e.shortcut for e in g.edges.values()) < 2: why.append('fewer than 2 shortcuts')
    st = [v for v in g.vertices.values() if v.type == 'FuelStation']; nt = [v for v in g.vertices.values() if v.type == 'NitroPickup']
    if len(st) < 2: why.append('fewer than 2 fuel stations')
    if len(nt) < 3: why.append('fewer than 3 nitro pickups')
    # fuel feasibility along the lap: stations on the route reset the tank
    on = {v.id for v in st}; used = 0.0; worst = 0.0; path = r['path']
    for a, b in zip(path, path[1:]):
        used += fuel_of(g.edge_between(a, b)); worst = max(worst, used)
        if b in on: used = 0.0
    if worst > FUEL_PER_LEG_LIMIT: why.append(f'no feasible fuel plan (worst leg {worst:.0f} > {FUEL_PER_LEG_LIMIT:.0f})')
    # alternatives: block each edge of a leg's shortest path and look for a detour
    legs_alt = 0
    for leg in r['legs']:
        p = leg['path']
        for a, b in zip(p, p[1:]):
            e = g.edge_between(a, b); e.status = 'Blocked'
            ok = shortest_path(g, p[0], p[-1])['reachable']; e.status = 'Open'
            if ok: legs_alt += 1; break
    if legs_alt < 3: why.append(f'only {legs_alt} legs have an alternative route (<3)')
    return why

def safe_closures(g):
    """Edges that can be closed without breaking the ordered lap (checked, not assumed)."""
    out = []
    for e in g.edges.values():
        e.status = 'Blocked'; ok = bool(lap_route(g)['path']); e.status = 'Open'
        if ok: out.append(e.id)
    return out

# ---------------------------------------------------------------- generation
def generate_attempt(seed, layout='free', n=30, K=11, name='Generated', big=False):
    rng = random.Random(seed)
    pts = place_vertices(rng, n, layout, big)
    if len(pts) < 20: return None, ['could not place enough vertices']
    g, mst = build_graph(rng, pts, name)
    V = len(g.vertices)
    if len(mst) != V-1: return None, ['candidate graph disconnected: MST is a forest, not a tree']
    adj = undirected_adj(g)
    mst_ids = {e.id for e in mst}
    # extra roads: non-MST candidates whose endpoints are far apart in the MST -> long cycles
    madj = {v: set() for v in g.vertices}
    for e in mst: madj[e.u].add(e.v); madj[e.v].add(e.u)
    extras = []
    for e in g.edges.values():
        if e.id in mst_ids: continue
        h = hops_from(madj, e.u).get(e.v, 0)
        if h >= 3: extras.append((h, e))
    keep_ids = set(mst_ids)
    extras.sort(key=lambda t: (t[1].distance, t[1].id))
    chosen_extra = extras[:max(14, V//2) if big else max(8, V//3)]
    for _, e in chosen_extra: keep_ids.add(e.id)
    g.edges = {i: e for i, e in g.edges.items() if i in keep_ids}; g._rebuild()
    short = {e.id for _, e in sorted(chosen_extra, key=lambda t: (-t[0], t[1].id))[:2]}
    finish_edges(g, rng, mst, short)
    adj = undirected_adj(g)
    H = {v: hops_from(adj, v) for v in g.vertices}
    # --- backtracking #1: ordered checkpoints (subsequence of vertices sorted by polar angle)
    cx = sum(v.x for v in g.vertices.values())/V; cy = sum(v.y for v in g.vertices.values())/V
    a0 = math.atan2(g.vertices[0].y-cy, g.vertices[0].x-cx)
    ang = lambda v: (math.atan2(g.vertices[v].y-cy, g.vertices[v].x-cx)-a0) % (2*math.pi)
    cand = sorted((v for v in g.vertices if v != 0 and len(adj[v]) >= 2), key=ang)
    if len(cand) < K: return None, ['too few candidate vertices for the checkpoints']
    # Even spread: cut the angular order into K equal groups and allow exactly one checkpoint per
    # group (slot j = group j). Inside a group the candidates are tried in seeded-random order, so
    # layouts still differ from seed to seed. Without the group rule the first feasible selection
    # always packed every checkpoint into the first part of the sweep (one side of the map).
    group_of, pool = {}, []
    for j in range(K):
        grp = cand[j*len(cand)//K:(j+1)*len(cand)//K]
        rng.shuffle(grp)
        for item in grp: group_of[item] = j
        pool += grp
    def ok_cp(item, chosen):
        if group_of[item] != len(chosen): return False        # prunes: wrong slot for this vertex
        p = g.vertices[item]
        if any(dist((p.x, p.y), (g.vertices[c].x, g.vertices[c].y)) < 55 for c in chosen): return False
        prev = chosen[-1] if chosen else 0
        return H[prev].get(item, 99) <= 5
    pl = backtracking_place(pool, K, ok_cp, limit=20000)
    if not pl['valid']: return None, [f"checkpoint placement failed ({pl['states']} states explored)"]
    for i, vid in enumerate(pl['selection'], 1):
        g.vertices[vid].type = 'Checkpoint'; g.vertices[vid].checkpoint_order = i
    g.vertices[0].type = 'Start'
    route = lap_route(g)
    if not route['path']: return None, ['lap route not found after checkpoint placement']
    pos = {}
    for i, v in enumerate(route['path']): pos.setdefault(v, i)
    free = [v for v in g.vertices if v != 0 and g.vertices[v].type == 'Intersection' and len(adj[v]) >= 2]
    def near_route_pos(v): return pos.get(v, min((pos[u] for u in adj[v] if u in pos), default=len(route['path'])))
    # --- backtracking #2: fuel stations spread along the lap
    ordered = sorted(free, key=lambda v: (near_route_pos(v), v))
    def ok_far(min_d):
        return lambda item, chosen: all(dist((g.vertices[item].x, g.vertices[item].y), (g.vertices[c].x, g.vertices[c].y)) >= min_d for c in chosen)
    fs = backtracking_place(ordered, 4 if big else 3, ok_far(100 if big else 110), limit=5000)
    if not fs['valid']: return None, ['fuel station placement failed']
    for v in fs['selection']: g.vertices[v].type = 'FuelStation'
    # --- backtracking #3: nitro pickups (at least two off the lap route -> real detours)
    rest = [v for v in free if g.vertices[v].type == 'Intersection']
    off = [v for v in rest if v not in pos]; on = [v for v in rest if v in pos]
    nit = backtracking_place(off[:6]+on, 4, ok_far(70), limit=5000)
    if not nit['valid']: return None, ['nitro placement failed']
    for v in nit['selection']: g.vertices[v].type = 'NitroPickup'
    for v in g.vertices.values():
        if v.type == 'Intersection' and len(adj[v.id]) == 1: v.type = 'DeadEnd'
    if not any(v.type == 'DeadEnd' for v in g.vertices.values()):      # stub dead end fallback
        host = next((v for v in g.vertices.values() if v.type == 'Intersection'), None)
        if host:
            nid = max(g.vertices)+1; g.vertices[nid] = Vertex(nid, min(host.x+40, 660), min(host.y+40, 490), 'DeadEnd')
            e = Edge(max(g.edges)+1, host.id, nid, 56.0, 8.0, 1.2, 2); g.edges[e.id] = e; g._rebuild()
    # --- backtracking #4: obstacle edges (not bridges, spaced apart)
    br = bridges(g)
    elig = [e.id for e in g.edges.values() if e.id not in br and 0 not in (e.u, e.v) and not e.shortcut]
    def ok_obs(item, chosen):
        e = g.edges[item]
        return all(min(H[e.u].get(g.edges[c].u, 9), H[e.u].get(g.edges[c].v, 9), H[e.v].get(g.edges[c].u, 9)) >= 2 for c in chosen)
    # big tracks want more hurdles: ask for as many as the spacing rule allows
    hurdle_order = sorted(elig)
    if big: rng.shuffle(hurdle_order)
    for want in ((7, 6, 5) if big else (3,)):
        ob = backtracking_place(hurdle_order, want, ok_obs, limit=5000)
        if ob['valid']: break
    if big and not ob['valid']: return None, ['hurdle placement failed']
    for eid in ob['selection']:
        g.edges[eid].obstacle = 0.4; g.edges[eid].difficulty = min(5, g.edges[eid].difficulty+1)
    # --- one-way roads: added after the MST, kept only if directed validation still passes
    idx = {v: i for i, v in enumerate(route['path'])}
    oneway = []
    for e in sorted(g.edges.values(), key=lambda e: e.id):
        if len(oneway) == 3: break
        if e.id in br or e.shortcut or 0 in (e.u, e.v) or e.u not in idx or e.v not in idx or idx[e.u] == idx[e.v]: continue
        ou, ov = e.u, e.v
        if idx[ou] > idx[ov]: e.u, e.v = ov, ou
        e.directed = True; g._rebuild()
        if validate(g): e.directed = False; e.u, e.v = ou, ov; g._rebuild()
        else: oneway.append(e.id)
    g.meta = {'seed': seed, 'layout': layout, 'big': big, 'bridges': sorted(br), 'one_way': oneway,
              'backtracking_states': {'checkpoints': pl['states'], 'fuel': fs['states'], 'nitro': nit['states'], 'obstacles': ob['states']},
              'mst_edges': sorted(mst_ids)}
    if big: scale_fuel(g)
    why = validate(g)
    if not why:
        g.meta['safe_closures'] = safe_closures(g)
        if len(g.meta['safe_closures']) < 3: why.append('fewer than 3 safely closable roads')
        diff = {tuple(shortest_path(g, 0, c.id, p)['path']) for c in g.vertices.values() if c.checkpoint_order for p in ('Balanced','Speed','Economy','Safety')}
        per = {}
        for c in g.vertices.values():
            if c.checkpoint_order: per[c.id] = len({tuple(shortest_path(g, 0, c.id, p)['path']) for p in ('Balanced','Speed','Economy','Safety')})
        g.meta['preset_diverse_targets'] = sum(1 for n_ in per.values() if n_ > 1)
        if g.meta['preset_diverse_targets'] < 1: why.append('presets never choose different routes')
    return g, why

def generate(seed=1, layout='free', n=30, K=11, name='Generated', max_attempts=60, big=False):
    log = []
    for a in range(max_attempts):
        g, why = generate_attempt(seed*1000+a, layout, n, K, name, big)
        if g is not None and not why:
            g.meta['attempts'] = a+1; g.meta['rejections'] = log
            return g
        log.append({'attempt': a+1, 'reasons': why})
    raise RuntimeError(f'no valid circuit after {max_attempts} attempts; last reasons: {log[-1]}')

# ---------------------------------------------------------------- deliberately invalid demo (Challenge 1)
def invalid_example(g):
    """Copy of g with two flaws; the validator must reject it."""
    import copy
    b = copy.deepcopy(g)
    cp5 = next(v.id for v in b.vertices.values() if v.checkpoint_order == 5)
    for e in b.edges.values():                      # cut every road touching checkpoint 5
        if cp5 in (e.u, e.v): e.status = 'Blocked'
    return b, validate(b)

# ---------------------------------------------------------------- JSON
def to_json(g):
    return {'name': g.name, 'meta': getattr(g, 'meta', {}),
            'vertices': [vars(v) for v in g.vertices.values()],
            'edges': [vars(e) for e in g.edges.values()]}
def from_json(d):
    g = TrackGraph(d['name'], [Vertex(**v) for v in d['vertices']], [Edge(**e) for e in d['edges']]); g.meta = d.get('meta', {}); return g

if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--seed', type=int, default=1); ap.add_argument('--layout', default='free')
    ap.add_argument('--name', default='Generated'); ap.add_argument('--out', default='circuit.json'); a = ap.parse_args()
    g = generate(a.seed, a.layout, name=a.name); json.dump(to_json(g), open(a.out, 'w'), indent=1)
    from collections import Counter
    print(g.name, len(g.vertices), 'V', len(g.edges), 'E', Counter(v.type for v in g.vertices.values()), 'attempts', g.meta['attempts'])
