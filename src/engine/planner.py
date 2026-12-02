"""Route Planner data, shared by the Route Planner page, the in-race route overlay and the algorithm drawer.

Everything here calls the game's own algorithms (src/core/algorithms.py: bfs, dfs, shortest_path, checkpoint_route,
alternative_paths, dead_ends), so what the pages show is what the race uses.  No GUI code.

Two kinds of plan:
  * point to point: a route from vertex a to vertex b.
  * full lap: START -> every mandatory checkpoint in order -> FINISH, planned leg by leg (checkpoint_route), so a
    route can never skip a checkpoint.
"""
from __future__ import annotations
from src.core.algorithms import (Metrics, bfs, dfs, shortest_path, checkpoint_route, alternative_paths, dead_ends)

PRESETS = ('Balanced', 'Speed', 'Economy', 'Safety')
START = 0
ALT_LIMITS = dict(max_paths=4, max_edges=14, max_states=20000)        # bounded DFS: enumerating every path is exponential


# ---------------------------------------------------------------- what can be picked
def stop_label(v):
    if v.type in ('Start', 'Finish') or v.id == START: return 'START'
    if v.checkpoint_order: return f'CP {v.checkpoint_order}'
    return {'FuelStation': 'STATION', 'NitroPickup': 'NITRO', 'DeadEnd': 'DEAD END'}.get(v.type, 'JUNCTION') + f' {v.id}'


def stops(g):
    """[(vertex id, label)] in a sensible order: start, checkpoints 1..n, fuel stations, nitro pickups, junctions, dead ends."""
    def rank(v):
        if v.id == START: return (0, 0, v.id)
        if v.checkpoint_order: return (1, v.checkpoint_order, v.id)
        return ({'FuelStation': 2, 'NitroPickup': 3, 'DeadEnd': 5}.get(v.type, 4), 0, v.id)
    return [(v.id, stop_label(v)) for v in sorted(g.vertices.values(), key=rank)]


def checkpoint_ids(g):
    return [v.id for v in sorted((v for v in g.vertices.values() if v.checkpoint_order), key=lambda v: v.checkpoint_order)]


# ---------------------------------------------------------------- running the algorithms
def _total(parts):
    out = Metrics()
    for m in parts:
        for k, val in vars(m).items(): setattr(out, k, getattr(out, k)+val)
    return out


def describe(g, path, preset):
    """Numbers for a route: roads, distance, time, fuel and the scalar cost the preset optimises."""
    if not path: return None
    s = g.path_stats(path, preset) if len(path) > 1 else dict(distance=0.0, time=0.0, fuel=0.0, cost=0.0)
    return dict(path=list(path), roads=len(path)-1, distance=s['distance'], time=s['time'], fuel=s['fuel'], cost=s['cost'])


def _bfs_chain(g, a, targets):
    path, ms, cur = [a], [], a
    for t in targets:
        r = bfs(g, cur, t); ms.append(r['metrics'])
        if not r['path']: return [], _total(ms)
        path += r['path'][1:]; cur = t
    return path, _total(ms)


def _dijkstra(g, a, b, preset, astar, lap):
    """(path, cost, metrics) point to point, or checkpoint by checkpoint for a lap."""
    if lap:
        r = checkpoint_route(g, START, checkpoint_ids(g), START, preset, astar)
        ms = [leg['metrics'] for leg in r.get('legs', [])]
        if not r['path']: return [], float('inf'), _total(ms)
        return r['path'], sum(leg['cost'] for leg in r['legs']), _total(ms)
    r = shortest_path(g, a, b, preset, astar)
    return r['path'], r['cost'], r['metrics']


def plan(g, a, b, preset='Balanced', lap=False):
    """Run BFS, DFS, Dijkstra, A* and the bounded alternative-route search for one request.
    Returns a dict of plain data (paths are lists of vertex ids; an unreachable route has path == [])."""
    targets = checkpoint_ids(g)+[START] if lap else [b]
    start = START if lap else a
    end = START if lap else b
    b_path, b_m = _bfs_chain(g, start, targets)
    d_path, d_cost, d_m = _dijkstra(g, a, b, preset, False, lap)
    a_path, a_cost, a_m = _dijkstra(g, a, b, preset, True, lap)
    reach = bfs(g, start)
    walk = dfs(g, start)
    alts = {'paths': [], 'states': 0} if lap or not d_path else alternative_paths(g, a, b, d_path, **ALT_LIMITS)
    return dict(
        a=start, b=end, preset=preset, lap=lap, reachable=bool(d_path),
        bfs=dict(info=describe(g, b_path, preset), metrics=b_m),
        dijkstra=dict(info=describe(g, d_path, preset), cost=d_cost, metrics=d_m),
        astar=dict(info=describe(g, a_path, preset), cost=a_cost, metrics=a_m),
        same_cost=bool(d_path) and abs(d_cost-a_cost) < 1e-9,
        alts=alts, reach_cps=sorted(v.checkpoint_order for v in g.vertices.values() if v.checkpoint_order and v.id in reach['reachable']),
        reach_count=len(reach['reachable']), reach_metrics=reach['metrics'],
        cycle=walk['cycle'], components=len(walk['components']), dfs_metrics=walk['metrics'], dead=dead_ends(g))


def compare_presets(g, a, b, lap=False):
    """One route per preset, so the page can show that different objectives choose different roads.
    [(preset, info, differs from Balanced)]"""
    rows, base = [], None
    for p in PRESETS:
        path, cost, _ = _dijkstra(g, a, b, p, False, lap)
        info = describe(g, path, p)
        if base is None: base = path
        rows.append((p, info, path != base))
    return rows


# ---------------------------------------------------------------- the live race
def live_leg(race, r, preset=None):
    """Plan for the player's next leg: from the junction they reach next to the checkpoint they are heading for,
    on the live graph (blocked roads are excluded), so a closure changes the route at once.
    Returns the same shape as plan() restricted to what the overlay and drawer need."""
    from src.engine import advisor
    vertex, _, next_cp, lap = advisor.position(race, r)
    goal = race.checkpoints[next_cp-1] if next_cp <= len(race.checkpoints) else 0
    preset = preset or race.preset
    g = race.g
    dj = shortest_path(g, vertex, goal, preset)
    aa = shortest_path(g, vertex, goal, preset, True)
    rows = []
    for p in PRESETS:
        x = dj if p == preset else shortest_path(g, vertex, goal, p)
        rows.append((p, describe(g, x['path'], p), x['path'] != dj['path'] if p != preset else False))
    return dict(a=vertex, b=goal, preset=preset, reachable=bool(dj['path']),
                dijkstra=dict(info=describe(g, dj['path'], preset), cost=dj['cost'], metrics=dj['metrics']),
                astar=dict(info=describe(g, aa['path'], preset), cost=aa['cost'], metrics=aa['metrics']),
                same_cost=bool(dj['path']) and abs(dj['cost']-aa['cost']) < 1e-9, presets=rows)
