"""Refuelling dynamic programme (project brief, Act 3, Problem B).

Standalone module: it imports nothing from the game, so it can be dropped in
beside algorithms.py without editing any existing file.

Model
-----
A fixed route has ordered stops 0..m-1 (stop 0 is where the racer starts) and a
destination m.  demands[j] is the fuel needed to drive from stop j to stop j+1.
At an available station the racer may buy `a` units, 0 <= a <= min(C - f, max_buy);
any purchase a > 0 costs a fixed `stop_time`.  At any other stop nothing can be bought.

    dp[j][f] = least (stop_time, fuel_bought) on arrival at stop j holding f units

    transition (f + a >= demands[j]):
        dp[j+1][f + a - demands[j]]  <-  dp[j][f] + (stop_time if a > 0 else 0, a)

Base case: dp[0][start_fuel] = (0, 0).  The destination is feasible if any
dp[m][f] is reachable.  Ties are broken by (stop time, fuel bought, arrival fuel),
and the table is filled in a fixed order, so the plan is deterministic.

Complexity: (m+1)(C+1) states, up to (max_buy+1) transitions each, so
O(m * C * min(C, max_buy)), i.e. O(m C^2) when max_buy >= C.  Unreachable states
are skipped.  Nitro (2x fuel burn) is not modelled: this plan is for normal driving.

Fractional fuel: use to_units()/refuel_problem_from_route(scale=k).  Demands are
rounded UP and capacity / start fuel / max_buy rounded DOWN, so a plan that is
feasible in units is feasible in the real (fractional) game.  Scale k multiplies the
number of fuel states per stop by k (tenths of a unit => 10x more states).
"""
from __future__ import annotations
from math import ceil, floor

__all__ = ['to_units', 'refuel_plan', 'refuel_bruteforce', 'refuel_problem_from_route']


def to_units(x, scale=1, mode='ceil'):
    """Convert a real fuel amount to integer units. 'ceil' for demands, 'floor' for supply."""
    v = x * scale
    return int(ceil(v - 1e-9)) if mode == 'ceil' else int(floor(v + 1e-9))


def _check(demands, capacity, start_fuel, station_available, max_buy, stop_time):
    if len(station_available) != len(demands):
        raise ValueError('station_available needs one flag per leg (stops 0..m-1)')
    if capacity < 0 or max_buy < 0 or stop_time < 0:
        raise ValueError('capacity, max_buy and stop_time must be non-negative')
    if any(d < 0 for d in demands):
        raise ValueError('fuel demands must be non-negative')
    if not 0 <= start_fuel <= capacity:
        raise ValueError('start_fuel must lie in 0..capacity')


def refuel_plan(demands, capacity, start_fuel, station_available, max_buy=40, stop_time=2):
    """Minimum-stop-time refuelling plan, or feasible=False if none exists."""
    _check(demands, capacity, start_fuel, station_available, max_buy, stop_time)
    m = len(demands)
    best = [[None] * (capacity + 1) for _ in range(m + 1)]
    parent = [[None] * (capacity + 1) for _ in range(m + 1)]
    best[0][start_fuel] = (0, 0)
    reached = 0
    for j in range(m):
        d = demands[j]
        for f in range(capacity + 1):
            cur = best[j][f]
            if cur is None:
                continue
            reached += 1
            top = min(capacity - f, max_buy) if station_available[j] else 0
            for a in range(max(0, d - f), top + 1):          # a < d-f cannot reach stop j+1
                nf = f + a - d
                cand = (cur[0] + (stop_time if a > 0 else 0), cur[1] + a)
                if best[j + 1][nf] is None or cand < best[j + 1][nf]:
                    best[j + 1][nf] = cand
                    parent[j + 1][nf] = (f, a)
    end = [(best[m][f] + (f,), f) for f in range(capacity + 1) if best[m][f] is not None]
    result = {'feasible': bool(end), 'stop_time': None, 'fuel_bought': None, 'purchases': [],
              'arrival_fuel': None, 'states_reached': reached + sum(x is not None for x in best[m]),
              'table_size': (m + 1) * (capacity + 1)}
    if not end:
        return result
    key, f = min(end)
    result.update(stop_time=key[0], fuel_bought=key[1], arrival_fuel=f)
    purchases = []
    for j in range(m, 0, -1):
        pf, a = parent[j][f]
        if a > 0:
            purchases.append((j - 1, a))
        f = pf
    result['purchases'] = purchases[::-1]
    return result


def refuel_bruteforce(demands, capacity, start_fuel, station_available, max_buy=40, stop_time=2):
    """Exhaustive reference: tries every purchase at every stop. Exponential; for tests only."""
    _check(demands, capacity, start_fuel, station_available, max_buy, stop_time)
    m = len(demands)
    best = [None]

    def rec(j, f, t, bought):
        if j == m:
            cand = (t, bought, f)
            if best[0] is None or cand < best[0]:
                best[0] = cand
            return
        top = min(capacity - f, max_buy) if station_available[j] else 0
        for a in range(top + 1):
            if f + a >= demands[j]:
                rec(j + 1, f + a - demands[j], t + (stop_time if a > 0 else 0), bought + a)

    rec(0, start_fuel, 0, 0)
    if best[0] is None:
        return {'feasible': False}
    return {'feasible': True, 'stop_time': best[0][0], 'fuel_bought': best[0][1], 'arrival_fuel': best[0][2]}


def refuel_problem_from_route(g, path, capacity=100, start_fuel=None, scale=1, max_buy=40):
    """Build refuel_plan() arguments from a vertex path on a TrackGraph.

    Stops are the start vertex followed by every FuelStation visited strictly inside the
    path (a station visited twice, e.g. on lap 2, is two stops); the last vertex is the
    destination.  Fuel per edge follows the race rule fuelCost * (1 + 0.1 * (difficulty-1)).
    Returns kwargs for refuel_plan plus 'stops' (vertex ids) for display.
    """
    if not path:
        raise ValueError('empty path')
    stop_idx = [0] + [i for i in range(1, len(path) - 1) if g.vertices[path[i]].type == 'FuelStation']
    stop_idx = sorted(set(stop_idx))
    legs = []
    for a, b in zip(stop_idx, stop_idx[1:] + [len(path) - 1]):
        fuel = 0.0
        for u, v in zip(path[a:b], path[a + 1:b + 1]):
            e = g.edge_between(u, v)
            if e is None:
                raise ValueError(f'path uses missing/blocked road {u}->{v}')
            fuel += e.fuel_cost * (1 + 0.1 * (e.difficulty - 1))
        legs.append(to_units(fuel, scale, 'ceil'))
    if len(path) == 1:
        legs = []
        stop_idx = []
    cap = to_units(capacity, scale, 'floor')
    sf = cap if start_fuel is None else to_units(start_fuel, scale, 'floor')
    avail = [g.vertices[path[i]].type == 'FuelStation' and g.vertices[path[i]].active for i in stop_idx]
    return {'demands': legs, 'capacity': cap, 'start_fuel': min(sf, cap),
            'station_available': avail, 'max_buy': to_units(max_buy, scale, 'floor'),
            'stops': [path[i] for i in stop_idx]}
