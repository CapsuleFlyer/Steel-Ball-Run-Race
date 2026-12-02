"""Algorithm Lab data: runs the game's own algorithms with tracing switched on and turns the recorded trace into
something a page can show one step at a time.  No GUI code.

Nothing here is a copy of an algorithm: bfs / dfs / shortest_path / knapsack_dp / greedy_pickups / kruskal_mst /
backtracking_place / MinHeapEvents / merge_sort_trace / quick_sort / heap_sort are the same functions the race and the
championship call; this module only hands them a `trace` list (or, for the event queue, drives the real queue).
"""
from __future__ import annotations
import itertools, math, random
from src.core.algorithms import (bfs, dfs, shortest_path, knapsack_dp, greedy_pickups, backtracking_place, kruskal_mst,
                                 MinHeapEvents, merge_sort, merge_sort_trace, quick_sort, heap_sort, top_k, counting_key)
from src.engine import planner as P
from src.engine.race import Race, PRIORITY, LABEL

# key, label, group
ALGOS = (('bfs', 'BFS', 'graph'), ('dfs', 'DFS', 'graph'), ('dij', 'DIJKSTRA', 'route'), ('ast', 'A*', 'route'),
         ('dp', 'DP KNAPSACK', 'resource'), ('greedy', 'GREEDY', 'resource'), ('back', 'BACKTRACKING', 'build'),
         ('mst', 'KRUSKAL MST', 'build'), ('heap', 'EVENT HEAP', 'events'), ('merge', 'MERGE SORT', 'sort'),
         ('quick', 'QUICK SORT', 'sort'), ('hsort', 'HEAP SORT', 'sort'))
GROUP_COLOUR = {'graph': 'pink', 'route': 'gold', 'resource': 'green', 'build': 'teal', 'events': 'orange', 'sort': 'purple'}
GRAPH_KEYS = ('bfs', 'dfs', 'dij', 'ast')
MAP_KEYS = GRAPH_KEYS+('back', 'mst')
TARGET_KEYS = ('bfs', 'dij', 'ast')                              # these search for a destination; Q/E changes it
ITEM_CASES = (('BRIEF EXAMPLE', [('A', 6, 30), ('B', 5, 24), ('C', 5, 24)], 10),
              ('CASE 2', [('A', 1, 60), ('B', 2, 100), ('C', 3, 120)], 5),           # greedy 160, DP 220
              ('CASE 3', [('A', 5, 11), ('B', 4, 8), ('C', 4, 8)], 8))               # greedy 11, DP 16


def datasets(key, ctx):
    """Choices the Q/E keys cycle through for this algorithm: [(label, value)]."""
    if key in TARGET_KEYS: return [(label, v) for v, label in ctx.stops]
    if key in ('dp', 'greedy'): return [(n, (items, budget)) for n, items, budget in ITEM_CASES]+[('THIS TRACK', None)]
    if key == 'heap': return [('TIES', 'ties'), ('CANCELLED', 'cancel')]
    if key == 'back': return [('4 STATIONS', 4), ('5 TIGHT', 5)]
    return [('', None)]


# ---------------------------------------------------------------- graph search (BFS, DFS, Dijkstra, A*)
def graph_run(key, g, a, b, preset='Balanced'):
    trace = []
    if key == 'bfs': r = bfs(g, a, b, trace)
    elif key == 'dfs': r = dfs(g, a, trace)
    else: r = shortest_path(g, a, b, preset, key == 'ast', trace)
    path = r.get('path', []) if key != 'dfs' else []
    return dict(kind='graph', key=key, a=a, b=b, preset=preset, trace=trace, path=path, result=r, steps=max(1, len(trace)))


def graph_state(run, i):
    """What the map shows after step i (0-based): visited vertices, queue/stack, newest roads, running counters."""
    tr = run['trace'][:i+1]
    if not tr: return dict(visited=[], current=None, frontier=[], new=[], tree=[], cycles=[], m={}, done=True, step=None)
    seen, visited, tree, cycles = set(), [], [], []
    for s in tr:
        n = s['node']
        if n not in seen: seen.add(n); visited.append(n)
        if run['key'] == 'dfs':
            if s['kind'] == 'visit' and s['from'] is not None: tree.append((s['from'], n))
            if s['kind'] == 'cycle': cycles.append((n, s['to']))
        else:
            tree += [(n, v) for v, _ in s['new']]
    s = tr[-1]
    frontier = s['stack'] if run['key'] == 'dfs' else s['frontier']
    new = [s['to']] if run['key'] == 'dfs' and s['kind'] == 'cycle' else ([] if run['key'] == 'dfs' else [v for v, _ in s['new']])
    return dict(visited=visited, current=s['node'], frontier=list(frontier), new=new, tree=tree, cycles=cycles, m=s['m'],
                done=i >= len(run['trace'])-1, step=s)


