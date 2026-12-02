"""Live refuelling advice for the player, built on the refuelling DP (src/core/refuel_dp.py).
No GUI code, and it only reads the race: it never changes fuel, roads or opponents.

The plan follows the shortest-distance line from where the player is, through the remaining
checkpoints of every remaining lap. If that line cannot be fuelled, one detour through an open
station is tried. It assumes normal riding (no nitro) and aims to keep RESERVE fuel in the tank.

The DP may suggest buying less than REFUEL units, but the game always buys as much as it can (up to
REFUEL). That is safe: extra fuel never makes a later road or purchase worse, so the DP's choice of
STOPS still works, and only the stops are shown.
"""
from __future__ import annotations
from src.core.algorithms import shortest_path
from src.core.refuel_dp import refuel_plan, refuel_problem_from_route
from src.engine.race import MAX_FUEL, REFUEL, STOP_TIME, fuel_needed

RESERVE = 10        # fuel the plan tries to keep spare


def position(race, r):
    """(vertex, fuel, next_cp, lap) at the next junction the rider will be at."""
    if r.target is None:
        return r.vertex, r.fuel, r.next_cp, r.lap
    vertex, next_cp, lap = r.target, r.next_cp, r.lap
    fuel = max(0.0, r.fuel-fuel_needed(r.edge)*(1-r.progress))
    n = len(race.checkpoints)
    if next_cp <= n and vertex == race.checkpoints[next_cp-1]:
        next_cp += 1
    elif vertex == 0 and next_cp == n+1:
        next_cp, lap = 1, lap+1
    return vertex, fuel, next_cp, lap


def state_key(race, r):
    """Changes whenever the advice could change, so the game only replans then."""
    vertex, _, next_cp, lap = position(race, r)
    return (vertex, next_cp, lap, r.target is None, r.stop_left > 0, r.nitro_left > 0,
            tuple(v.active for v in race.g.vertices.values() if v.type == 'FuelStation'),
            tuple(e.id for e in race.g.edges.values() if e.status == 'Blocked'))


def _line(g, start, stops):
    path = [start]
    for stop in stops:
        leg = shortest_path(g, path[-1], stop, 'Distance')['path']
        if not leg:
            return None
        path += leg[1:]
    return path


def _solve(g, path, fuel, reserve):
    prob = refuel_problem_from_route(g, path, capacity=MAX_FUEL-reserve,
                                     start_fuel=max(0.0, fuel-reserve), max_buy=REFUEL)
    stops = prob.pop('stops')
    plan = refuel_plan(**prob, stop_time=STOP_TIME)
    if not plan['feasible']:
        return None
    return [stops[i] for i, _ in plan['purchases']]


def advise(race, r):
    """{'status': 'ok' | 'tight' | 'none', 'stops': [station ids in riding order]}.
    'tight' = only possible by using the reserve; 'none' = no plan found."""
    if r.done:
        return {'status': 'ok', 'stops': []}
    vertex, fuel, next_cp, lap = position(race, r)
    if lap >= race.laps:
        return {'status': 'ok', 'stops': []}
    goals = race.checkpoints[next_cp-1:]+[0]
    for _ in range(race.laps-lap-1):
        goals += race.checkpoints+[0]
    g = race.g
    direct = _line(g, vertex, goals)
    stations = [v.id for v in g.vertices.values() if v.type == 'FuelStation' and v.active and v.id != vertex]
    for reserve, status in ((RESERVE, 'ok'), (0, 'tight')):
        if direct:
            stops = _solve(g, direct, fuel, reserve)
            if stops is not None:
                return {'status': status, 'stops': stops}
        detours = []
        for s in stations:
            path = _line(g, vertex, [s]+goals)
            if path:
                detours.append((g.path_stats(path, 'Distance')['distance'], s, path))
        for _, _, path in sorted(detours):
            stops = _solve(g, path, fuel, reserve)
            if stops is not None:
                return {'status': status, 'stops': stops}
    return {'status': 'none', 'stops': []}
