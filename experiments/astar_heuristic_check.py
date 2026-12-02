"""A* heuristic audit (brief section 5.2 / Experiment 2): is the heuristic admissible and consistent?

The game's A* uses  h_t(v) = scale * straight_line(v, t), where scale is the minimum
open-edge ratio cost(e)/EuclideanLength(u,v). This ratio remains a lower bound even
when stored road distance has been rounded down below the geometric endpoint distance.
This script checks, for every circuit and preset:

  premise      edges with distance < straight-line length
  consistency  h(u) <= cost(u,v) + h(v) for every directed traversal and every target
  admissible   h(u) <= true Dijkstra cost(u, t) for every pair
  optimal      A* cost == Dijkstra cost for every ordered pair
  expansions   how often A* expands fewer / equal / more vertices than Dijkstra

Writes experiments/results/experiment2b_astar_heuristic.csv (+ a per-edge premise list) and
prints a summary.  Only reads the algorithm code; edits no existing file.
Run:  python experiments/astar_heuristic_check.py
"""
import csv, math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))   # repo root, so `src` imports
from src import paths
from src.core.algorithms import build_circuit, shortest_path
RESULTS = paths.RESULTS
os.makedirs(RESULTS, exist_ok=True)

PRESETS = ('Distance', 'Balanced', 'Speed', 'Economy', 'Safety')
EPS = 1e-9


def straight(g, u, v):
    a, b = g.vertices[u], g.vertices[v]
    return math.hypot(a.x - b.x, a.y - b.y)


def circuits():
    for i in range(3):
        yield build_circuit(i)
    try:
        from src.core.track_generator import generate
        for seed in (1, 2, 3):
            for layout in ('free', 'palm'):
                g = generate(seed, layout); g.name = f'{layout}-seed{seed}'; yield g
    except Exception as exc:                                  # generator is optional here
        print('note: generated circuits skipped:', exc)


def audit(g, preset):
    edges = [e for e in g.edges.values() if e.status != 'Blocked']
    ratios = []
    for e in edges:
        geometric = straight(g, e.u, e.v)
        if geometric > 0:
            ratios.append(g.edge_cost(e, preset) / geometric)
    scale = min(ratios) if ratios else 0.0
    h = lambda v, t: scale * straight(g, v, t)
    short = [e for e in edges if e.distance + EPS < straight(g, e.u, e.v)]
    ids = sorted(g.vertices)
    true = {s: {t: shortest_path(g, s, t, preset)['cost'] for t in ids} for s in ids}
    cons = adm = mismatch = fewer = equal = more = pairs = 0
    exp_d = exp_a = 0
    for t in ids:
        for u in ids:
            for v, e in g.neighbors(u):
                if h(u, t) > g.edge_cost(e, preset) + h(v, t) + EPS: cons += 1
            if true[u][t] < float('inf') and h(u, t) > true[u][t] + EPS: adm += 1
    for s in ids:
        for t in ids:
            d = shortest_path(g, s, t, preset); a = shortest_path(g, s, t, preset, astar=True)
            pairs += 1
            if abs(d['cost'] - a['cost']) > 1e-7 and not (d['cost'] == a['cost']): mismatch += 1
            de, ae = d['metrics'].expanded, a['metrics'].expanded; exp_d += de; exp_a += ae
            fewer += ae < de; equal += ae == de; more += ae > de
    return {'circuit': g.name, 'preset': preset, 'edges': len(edges), 'scale': round(scale, 6),
            'edges_shorter_than_straight_line': len(short), 'consistency_violations': cons,
            'admissibility_violations': adm, 'pairs': pairs, 'astar_cost_mismatches': mismatch,
            'astar_fewer_expanded': fewer, 'astar_equal_expanded': equal, 'astar_more_expanded': more,
            'mean_expanded_dijkstra': round(exp_d / pairs, 2), 'mean_expanded_astar': round(exp_a / pairs, 2)}, short


def main():
    rows, shorts = [], []
    for g in circuits():
        for preset in PRESETS:
            row, short = audit(g, preset); rows.append(row)
            if preset == 'Distance':
                for e in short:
                    shorts.append({'circuit': g.name, 'edge': e.id, 'u': e.u, 'v': e.v, 'distance': e.distance,
                                   'straight_line': round(straight(g, e.u, e.v), 2),
                                   'shortfall': round(straight(g, e.u, e.v) - e.distance, 2)})
    with open(os.path.join(RESULTS, 'experiment2b_astar_heuristic.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    if shorts:
        with open(os.path.join(RESULTS, 'experiment2b_edges_shorter_than_straight_line.csv'), 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(shorts[0])); w.writeheader(); w.writerows(shorts)
    print(f"{'circuit':16}{'preset':10}{'short':>6}{'cons':>6}{'adm':>6}{'cost!=':>8}{'fewer':>7}{'eq':>6}{'more':>6}")
    for r in rows:
        print(f"{r['circuit']:16}{r['preset']:10}{r['edges_shorter_than_straight_line']:>6}{r['consistency_violations']:>6}"
              f"{r['admissibility_violations']:>6}{r['astar_cost_mismatches']:>8}{r['astar_fewer_expanded']:>7}"
              f"{r['astar_equal_expanded']:>6}{r['astar_more_expanded']:>6}")


if __name__ == '__main__':
    main()