def step_text(run, st, labels):
    s = st['step']
    if s is None: return 'NOTHING TO SHOW'
    name = labels.get(s['node'], str(s['node']))
    k = run['key']
    if k == 'bfs':
        if s.get('done'): return f'REACHED {name}: STOP. PATH HAS {len(run["path"])-1} ROADS'
        return f'TAKE {name} OFF THE QUEUE, QUEUE {len(s["new"])} NEW'
    if k == 'dfs':
        if s['kind'] == 'cycle': return f'ROAD FROM {name} BACK TO {labels.get(s["to"], s["to"])}: A CYCLE'
        return f'GO DEEPER TO {name}' if s['from'] is not None else f'START AT {name}'
    if s.get('done'): return f'REACHED {name} AT COST {s["g"]:.2f}: STOP'
    return f'EXPAND {name} AT COST {s["g"]:.2f}, {len(s["new"])} ROADS IMPROVED'


# ---------------------------------------------------------------- DP and greedy
def exhaustive(items, budget):
    best = 0
    for r in range(len(items)+1):
        for combo in itertools.combinations(items, r):
            if sum(c for _, c, _ in combo) <= budget: best = max(best, sum(v for _, _, v in combo))
    return best


def item_run(key, items, budget, name):
    dt, gt = [], []
    dp = knapsack_dp(items, budget, dt); gr = greedy_pickups(items, budget, gt)
    steps = len(items)+1 if key == 'dp' else max(1, len(gt))
    return dict(kind=key, name=name, items=items, budget=budget, table=dt[0], dp=dp, greedy=gr, gtrace=gt, steps=steps,
                exhaustive=exhaustive(items, budget) if len(items) <= 14 else None)


# ---------------------------------------------------------------- track building (Kruskal, backtracking)
def mst_run(g):
    trace = []; tree = kruskal_mst(g, trace)
    return dict(kind='mst', trace=trace, tree=[e.id for e in tree], steps=max(1, len(trace)), total=sum(e.distance for e in tree))


def back_run(g, k=3, min_d=110):
    """Fuel-station placement exactly as the generator does it: candidates in order, one rule (stations at least
    min_d map units apart), backtracking_place tries, prunes and backs up."""
    cands = [v for v in sorted(g.vertices) if v != 0 and not g.vertices[v].checkpoint_order]
    def far(item, chosen):
        a = g.vertices[item]
        return all(math.dist((a.x, a.y), (g.vertices[c].x, g.vertices[c].y)) >= min_d for c in chosen)
    trace = []
    r = backtracking_place(cands, k, far, limit=5000, trace=trace)
    return dict(kind='back', cands=cands, k=k, min_d=min_d, trace=trace, selection=r.get('selection', []), valid=r.get('valid', False),
                states=r.get('states', len(trace)), steps=max(1, len(trace)))


def back_state(run, i):
    tr = run['trace'][:i+1]
    if not tr: return dict(chosen=[], tried=None, ok=True, rejected=[], n=0, backs=0, final=True)
    n, idx, chosen, ok = tr[-1]
    rejected = sorted({run['cands'][j] for _, j, _, good in tr if not good})
    backs = sum(1 for a, b in zip(tr, tr[1:]) if len(b[2]) < len(a[2]))
    return dict(chosen=list(chosen)+([run['cands'][idx]] if ok else []), tried=run['cands'][idx], ok=ok, rejected=rejected, n=n, backs=backs,
                final=i >= len(run['trace'])-1)


