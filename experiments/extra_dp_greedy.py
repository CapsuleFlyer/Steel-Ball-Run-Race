"""Experiment 3 extras (brief sections 5.3 and 7): DP vs greedy vs exhaustive, plus the refuelling DP.

Adds what experiments/run_experiments.py does not cover. Results go to experiments/results/:
  experiment3b_greedy_counterexamples.csv  hand-made + random greedy-strictly-worse cases, each checked by exhaustive search
  experiment3b_random_study.csv            300 seeded random instances: how often / how badly greedy loses
  experiment3b_scaling.csv (+ .png)        0/1 knapsack DP: states and time vs items n and budget B
  experiment3c_refuel_scaling.csv (+ .png) refuelling DP: states and time vs stops m and tank C
  experiment3c_refuel_real_circuits.csv    refuelling DP on the built-in circuits with a tightened tank
Timing: 1 warm-up + 5 timed repetitions, mean / median / sd, algorithm calls only (no file I/O).
Run:  python experiments/extra_dp_greedy.py
"""
import csv, os, random, statistics, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))   # repo root, so `src` imports
from src import paths
from src.core.algorithms import knapsack_dp, greedy_pickups, build_circuit, checkpoint_route
from src.core.refuel_dp import refuel_plan, refuel_bruteforce, refuel_problem_from_route
RESULTS = paths.RESULTS
os.makedirs(RESULTS, exist_ok=True)

SEED = 2026


