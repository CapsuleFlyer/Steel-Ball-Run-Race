"""Fail-fast checks for generated experiment CSVs.

Run in this order:
  python experiments/astar_heuristic_check.py
  python experiments/run_experiments.py
  python experiments/validate_results.py
"""
import csv
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from src import paths

OUT = paths.RESULTS


def read(name):
    path = os.path.join(OUT, name + '.csv')
    if not os.path.isfile(path):
        raise AssertionError(f'missing result file: {path}')
    with open(path, newline='', encoding='utf-8') as source:
        rows = list(csv.DictReader(source))
    if not rows:
        raise AssertionError(f'empty result file: {path}')
    return rows


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    graph = read('experiment1_bfs_dfs')
    require(all(r.get('dfs_ms_median') for r in graph),
            'Experiment 1 must include repeated DFS timing summaries')
    require({r['density'] for r in graph} == {'sparse', 'dense'},
            'Experiment 1 must include sparse and dense graphs')
    require(all(r['bfs_visited'] == r['vertices'] and
                r['dfs_visited'] == r['vertices'] for r in graph),
            'BFS/DFS must visit all vertices in the connected benchmark graphs')
    read('experiment1_timing_samples')

    routing = read('experiment2_dijkstra_astar')
    require({r['density'] for r in routing} == {'sparse', 'dense'},
            'Experiment 2 must include sparse and dense graphs')
    require(all(r['correct'] == 'True' for r in routing),
            'Experiment 2 contains a failed A*/Dijkstra correctness check')
    read('experiment2_timing_samples')

    dp = read('experiment3_dp_greedy')
    require(all(r['dp_matches_exhaustive'] in ('True', 'not_run') for r in dp),
            'Experiment 3 DP/exhaustive comparison failed')
    read('experiment3_timing_samples')

    events = read('experiment4_event_heap')
    require(all(r['ordering_correct'] == 'True' for r in events),
            'Experiment 4 event ordering check failed')
    read('experiment4_timing_samples')

    sorting = read('experiment5_sort_topk')
    require(all(r['correct'] == 'True' for r in sorting),
            'Experiment 5 sorting/top-k correctness check failed')
    read('experiment5_timing_samples')

    heuristic = read('experiment2b_astar_heuristic')
    for row in heuristic:
        for field in ('consistency_violations', 'admissibility_violations',
                      'astar_cost_mismatches'):
            require(int(row[field]) == 0,
                    f"A* audit failed: {row['circuit']} / {row['preset']} / {field}={row[field]}")

    read('experiment_run_metadata')
    print('Experiment results validation passed.')


if __name__ == '__main__':
    main()