# ---------------------------------------------------------------- the event heap
def heap_run(g, scenario='ties'):
    """Schedule events in a scrambled order, then let the real MinHeapEvents hand them back one trigger time at a
    time.  Several events share a trigger time, so the (triggerTime, priority, insertionSequence) order is visible;
    in the 'cancel' scenario the highest-priority one is cancelled first and skipped on the way out (lazy deletion)."""
    edges = [e.id for e in g.edges.values() if not e.shortcut]
    short = [e.id for e in g.edges.values() if e.shortcut]
    st = [v.id for v in g.vertices.values() if v.type == 'FuelStation']
    nit = [v.id for v in g.vertices.values() if v.type == 'NitroPickup']
    plan = [(12, 'oil', edges[2]), (12, 'block', edges[5]), (5, 'oil', edges[8]), (12, 'booster', nit[0] if nit else 0),
            (12, 'station_off', st[0] if st else 0), (20, 'block', edges[11]), (12, 'speed', edges[14]), (12, 'shortcut_close', short[0] if short else edges[1])]
    q = MinHeapEvents(); ids = []
    for t, kind, target in plan:
        ids.append((q.push(t, PRIORITY[kind], kind, target), t, PRIORITY[kind], kind, target))
    cancelled = []
    if scenario == 'cancel':
        victim = next(x for x in ids if x[3] == 'block' and x[1] == 12); q.cancel(victim[0]); cancelled.append(victim[0])
    steps = []
    for t in sorted({x[1] for x in ids}):
        due = sorted((tr, pr, eid) for tr, pr, eid, _ in q.heap if tr <= t)
        fired = q.pop_due(t)
        fired_ids = [e['id'] for e in fired]
        order = [(eid, 'FIRED' if eid in fired_ids else 'SKIPPED') for _, _, eid in due]
        steps.append(dict(time=t, order=order, ops=q.operations, size=len(q.heap)))
    return dict(kind='heap', scenario=scenario, inserted=ids, cancelled=cancelled, steps_data=steps, steps=len(steps), ops=q.operations)


# ---------------------------------------------------------------- sorting
def standings(n=10):
    """Ten racers with a deliberate tie on every championship tie-break, so the racer-ID rule decides (ids 3 and 7)."""
    spec = [(25, 2, 5, 41.2), (18, 1, 7, 42.0), (18, 0, 8, 41.5), (15, 1, 8, 43.1), (15, 1, 8, 43.1), (12, 0, 9, 44.0),
            (25, 2, 5, 40.9), (10, 0, 11, 45.2), (8, 0, 12, 46.0), (18, 1, 7, 42.0)]
    spec = spec[:n]
    return [dict(id=i, points=p, wins=w, position_sum=s, best_lap=l) for i, (p, w, s, l) in enumerate(spec)]


def sort_run(key):
    rows = standings(); ref = merge_sort(rows); trace = []
    if key == 'merge': out, raw = merge_sort_trace(rows); steps = [dict(kind=s[0], depth=s[1], left=[r['id'] for r in s[2]], right=[r['id'] for r in s[3]],
                                                                       out=[r['id'] for r in s[4]] if s[0] == 'merge' else []) for s in raw]
    elif key == 'quick':
        out = quick_sort(rows, trace=trace)
        steps = [dict(lo=lo, hi=hi, pivot=pr['id'], order=[r['id'] for r in snap]) for lo, hi, pr, snap in trace]
    else:
        out = heap_sort(rows, trace=trace)
        steps = [dict(taken=x['id'], left=left, out=[r['id'] for r in out[:i+1]]) for i, (x, left) in enumerate(trace)]
    return dict(kind='sort', key=key, rows=rows, order=[r['id'] for r in out], agree=out == ref, log=steps, steps=max(1, len(steps)))


_counts = {}
def sort_counts():
    """Comparisons made by each sort for a few input sizes, counted at the championship comparator, plus top-k."""
    if _counts: return _counts
    rng = random.Random(11)
    for n in (10, 200):
        rows = [dict(id=i, points=rng.randint(0, 60), wins=rng.randint(0, 3), position_sum=rng.randint(3, 40), best_lap=round(rng.uniform(40, 60), 1)) for i in range(n)]
        row = {}
        for name, f in (('merge', merge_sort), ('quick', quick_sort), ('hsort', heap_sort)):
            c = [0]; out = f(rows, counting_key(c)); row[name] = c[0]
        c = [0]; top = top_k(rows, 3, counting_key(c)); row['topk3'] = c[0]
        row['topk_ok'] = [r['id'] for r in top] == [r['id'] for r in merge_sort(rows)[:3]]
        _counts[n] = row
    return _counts


# ---------------------------------------------------------------- one call for the page
def build(key, ctx, choice=None, preset='Balanced'):
    """The run for algorithm `key` on circuit context `ctx`.  choice = the value picked with Q/E (see datasets())."""
    g = ctx.track
    if key in GRAPH_KEYS:
        b = choice if choice is not None else P.checkpoint_ids(g)[min(5, len(P.checkpoint_ids(g))-1)]
        return graph_run(key, g, P.START, b, preset)
    if key in ('dp', 'greedy'):
        if choice is None:
            race = Race(g); return item_run(key, [(i, c, v) for i, c, v in race.pickup_items], race.pickup_budget, 'THIS TRACK')
        items, budget = choice; return item_run(key, items, budget, 'CASE')
    if key == 'mst': return mst_run(g)
    if key == 'back':
        k, d = (4, 150) if choice in (None, 4) else (5, 200)
        return back_run(g, k, d)
    if key == 'heap': return heap_run(g, choice or 'ties')
    return sort_run(key)
