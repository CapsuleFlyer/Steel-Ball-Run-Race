"""Reproducible five-study benchmark suite.

Writes summary CSVs, individual timing samples, exact generated graph inputs,
run metadata, and separate charts. Set SBR_BENCH_REPS to change repetitions.
"""
import csv
import datetime
import math
import os
import platform
import random
import statistics
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from src import paths
from src.core.algorithms import (
    Edge, MinHeapEvents, TrackGraph, Vertex, bfs, comparator_key, dfs,
    greedy_pickups, heap_sort, knapsack_dp, merge_sort, quick_sort,
    shortest_path, top_k,
)

OUT = paths.RESULTS
SEED = 20261201
REPS = max(3, int(os.environ.get('SBR_BENCH_REPS', '9')))
WARMUPS = 2
os.makedirs(OUT, exist_ok=True)


def write(name, rows):
    if rows:
        with open(os.path.join(OUT, name + '.csv'), 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def timed(fn, reps=REPS):
    for _ in range(WARMUPS):
        fn()
    samples = []
    for _ in range(reps):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return {
        'mean_ms': statistics.mean(samples),
        'median_ms': statistics.median(samples),
        'sd_ms': statistics.pstdev(samples),
        'samples_ms': samples,
    }


def make_graph(n, dense, seed):
    rng = random.Random(seed)
    vertices = [Vertex(i, rng.random() * 1000, rng.random() * 1000) for i in range(n)]
    edges = []
    for i in range(n - 1):
        distance = math.hypot(vertices[i].x - vertices[i + 1].x,
                              vertices[i].y - vertices[i + 1].y)
        edges.append(Edge(len(edges), i, i + 1, distance, 1, 1))
    probability = 0.12 if dense else min(0.015, 4 / n)
    for i in range(n):
        for j in range(i + 2, n):
            if rng.random() < probability:
                distance = math.hypot(vertices[i].x - vertices[j].x,
                                      vertices[i].y - vertices[j].y)
                edges.append(Edge(len(edges), i, j, distance,
                                  rng.randint(1, 10), 1, rng.randint(1, 5)))
    return TrackGraph('benchmark', vertices, edges)


def save_graph(g, label):
    write(label + '_vertices', [
        {'id': v.id, 'x': v.x, 'y': v.y, 'type': v.type}
        for v in sorted(g.vertices.values(), key=lambda item: item.id)
    ])
    write(label + '_edges', [
        {'id': e.id, 'u': e.u, 'v': e.v, 'distance': e.distance,
         'base_time': e.base_time, 'fuel_cost': e.fuel_cost,
         'difficulty': e.difficulty, 'directed': e.directed}
        for e in sorted(g.edges.values(), key=lambda item: item.id)
    ])


def experiment1():
    rows = []
    for n in (30, 60, 120, 240, 400):
        for dense in (False, True):
            kind = 'dense' if dense else 'sparse'
            g = make_graph(n, dense, SEED + n + (10000 if dense else 0))
            label = f'experiment1_{kind}_{n}'
            save_graph(g, label)
            b = bfs(g, 0)       # exhaust the full connected component for traversal metrics
            d = dfs(g, 0)
            if b['metrics'].visited != n or d['metrics'].visited != n:
                raise AssertionError(f'{label}: traversal did not visit every vertex')
            bt = timed(lambda: bfs(g, 0))
            dt = timed(lambda: dfs(g, 0))
            rows.append({
                'vertices': n, 'edges': len(g.edges), 'density': kind,
                'bfs_ms_mean': bt['mean_ms'], 'bfs_ms_median': bt['median_ms'],
                'bfs_ms_sd': bt['sd_ms'], 'dfs_ms_mean': dt['mean_ms'],
                'dfs_ms_median': dt['median_ms'], 'dfs_ms_sd': dt['sd_ms'],
                'bfs_visited': b['metrics'].visited,
                'bfs_examined_edges': b['metrics'].examined_edges,
                'dfs_visited': d['metrics'].visited,
                'dfs_examined_edges': d['metrics'].examined_edges,
                'dfs_cycle': d['cycle'],
            })
            for algorithm, result in (('bfs', bt), ('dfs', dt)):
                for sample, elapsed in enumerate(result['samples_ms'], 1):
                    rows[-1][algorithm + '_sample_' + str(sample)] = elapsed
    write('experiment1_bfs_dfs', rows)
    samples = []
    for row in rows:
        for algorithm in ('bfs', 'dfs'):
            for sample in range(1, REPS + 1):
                samples.append({'vertices': row['vertices'], 'density': row['density'],
                                'algorithm': algorithm, 'sample': sample,
                                'elapsed_ms': row[algorithm + '_sample_' + str(sample)]})
    write('experiment1_timing_samples', samples)


def experiment2():
    rows = []
    samples = []
    for n in (30, 60, 120, 240, 400):
        for dense in (False, True):
            kind = 'dense' if dense else 'sparse'
            g = make_graph(n, dense, SEED + 20000 + n + (10000 if dense else 0))
            label = f'experiment2_{kind}_{n}'
            save_graph(g, label)
            dijkstra = shortest_path(g, 0, n - 1, astar=False)
            astar = shortest_path(g, 0, n - 1, astar=True)
            if abs(dijkstra['cost'] - astar['cost']) > 1e-8:
                raise AssertionError(f'{label}: A* cost differs from Dijkstra')
            for algorithm, use_astar, result in (
                ('Dijkstra', False, dijkstra), ('A*', True, astar)
            ):
                timing = timed(lambda: shortest_path(g, 0, n - 1, astar=use_astar))
                rows.append({
                    'vertices': n, 'edges': len(g.edges), 'density': kind,
                    'algorithm': algorithm, 'mean_ms': timing['mean_ms'],
                    'median_ms': timing['median_ms'], 'sd_ms': timing['sd_ms'],
                    'expanded': result['metrics'].expanded,
                    'relaxed': result['metrics'].relaxed,
                    'heap_pushes': result['metrics'].heap_pushes,
                    'heap_pops': result['metrics'].heap_pops,
                    'path_cost': result['cost'], 'correct': True,
                })
                for sample, elapsed in enumerate(timing['samples_ms'], 1):
                    samples.append({'vertices': n, 'density': kind,
                                    'algorithm': algorithm, 'sample': sample,
                                    'elapsed_ms': elapsed})
    write('experiment2_dijkstra_astar', rows)
    write('experiment2_timing_samples', samples)


def experiment3():
    rng = random.Random(SEED + 3)
    rows = []
    samples = []
    cases = [
        ('provided', [('A', 6, 30), ('B', 5, 24), ('C', 5, 24)], 10),
        ('case2', [('A', 9, 20), ('B', 5, 11), ('C', 5, 11)], 10),
        ('case3', [('A', 8, 16), ('B', 4, 9), ('C', 4, 9)], 8),
    ]
    for label, items, budget in cases:
        dp = knapsack_dp(items, budget)
        greedy = greedy_pickups(items, budget)
        timing = timed(lambda: knapsack_dp(items, budget))
        best = max((
            sum(items[i][2] for i in range(len(items)) if mask >> i & 1)
            for mask in range(1 << len(items))
            if sum(items[i][1] for i in range(len(items)) if mask >> i & 1) <= budget
        ), default=0)
        if dp['benefit'] != best:
            raise AssertionError(f'{label}: DP disagrees with exhaustive optimum')
        rows.append({
            'case': label, 'items': len(items), 'budget': budget,
            'dp_benefit': dp['benefit'], 'dp_items': ';'.join(dp['items']),
            'greedy_benefit': greedy['benefit'],
            'greedy_items': ';'.join(greedy['items']), 'states': dp['states'],
            'dp_ms_mean': timing['mean_ms'], 'dp_ms_median': timing['median_ms'],
            'dp_ms_sd': timing['sd_ms'], 'exhaustive_optimum': best,
            'dp_matches_exhaustive': True,
        })
        for sample, elapsed in enumerate(timing['samples_ms'], 1):
            samples.append({'case': label, 'sample': sample, 'elapsed_ms': elapsed})
    for n in (10, 20, 40, 80):
        items = [(f'I{i}', rng.randint(1, 15), rng.randint(1, 30)) for i in range(n)]
        budget = 50
        dp = knapsack_dp(items, budget)
        greedy = greedy_pickups(items, budget)
        timing = timed(lambda: knapsack_dp(items, budget))
        rows.append({
            'case': f'scale_{n}', 'items': n, 'budget': budget,
            'dp_benefit': dp['benefit'], 'dp_items': ';'.join(dp['items']),
            'greedy_benefit': greedy['benefit'],
            'greedy_items': ';'.join(greedy['items']), 'states': dp['states'],
            'dp_ms_mean': timing['mean_ms'], 'dp_ms_median': timing['median_ms'],
            'dp_ms_sd': timing['sd_ms'], 'exhaustive_optimum': 'not_run',
            'dp_matches_exhaustive': 'not_run',
        })
        for sample, elapsed in enumerate(timing['samples_ms'], 1):
            samples.append({'case': f'scale_{n}', 'sample': sample, 'elapsed_ms': elapsed})
    write('experiment3_dp_greedy', rows)
    write('experiment3_timing_samples', samples)


def event_trial(n):
    events = MinHeapEvents()
    start = time.perf_counter()
    expected = []
    for i in range(n):
        trigger = i % 50
        priority = i % 6
        event_id = events.push(trigger, priority, 'road', i)
        expected.append((trigger, priority, event_id))
    insert_ms = (time.perf_counter() - start) * 1000
    start = time.perf_counter()
    popped = events.pop_due(100)
    extract_ms = (time.perf_counter() - start) * 1000
    if [item['id'] for item in popped] != [item[2] for item in sorted(expected)]:
        raise AssertionError('event heap did not preserve trigger/priority/insertion order')
    return insert_ms, extract_ms, events.operations


def experiment4():
    rows = []
    samples = []
    for n in (100, 500, 1000, 5000, 10000):
        for _ in range(WARMUPS):
            event_trial(n)
        inserts, extracts, operations = [], [], []
        for sample in range(1, REPS + 1):
            insert_ms, extract_ms, ops = event_trial(n)
            inserts.append(insert_ms)
            extracts.append(extract_ms)
            operations.append(ops)
            samples.append({'events': n, 'sample': sample,
                            'insert_ms': insert_ms, 'extract_ms': extract_ms,
                            'heap_operations': ops})
        rows.append({
            'events': n, 'insert_ms_mean': statistics.mean(inserts),
            'insert_ms_median': statistics.median(inserts),
            'insert_ms_sd': statistics.pstdev(inserts),
            'extract_ms_mean': statistics.mean(extracts),
            'extract_ms_median': statistics.median(extracts),
            'extract_ms_sd': statistics.pstdev(extracts),
            'heap_operations': int(statistics.median(operations)),
            'ordering_correct': True,
            'deterministic_key': '(triggerTime, priority, insertionSequence)',
        })
    write('experiment4_event_heap', rows)
    write('experiment4_timing_samples', samples)


def experiment5():
    rng = random.Random(SEED + 5)
    rows = []
    samples = []
    for n in (100, 500, 1000, 2500, 5000):
        base = [
            {'id': i, 'points': rng.randint(0, 100), 'wins': rng.randint(0, 5),
             'position_sum': rng.randint(1, 30), 'best_lap': rng.randint(30, 100)}
            for i in range(n)
        ]
        sorted_data = merge_sort(base)
        inputs = [
            ('random', base), ('sorted', sorted_data),
            ('reverse', list(reversed(sorted_data))),
            ('duplicates', [dict(x, points=10, wins=1, position_sum=5, best_lap=50) for x in base]),
        ]
        for kind, data in inputs:
            expected = merge_sort(data)
            for name, fn in (('merge', merge_sort), ('quick', quick_sort), ('heap', heap_sort)):
                if fn(data) != expected:
                    raise AssertionError(f'{name} failed correctness for n={n}, input={kind}')
                timing = timed(lambda: fn(data))
                rows.append({
                    'n': n, 'input': kind, 'algorithm': name,
                    'mean_ms': timing['mean_ms'], 'median_ms': timing['median_ms'],
                    'sd_ms': timing['sd_ms'], 'correct': True,
                })
                for sample, elapsed in enumerate(timing['samples_ms'], 1):
                    samples.append({'n': n, 'input': kind, 'algorithm': name,
                                    'sample': sample, 'elapsed_ms': elapsed})
            for k in (max(1, n // 20), max(1, n // 2), n):
                expected_top = expected[:k]
                if top_k(data, k) != expected_top:
                    raise AssertionError(f'top_k failed correctness for n={n}, k={k}, input={kind}')
                timing = timed(lambda: top_k(data, k))
                rows.append({
                    'n': n, 'input': kind, 'algorithm': f'topk_{k}',
                    'mean_ms': timing['mean_ms'], 'median_ms': timing['median_ms'],
                    'sd_ms': timing['sd_ms'], 'correct': True,
                })
                for sample, elapsed in enumerate(timing['samples_ms'], 1):
                    samples.append({'n': n, 'input': kind, 'algorithm': f'topk_{k}',
                                    'sample': sample, 'elapsed_ms': elapsed})
    write('experiment5_sort_topk', rows)
    write('experiment5_timing_samples', samples)


def charts():
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print('Charts skipped: matplotlib is not installed')
        return

    rows = list(csv.DictReader(open(os.path.join(OUT, 'experiment1_bfs_dfs.csv'), encoding='utf-8')))
    for density in ('sparse', 'dense'):
        subset = [r for r in rows if r['density'] == density]
        plt.figure(figsize=(8, 4.5))
        for algorithm, column in (('BFS', 'bfs_ms_median'), ('DFS', 'dfs_ms_median')):
            plt.plot([int(r['vertices']) for r in subset],
                     [float(r[column]) for r in subset], marker='o', label=algorithm)
        plt.xlabel('vertices'); plt.ylabel('median milliseconds')
        plt.title(f'Experiment 1: BFS vs DFS ({density})'); plt.legend()
        plt.tight_layout()
        plt.savefig(os.path.join(OUT, f'experiment1_{density}.png'), dpi=140)
        plt.close()

    rows = list(csv.DictReader(open(os.path.join(OUT, 'experiment2_dijkstra_astar.csv'), encoding='utf-8')))
    for density in ('sparse', 'dense'):
        plt.figure(figsize=(8, 4.5))
        for algorithm in ('Dijkstra', 'A*'):
            subset = [r for r in rows if r['density'] == density and r['algorithm'] == algorithm]
            plt.plot([int(r['vertices']) for r in subset],
                     [float(r['median_ms']) for r in subset], marker='o', label=algorithm)
        plt.xlabel('vertices'); plt.ylabel('median milliseconds')
        plt.title(f'Experiment 2: shortest path ({density})'); plt.legend()
        plt.tight_layout()
        plt.savefig(os.path.join(OUT, f'experiment2_{density}.png'), dpi=140)
        plt.close()

    rows = list(csv.DictReader(open(os.path.join(OUT, 'experiment4_event_heap.csv'), encoding='utf-8')))
    plt.figure(figsize=(8, 4.5))
    plt.plot([int(r['events']) for r in rows],
             [float(r['insert_ms_median']) for r in rows], marker='o', label='insert')
    plt.plot([int(r['events']) for r in rows],
             [float(r['extract_ms_median']) for r in rows], marker='o', label='extract')
    plt.xlabel('events'); plt.ylabel('median milliseconds')
    plt.title('Experiment 4: event heap'); plt.legend(); plt.tight_layout()
    plt.savefig(os.path.join(OUT, 'experiment4_event_heap.png'), dpi=140)
    plt.close()

    rows = list(csv.DictReader(open(os.path.join(OUT, 'experiment5_sort_topk.csv'), encoding='utf-8')))
    for algorithm in ('merge', 'quick', 'heap', 'topk'):
        plt.figure(figsize=(8, 4.5))
        for kind in ('random', 'sorted', 'reverse', 'duplicates'):
            subset = [r for r in rows if r['input'] == kind and
                      (r['algorithm'].startswith('topk_') if algorithm == 'topk'
                       else r['algorithm'] == algorithm)]
            if subset:
                plt.plot([int(r['n']) for r in subset],
                         [float(r['median_ms']) for r in subset], marker='o', label=kind)
        plt.xlabel('records'); plt.ylabel('median milliseconds')
        plt.title(f'Experiment 5: {algorithm}'); plt.legend()
        plt.tight_layout()
        plt.savefig(os.path.join(OUT, f'experiment5_{algorithm}.png'), dpi=140)
        plt.close()


def main():
    experiment1()
    experiment2()
    experiment3()
    experiment4()
    experiment5()
    metadata = [
        {'key': 'generated_utc', 'value': datetime.datetime.now(datetime.timezone.utc).isoformat()},
        {'key': 'python', 'value': sys.version.replace('\n', ' ')},
        {'key': 'platform', 'value': platform.platform()},
        {'key': 'seed', 'value': SEED},
        {'key': 'repetitions', 'value': REPS},
        {'key': 'warmups', 'value': WARMUPS},
        {'key': 'git_commit', 'value': os.environ.get('GIT_COMMIT', 'not_supplied')},
    ]
    write('experiment_run_metadata', metadata)
    charts()
    print('Five experiments completed; summaries, raw timing samples, graph inputs and metadata written to', OUT)


if __name__ == '__main__':
    main()