def write(name, rows):
    with open(os.path.join(RESULTS, name), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def timed(fn, reps=5):
    fn(); xs = []
    for _ in range(reps):
        t = time.perf_counter(); fn(); xs.append((time.perf_counter() - t) * 1000)
    return round(statistics.mean(xs), 4), round(statistics.median(xs), 4), round(statistics.pstdev(xs), 4)


def exhaustive(items, B):
    best, pick = 0, []
    for mask in range(1 << len(items)):
        sel = [items[i] for i in range(len(items)) if mask >> i & 1]
        if sum(x[1] for x in sel) <= B and sum(x[2] for x in sel) > best:
            best, pick = sum(x[2] for x in sel), [x[0] for x in sel]
    return best, pick


def fmt(items): return ' '.join(f'{i}(c={c},v={v})' for i, c, v in items)


def counterexamples():
    hand = [('supplied', [('A', 6, 30), ('B', 5, 24), ('C', 5, 24)], 10),
            ('team_case_1', [('P', 7, 15), ('Q', 5, 10), ('R', 5, 10)], 10),
            ('team_case_2', [('A', 11, 23), ('B', 10, 20), ('C', 10, 20), ('D', 1, 1)], 20)]
    rows = []
    for name, items, B in hand:
        d, g = knapsack_dp(items, B), greedy_pickups(items, B); ex, _ = exhaustive(items, B)
        assert d['benefit'] == ex, name
        assert g['benefit'] < d['benefit'], f'{name} is not a greedy-worse case'
        rows.append({'case': name, 'budget': B, 'items': fmt(items), 'dp_benefit': d['benefit'], 'dp_items': ';'.join(d['items']),
                     'greedy_benefit': g['benefit'], 'greedy_items': ';'.join(g['items']),
                     'greedy_loss': d['benefit'] - g['benefit'], 'exhaustive_optimum': ex, 'dp_matches_exhaustive': d['benefit'] == ex})
    return rows


def random_study(count=300):
    rng = random.Random(SEED); worse = 0; gaps = []; match = 0; rows = []; first = []
    for k in range(count):
        n = rng.randint(5, 12); items = [(f'I{i}', rng.randint(1, 12), rng.randint(1, 40)) for i in range(n)]; B = rng.randint(8, 40)
        d, g = knapsack_dp(items, B), greedy_pickups(items, B); ex, _ = exhaustive(items, B)
        match += d['benefit'] == ex; gap = d['benefit'] - g['benefit']
        if gap > 0:
            worse += 1; gaps.append(gap / d['benefit'])
            if len(first) < 5:
                first.append({'case': f'random_{k}', 'budget': B, 'items': fmt(items), 'dp_benefit': d['benefit'], 'dp_items': ';'.join(d['items']),
                              'greedy_benefit': g['benefit'], 'greedy_items': ';'.join(g['items']), 'greedy_loss': gap,
                              'exhaustive_optimum': ex, 'dp_matches_exhaustive': d['benefit'] == ex})
    rows.append({'instances': count, 'items_range': '5-12', 'budget_range': '8-40', 'seed': SEED, 'dp_equals_exhaustive': f'{match}/{count}',
                 'greedy_strictly_worse': worse, 'greedy_worse_pct': round(100 * worse / count, 1),
                 'mean_relative_loss_when_worse_pct': round(100 * statistics.mean(gaps), 1) if gaps else 0,
                 'max_relative_loss_pct': round(100 * max(gaps), 1) if gaps else 0})
    return rows, first


def knapsack_scaling():
    rng = random.Random(SEED); rows = []
    for n in (10, 20, 40, 80, 160):
        for B in (50, 100, 200, 400):
            items = [(f'I{i}', rng.randint(1, 25), rng.randint(1, 60)) for i in range(n)]
            res = knapsack_dp(items, B); m, med, sd = timed(lambda: knapsack_dp(items, B)); gm, _, _ = timed(lambda: greedy_pickups(items, B))
            rows.append({'n': n, 'budget': B, 'dp_states': res['states'], 'dp_ms_mean': m, 'dp_ms_median': med, 'dp_ms_sd': sd,
                         'greedy_ms_mean': gm, 'dp_benefit': res['benefit'], 'greedy_benefit': greedy_pickups(items, B)['benefit']})
    return rows


def refuel_scaling():
    rng = random.Random(SEED); rows = []; exact = 0
    for _ in range(150):                                                    # correctness first, untimed
        m = rng.randint(1, 5); C = rng.randint(4, 12)
        args = ([rng.randint(0, C + 1) for _ in range(m)], C, rng.randint(0, C), [rng.random() < .7 for _ in range(m)], rng.randint(1, 8), 2)
        a, b = refuel_plan(*args), refuel_bruteforce(*args)
        exact += a['feasible'] == b['feasible'] and (not a['feasible'] or (a['stop_time'], a['fuel_bought']) == (b['stop_time'], b['fuel_bought']))
    for m in (3, 6, 12, 24):
        for C in (50, 100, 200):
            d = [rng.randint(C // 4, C // 2) for _ in range(m)]; av = [True] * m
            res = refuel_plan(d, C, C, av, 40, 2); mean, med, sd = timed(lambda: refuel_plan(d, C, C, av, 40, 2), reps=3)
            rows.append({'stops_m': m, 'tank_C': C, 'max_buy': 40, 'table_size': res['table_size'], 'states_reached': res['states_reached'],
                         'feasible': res['feasible'], 'stop_time': res['stop_time'], 'ms_mean': mean, 'ms_median': med, 'ms_sd': sd,
                         'dp_equals_exhaustive_150_small_cases': f'{exact}/150'})
    return rows


def refuel_on_circuits():
    rows = []
    for i in range(3):
        g = build_circuit(i)
        path = checkpoint_route(g, 0, range(1, 13), 0, 'Balanced')['path']; two = path + path[1:]
        for tank in (100, 60, 45, 30):
            prob = refuel_problem_from_route(g, two, capacity=tank); stops = prob.pop('stops'); r = refuel_plan(**prob, stop_time=2)
            rows.append({'circuit': g.name, 'laps': 2, 'tank': tank, 'stops': ' '.join(map(str, stops)), 'leg_fuel': ' '.join(map(str, prob['demands'])),
                         'feasible': r['feasible'], 'stop_time': r['stop_time'], 'purchases(stop_index:units)': ' '.join(f'{j}:{a}' for j, a in r['purchases'])})
    return rows


def charts(scaling, refuel):
    try:
        import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    except Exception:
        print('matplotlib not installed: CSVs written, charts skipped'); return
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    for B in sorted({r['budget'] for r in scaling}):
        pts = [(r['n'], r['dp_ms_mean']) for r in scaling if r['budget'] == B]; ax[0].plot(*zip(*pts), marker='o', label=f'DP, B={B}')
    pts = [(r['n'], r['greedy_ms_mean']) for r in scaling if r['budget'] == 400]; ax[0].plot(*zip(*pts), 'k--', marker='x', label='greedy (B=400)')
    ax[0].set(xlabel='items n', ylabel='mean ms (5 runs)', title='0/1 knapsack: runtime vs n'); ax[0].set_yscale('log'); ax[0].legend(fontsize=8)
    ax[1].scatter([r['dp_states'] for r in scaling], [r['dp_ms_mean'] for r in scaling]); ax[1].set(xlabel='DP table cells (n+1)(B+1)', ylabel='mean ms', title='runtime tracks O(nB) states')
    fig.tight_layout(); fig.savefig(os.path.join(RESULTS, 'experiment3b_scaling.png'), dpi=130); plt.close(fig)
    fig, ax = plt.subplots(figsize=(6, 4.2))
    for m in sorted({r['stops_m'] for r in refuel}):
        pts = [(r['tank_C'], r['ms_mean']) for r in refuel if r['stops_m'] == m]; ax.plot(*zip(*pts), marker='o', label=f'm={m} stops')
    ax.set(xlabel='tank capacity C (units)', ylabel='mean ms (3 runs)', title='Refuelling DP: runtime vs C (max buy 40)'); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(os.path.join(RESULTS, 'experiment3c_refuel_scaling.png'), dpi=130); plt.close(fig)


def main():
    ce = counterexamples(); study, first = random_study(); write('experiment3b_greedy_counterexamples.csv', ce + first)
    write('experiment3b_random_study.csv', study); sc = knapsack_scaling(); write('experiment3b_scaling.csv', sc)
    rf = refuel_scaling(); write('experiment3c_refuel_scaling.csv', rf); write('experiment3c_refuel_real_circuits.csv', refuel_on_circuits())
    charts(sc, rf)
    s = study[0]
    print(f"greedy strictly worse in {s['greedy_strictly_worse']}/{s['instances']} random instances ({s['greedy_worse_pct']}%), "
          f"mean loss {s['mean_relative_loss_when_worse_pct']}%, max {s['max_relative_loss_pct']}%; DP == exhaustive {s['dp_equals_exhaustive']}")
    print('refuel DP == exhaustive:', rf[0]['dp_equals_exhaustive_150_small_cases'])


if __name__ == '__main__':
    main()
