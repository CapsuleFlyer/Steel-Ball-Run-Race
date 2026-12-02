"""Real-time race engine. No GUI code here, so races can be tested without a window.

Documented rules (frozen values are the constants below)
  * Racers are always on a vertex or part-way along an open graph edge.
  * Travel time of a road = base_time * speed_factor / PACE seconds.
  * A road with a hurdle takes (1 + HURDLE_SLOW * obstacle) times as long, for everyone.
  * Fuel per road = fuel_cost * (1 + 0.1*(difficulty-1)), burned in proportion to distance.
  * A racer may only enter a road if it has enough normal-rate fuel to finish it.
  * Nitro: 1.5x speed, 2x fuel for 4 s. It cuts out if doubling would leave too little
    fuel to finish the current road.
  * Only ONE rider can be boosting at a time (same rule for the player and opponents).
  * After a boost ends, that rider cannot boost again for 20 s.
  * Opponents never boost in the first 6 s, and wait for the nitro lane to have been free for a
    few seconds ('patience') before taking it, so the player gets the first chance.
  * Refuelling: up to 40 units, 2 s stop, only at an active station.
  * Recovery (same for everyone): a racer already on a road that closes may finish it.
    With no usable road, wait. With no affordable road and no station here, DNF.
    Waiting time counts as race time.
  * A lap counts after checkpoints in order and a return to vertex 0.
  * Opponents (brief section 4.4 fixes their route and refuelling; their nitro use is free, so each
    has a documented personality, below). Same track + events + start = same behaviour.
      Gyro      fixed main route, chosen to AVOID the roads the other two opponents use; boosts only
                on longer, fairly easy roads (calculating, rides his own line).
      Diego     designated shortcut whenever open; takes harder roads on nitro than the others and
                steps off the route to an adjacent nitro pickup when it costs <= PICKUP_DETOUR extra
                distance (reckless).
      Hot Pants minimum-distance route, recomputed at each junction; keeps her nitro for the last lap.
  * Finish order: finish time, then racer ID. At the time limit unfinished racers are
    ranked by laps, checkpoints, elapsed time, ID and score no points.
"""
from __future__ import annotations
import math
from src.core.algorithms import (TrackGraph, MinHeapEvents, shortest_path, knapsack_dp, greedy_pickups)

PACE = 6.0
HURDLE_SLOW = 0.9               # a 0.4 hurdle makes its road 36% slower
LAPS = 2
TIME_LIMIT = 420.0
STEP = 1/60                     # fixed time step keeps races deterministic
MAX_FUEL, REFUEL, STOP_TIME = 100.0, 40.0, 2.0
MAX_NITRO, NITRO_TIME, NITRO_SPEED, NITRO_FUEL = 3, 4.0, 1.5, 2.0
LOW_FUEL = 25.0
NITRO_COOLDOWN = 20.0           # per rider, counted from the moment their boost ends
NPC_OPENING = 6.0               # opponents do not boost before this race time
# Nitro personalities. reserve: fuel that must remain after the road even with the 2x burn;
# min_len / max_diff: shortest and hardest road worth a boost; last_lap_only: save charges;
# patience: seconds nobody must have been boosting before this opponent takes the lane.
BOOST_STYLE = {
    'shortcut': dict(reserve=30, min_len=45, max_diff=5, last_lap_only=False, patience=2.0),   # Diego
    'fixed':    dict(reserve=35, min_len=60, max_diff=4, last_lap_only=False, patience=3.0),   # Gyro
    'distance': dict(reserve=35, min_len=50, max_diff=4, last_lap_only=True,  patience=2.0),   # Hot Pants
}
PICKUP_DETOUR = 90.0            # Diego: most extra distance he will ride for a nearby nitro pickup

ROSTER = [  # id, name, sprite, human, strategy
    (0, 'Johnny', 'johnny', True, 'player'),
    (1, 'Gyro', 'gyro', False, 'fixed'),
    (2, 'Diego', 'diego', False, 'shortcut'),
    (3, 'Hot Pants', 'hotpants', False, 'distance'),
]
# Event priorities from the assignment (lower fires first on equal trigger times)
PRIORITY = {'block': 1, 'shortcut_close': 2, 'oil': 3, 'speed': 4, 'station_off': 5, 'booster': 6}
LABEL = {'block': 'Road blocked', 'shortcut_close': 'Shortcut closed', 'oil': 'Oil spill',
         'speed': 'Speed limit', 'station_off': 'Fuel station closed', 'booster': 'Nitro booster'}


def fuel_needed(e):
    return e.fuel_cost*(1+0.1*(e.difficulty-1))


class Racer:
    def __init__(self, rid, name, sprite, human, strategy):
        self.id, self.name, self.sprite, self.human, self.strategy = rid, name, sprite, human, strategy
        self.vertex = 0                 # current vertex, or the one just left
        self.target = None              # vertex being ridden to (None = standing)
        self.edge = None
        self.progress = 0.0             # 0..1 along the current road
        self.fuel = MAX_FUEL
        self.nitro = 1
        self.nitro_left = 0.0
        self.nitro_cooldown = 0.0
        self.boosts = 0                 # nitro charges fired this race
        self.stop_left = 0.0
        self.lap = 0
        self.next_cp = 1
        self.time = 0.0
        self.lap_start = 0.0
        self.best_lap = 9999.0
        self.finished = False
        self.dnf = False
        self.collected = set()          # nitro pickups taken this lap
        self.pit_requested = False
        self.status = ''
        self.route = []                 # position inside a stored route (opponents)
        # statistics for the results screens; nothing in the race rules reads these
        self.distance = 0.0             # road distance covered
        self.refuels = 0                # refuelling stops taken
        self.fuel_burned = 0.0
        self.leg_distance = []          # distance ridden per leg (checkpoint to checkpoint, last leg back to the start)
        self._leg_mark = 0.0
        self.trail = [0]                # vertices passed, in order

    @property
    def done(self):
        return self.finished or self.dnf


class EventSystem:
    """Min-heap schedule. Every temporary effect is stored on its own; edge state is
    recomputed from the untouched base values plus all effects still active."""
    def __init__(self, g: TrackGraph):
        self.g = g
        self.queue = MinHeapEvents()
        self.base = {i: (e.difficulty, e.status, e.speed_factor, e.obstacle) for i, e in g.edges.items()}
        self.base_active = {i: v.active for i, v in g.vertices.items()}
        self.active = {}                # effect id -> (kind, target)
        self.log = []

    def schedule(self, at, kind, target, duration):
        return self.queue.push(at, PRIORITY[kind], kind, target, duration)

    def valid(self, kind, target):
        if kind in ('station_off', 'booster'):
            v = self.g.vertices.get(target)
            return v is not None and v.type == ('FuelStation' if kind == 'station_off' else 'NitroPickup')
        e = self.g.edges.get(target)
        return e is not None and (kind != 'shortcut_close' or e.shortcut)

    def update(self, now):
        """Apply every due event in heap order. Returns the messages produced."""
        notes = []
        while True:
            due = self.queue.pop_due(now)
            if not due: break
            for ev in due:
                if ev['type'] == 'expire':
                    effect = self.active.pop(ev['payload'], None)
                    if effect:
                        self._recompute(*effect)
                        notes.append(f'{LABEL[effect[0]]} over ({effect[1]})')
                    continue
                kind, target = ev['type'], ev['target']
                if not self.valid(kind, target):
                    notes.append(f'Ignored invalid event {kind} {target}')
                    continue
                self.active[ev['id']] = (kind, target)
                self._recompute(kind, target)
                where = 'station/pickup' if kind in ('station_off', 'booster') else 'road'
                notes.append(f'{LABEL[kind]}: {where} {target}')
                if ev['duration']:
                    # key uses the original priority, so expiry order is deterministic too
                    self.queue.push(now+ev['duration'], PRIORITY[kind], 'expire', target, None, ev['id'])
        self.log += notes
        return notes

    def kinds_on(self, target, kinds):
        return [k for k, t in self.active.values() if t == target and k in kinds]

    def collect_booster(self, vertex):
        for eid, (kind, target) in list(self.active.items()):
            if kind == 'booster' and target == vertex:
                del self.active[eid]
                self._recompute(kind, target)

    def _recompute(self, kind, target):
        if kind in ('station_off', 'booster'):
            v = self.g.vertices[target]
            if kind == 'station_off':
                v.active = self.base_active[target] and not self.kinds_on(target, ('station_off',))
            else:
                v.active = bool(self.kinds_on(target, ('booster',)))
            return
        e = self.g.edges[target]
        difficulty, status, speed, obstacle = self.base[target]
        on = self.kinds_on(target, ('block', 'shortcut_close', 'oil', 'speed'))
        if 'oil' in on:                 # strongest penalty wins; effects do not stack
            difficulty = min(5, difficulty+2); obstacle = min(1.0, obstacle+0.5); speed = max(speed, 1.4)
        if 'speed' in on:               # strictest active cap wins
            speed = max(speed, 1.8); status = 'Restricted'
        if 'block' in on or 'shortcut_close' in on:
            status = 'Blocked'
        e.difficulty, e.status, e.speed_factor, e.obstacle = difficulty, status, speed, obstacle


class Race:
    def __init__(self, g: TrackGraph, preset='Balanced', laps=LAPS, events=True, opp_pace=1.0):
        self.g, self.preset, self.laps = g, preset, laps
        self.opp_pace = opp_pace         # difficulty: opponents ride at this fraction of normal pace (1.0 = the documented rules)
        self.clock = 0.0
        self._carry = 0.0
        self.nitro_idle = 0.0           # seconds since anyone was last boosting
        self.checkpoints = [v.id for v in sorted((v for v in g.vertices.values() if v.checkpoint_order),
                                                 key=lambda v: v.checkpoint_order)]
        self.racers = [Racer(*r) for r in ROSTER]
        self.main_route = self._stored_route()                  # baseline minimum-distance line
        self.shortcut_route, self.designated_shortcut = self._stored_shortcut_route()
        self.fixed_route = self._stored_fixed_route()           # Gyro's own line
        self.detours = self._stored_detours()
        self.events = EventSystem(g)
        self.messages = []
        self.pickups = [v.id for v in g.vertices.values() if v.type == 'NitroPickup']
        self.booster = self.pickups[-1] if self.pickups else None
        if events:
            self._schedule_events()
        self.dp_plan, self.greedy_plan, self.pickup_items, self.pickup_budget = self._plan_pickups()

    # ------------------------------------------------------------ set-up
    def _legs(self):
        stops = [0]+self.checkpoints+[0]
        return list(zip(stops, stops[1:]))

    def _stored_route(self):
        """Fixed main route: for each leg, the direct road if it exists, else the
        minimum-distance path. Computed once on the untouched track."""
        route = [0]
        for a, b in self._legs():
            if self.g.edge_between(a, b): route.append(b)
            else: route += shortest_path(self.g, a, b, 'Distance')['path'][1:]
        return route

    def _path_without(self, a, b, edge):
        old = edge.status; edge.status = 'Blocked'
        path = shortest_path(self.g, a, b, 'Distance')['path']
        edge.status = old
        return path

    def _stored_detours(self):
        """Documented fixed detour for every road on the main route."""
        table = {}
        for route in (self.main_route, self.fixed_route, self.shortcut_route):
            for a, b in zip(route, route[1:]):
                if (a, b) not in table:
                    table[(a, b)] = self._path_without(a, b, self.g.edge_between(a, b))
        return table

    def _stored_shortcut_route(self):
        """Pick the shortcut + leg that adds the least distance, and splice it into the main route."""
        g, best = self.g, None
        length = lambda p: sum(g.edge_between(x, y).distance for x, y in zip(p, p[1:]))
        for e in sorted((e for e in g.edges.values() if e.shortcut), key=lambda e: e.id):
            ends = [(e.u, e.v)] + ([] if e.directed else [(e.v, e.u)])
            for i, (a, b) in enumerate(self._legs()):
                direct = shortest_path(g, a, b, 'Distance')['path']
                for x, y in ends:
                    first = shortest_path(g, a, x, 'Distance')['path']
                    last = shortest_path(g, y, b, 'Distance')['path']
                    if not first or not last: continue
                    extra = length(first)+e.distance+length(last)-length(direct)
                    if best is None or extra < best[0]:
                        best = (extra, i, first+last, e.id)
        if best is None:
            return self.main_route, None
        route = [0]
        for i, (a, b) in enumerate(self._legs()):
            if i == best[1]: route += best[2][1:]
            elif self.g.edge_between(a, b): route.append(b)
            else: route += shortest_path(g, a, b, 'Distance')['path'][1:]
        return route, best[3]

    def _stored_fixed_route(self):
        """Gyro's stored main route: per leg the minimum-distance path, with every road used by the
        other two opponents' stored routes made 1.6x as long (the 'Avoid' preset). He still visits
        every checkpoint in order, but rides his own line wherever the map offers one."""
        used = set()
        for route in (self.main_route, self.shortcut_route):
            for a, b in zip(route, route[1:]):
                e = self.g.edge_between(a, b)
                if e is not None: used.add(e.id)
        self.g.avoid = frozenset(used)
        try:
            route = [0]
            for a, b in self._legs():
                leg = shortest_path(self.g, a, b, 'Avoid')['path']
                if not leg: return self.main_route
                route += leg[1:]
        finally:
            self.g.avoid = frozenset()
        return route

    def _schedule_events(self):
        g = self.g
        safe = getattr(g, 'meta', {}).get('safe_closures') or sorted(g.edges)
        roads = [self.main_route[i:i+2] for i in range(len(self.main_route)-1)]
        main = [g.edge_between(a, b).id for a, b in roads]
        choices = [i for i in main if i in safe and not g.edges[i].shortcut] or main
        pick = lambda f: choices[int(len(choices)*f) % len(choices)]
        stations = [v.id for v in g.vertices.values() if v.type == 'FuelStation']
        add = self.events.schedule
        add(8, 'oil', pick(0.55), 20)
        add(12, 'block', pick(0.30), 20)
        add(22, 'speed', pick(0.10), 15)
        add(22, 'oil', pick(0.10), 20)          # overlaps the speed limit on the same road
        if self.designated_shortcut is not None:
            add(18, 'shortcut_close', self.designated_shortcut, 20)
        if stations:
            add(25, 'station_off', stations[0], 30)
        if self.booster is not None:
            g.vertices[self.booster].active = False
            self.events.base_active[self.booster] = False
            add(10, 'booster', self.booster, 25)

    def _plan_pickups(self):
        """Resource advice for the player. Cost = extra distance of a detour from the
        main route in units of 20 map units; benefit = 30 (one nitro charge)."""
        g = self.g
        items = []
        for p in self.pickups:
            if p == self.booster and not g.vertices[p].active: continue
            best = None
            for a, b in self._legs():
                x = shortest_path(g, a, p, 'Distance'); y = shortest_path(g, p, b, 'Distance')
                z = shortest_path(g, a, b, 'Distance')
                if x['path'] and y['path'] and z['path']:
                    extra = max(0.0, x['cost']+y['cost']-z['cost'])
                    best = extra if best is None else min(best, extra)
            if best is not None:
                items.append((p, int(math.ceil(best/20)), 30))
        budget = 10
        return knapsack_dp(items, budget), greedy_pickups(items, budget), items, budget

    # ------------------------------------------------------------ queries
    def goal(self, r):
        """Vertex the racer must reach next to make progress."""
        return self.checkpoints[r.next_cp-1] if r.next_cp <= len(self.checkpoints) else 0

    def usable(self, r):
        """Open roads from the racer's vertex that it can afford."""
        return [(v, e) for v, e in self.g.neighbors(r.vertex) if fuel_needed(e) <= r.fuel+1e-9]

    def station_here(self, r):
        v = self.g.vertices[r.vertex]
        return v.type == 'FuelStation' and v.active

    def travel_time(self, e):
        hurdle = self.events.base[e.id][3]      # permanent hurdles only; oil is in speed_factor
        return e.base_time*e.speed_factor*(1+HURDLE_SLOW*hurdle)/PACE

    @property
    def over(self):
        return all(r.done for r in self.racers) or self.clock >= TIME_LIMIT

    def standings(self):
        def key(r):
            if r.finished: return (0, r.time, 0, 0, r.id)
            frac = (r.progress if r.target is not None else 0.0)
            return (1+r.dnf, -r.lap, -r.next_cp, r.time if r.done else -frac, r.id)
        return sorted(self.racers, key=key)

    def say(self, text):
        self.messages.append((self.clock, text))

    # ------------------------------------------------------------ player actions
    def nitro_user(self):
        """The rider boosting right now, or None. There is never more than one."""
        return next((r for r in self.racers if not r.done and r.nitro_left > 0), None)

    def nitro_block(self, r):
        """Why r cannot boost right now: 'done', 'active', 'empty', 'cooldown', 'busy', or None."""
        if r.done: return 'done'
        if r.nitro_left > 0: return 'active'
        if r.nitro <= 0: return 'empty'
        if r.nitro_cooldown > 0: return 'cooldown'
        if self.nitro_user() is not None: return 'busy'
        return None

    def end_nitro(self, r):
        """Every way a boost ends goes through here: it frees the lane and starts the cooldown."""
        r.nitro_left = 0.0
        r.nitro_cooldown = NITRO_COOLDOWN

    def use_nitro(self, r):
        if self.nitro_block(r) is not None: return False
        r.nitro -= 1; r.nitro_left = NITRO_TIME; r.boosts += 1
        return True

    def refuel(self, r):
        """Refuel now if standing at an active station, otherwise ask to stop at the next one."""
        if r.done or r.stop_left > 0: return False
        if r.target is None and self.station_here(r):
            if r.fuel >= MAX_FUEL-1e-9: return False
            r.fuel = min(MAX_FUEL, r.fuel+REFUEL); r.stop_left = STOP_TIME; r.pit_requested = False
            r.refuels += 1
            return True
        r.pit_requested = not r.pit_requested
        return False

    def turn_back(self, r):
        e = r.edge
        if r.done or r.target is None or e.directed or e.status == 'Blocked': return False
        back = fuel_needed(e)*r.progress
        if back > r.fuel+1e-9: return False
        r.vertex, r.target = r.target, r.vertex
        r.progress = 1-r.progress
        return True

    def start_edge(self, r, nxt):
        e = self.g.edge_between(r.vertex, nxt)
        if e is None or fuel_needed(e) > r.fuel+1e-9: return False
        r.target, r.edge, r.progress = nxt, e, 0.0
        return True

    # ------------------------------------------------------------ opponents
    def _from_route(self, r, route):
        """Next vertex when following a stored route; None if we have left it."""
        n = len(route)-1
        if not r.route: r.route = [0]
        i = r.route[0]
        if route[i] == r.vertex and i < n:
            return route[i+1]
        return None

    def route_of(self, r):
        """The stored route this opponent is following right now."""
        if r.strategy == 'shortcut':
            e = self.g.edges.get(self.designated_shortcut)
            return self.main_route if e is not None and e.status == 'Blocked' else self.shortcut_route
        return self.fixed_route if r.strategy == 'fixed' else self.main_route

    def _wants_nitro(self, r):
        """Boost decision at the start of a road, from the opponent's personality."""
        style = BOOST_STYLE.get(r.strategy)
        if style is None or self.nitro_block(r) is not None: return False
        if self.clock < NPC_OPENING or self.nitro_idle < style['patience']: return False
        if style['last_lap_only'] and r.lap < self.laps-1: return False
        e = r.edge
        return (e.distance >= style['min_len'] and e.difficulty <= style['max_diff']
                and r.fuel-fuel_needed(e)*NITRO_FUEL >= style['reserve'])

    def _pickup_detour(self, r, goal):
        """Diego: an adjacent, active, uncollected nitro pickup whose detour is short, else None."""
        near = [(v, e) for v, e in self.usable(r)
                if self.g.vertices[v].type == 'NitroPickup' and self.g.vertices[v].active and v not in r.collected
                and v != goal]                  # the next checkpoint is on his route already, not a detour
        if not near: return None
        here = shortest_path(self.g, r.vertex, goal, 'Distance')['cost']
        best = None
        for v, e in near:
            back = shortest_path(self.g, v, goal, 'Distance')
            if not back['path']: continue
            extra = e.distance+back['cost']-here
            if extra <= PICKUP_DETOUR and (best is None or (extra, v) < best): best = (extra, v)
        return best[1] if best else None

    def choose(self, r):
        """Deterministic next vertex for an opponent, or None to wait."""
        goal = self.goal(r)
        if r.strategy == 'distance':
            if r.fuel < LOW_FUEL:
                options = []
                for v in self.g.vertices.values():
                    if v.type == 'FuelStation' and v.active and v.id != r.vertex:
                        res = shortest_path(self.g, r.vertex, v.id, 'Distance')
                        if res['path']: options.append((res['cost'], v.id, res['path']))
                if options: return min(options)[2][1]
            res = shortest_path(self.g, r.vertex, goal, 'Distance')
            return res['path'][1] if len(res['path']) > 1 else None
        if r.strategy == 'shortcut' and r.nitro < 2 and r.fuel > 45:
            pickup = self._pickup_detour(r, goal)               # Diego goes hunting for boosts
            if pickup is not None: return pickup
        route = self.route_of(r)                                # Diego falls back to main if his shortcut closes
        nxt = self._from_route(r, route)
        if nxt is None:                                         # rejoin the stored route
            i = r.route[0] if r.route else 0
            ahead = next((k for k in range(i, len(route)) if route[k] == goal), None)
            if ahead is not None:
                r.route = [ahead]
            res = shortest_path(self.g, r.vertex, goal, 'Distance')
            return res['path'][1] if len(res['path']) > 1 else None
        if self.g.edge_between(r.vertex, nxt) is None:          # blocked: fixed detour
            detour = self.detours.get((r.vertex, nxt)) or []
            if len(detour) > 1 and all(self.g.edge_between(a, b) for a, b in zip(detour, detour[1:])):
                return detour[1]
            res = shortest_path(self.g, r.vertex, nxt, 'Distance')
            return res['path'][1] if len(res['path']) > 1 else None
        return nxt

    def _short_of_fuel(self, r):
        """True if the fuel left cannot reach the NEXT station (or the finish, if that comes first)
        with a 30% margin for boosts and road changes. Looks ahead along the shortest-distance line
        through the remaining checkpoints, across lap boundaries. Safety rule that backs up the 25%
        refuelling rule when stations are far apart on a racer's route."""
        if r.fuel >= MAX_FUEL-1e-9: return False
        stops = self.checkpoints[r.next_cp-1:]+[0]
        for _ in range(self.laps-r.lap-1): stops += self.checkpoints+[0]
        need, cur = 0.0, r.vertex
        for stop in stops:
            leg = shortest_path(self.g, cur, stop, 'Distance')['path']
            if not leg: return False
            for a, b in zip(leg, leg[1:]):
                need += fuel_needed(self.g.edge_between(a, b))
                v = self.g.vertices[b]
                if v.type == 'FuelStation' and v.active:        # a refuelling chance: only need to get this far
                    return r.fuel < need*1.3
            cur = stop
        return r.fuel < need*1.3

    def _station_rescue(self, r):
        """Nearest active station whose first road is affordable, as a next vertex (or None)."""
        options = []
        for v in self.g.vertices.values():
            if v.type == 'FuelStation' and v.active and v.id != r.vertex:
                res = shortest_path(self.g, r.vertex, v.id, 'Distance')
                if len(res['path']) > 1:
                    first = self.g.edge_between(r.vertex, res['path'][1])
                    if first is not None and fuel_needed(first) <= r.fuel+1e-9:
                        options.append((res['cost'], v.id, res['path'][1]))
        return min(options)[2] if options else None

    def _opponent_think(self, r):
        if self.station_here(r) and (r.fuel < LOW_FUEL or self._short_of_fuel(r)):
            self.refuel(r)
            return None
        nxt = self.choose(r)
        if nxt is None: return None
        e = self.g.edge_between(r.vertex, nxt)
        if e is not None and fuel_needed(e) > r.fuel:
            if self.station_here(r):
                self.refuel(r)
                return None
            rescue = self._station_rescue(r)                    # next stored road unaffordable: do not deadlock
            if rescue is not None: return rescue
        return nxt

    # ------------------------------------------------------------ simulation
    def update(self, dt, player_choice=None):
        """Advance by dt real seconds. player_choice(race, racer) -> vertex or None."""
        self._carry += dt
        while self._carry >= STEP-1e-12 and not self.over:
            self._carry -= STEP
            self._tick(player_choice)

    def _tick(self, player_choice):
        self.clock += STEP
        for note in self.events.update(self.clock):
            self.say(note)
        for r in self.racers:
            if not r.done:
                self._move(r, STEP, player_choice)
        self.nitro_idle = 0.0 if self.nitro_user() else self.nitro_idle+STEP

    def _move(self, r, dt, player_choice):
        r.time += dt
        if r.nitro_left > 0:
            r.nitro_left = max(0.0, r.nitro_left-dt)
            if r.nitro_left <= 1e-9:
                self.end_nitro(r)
        elif r.nitro_cooldown > 0:
            r.nitro_cooldown = max(0.0, r.nitro_cooldown-dt)
        if r.stop_left > 0:
            r.stop_left = max(0.0, r.stop_left-dt)
            r.status = 'Refuelling'
            return
        if r.target is None and not self._depart(r, player_choice):
            return
        e = r.edge
        need = fuel_needed(e)
        remaining = 1-r.progress
        speed = NITRO_SPEED if r.nitro_left > 0 else 1.0
        if not r.human and self.opp_pace != 1.0: speed *= self.opp_pace
        step = min(remaining, dt*speed/self.travel_time(e))
        burn = need*step
        if r.nitro_left > 0:
            if r.fuel-need*step*NITRO_FUEL >= need*(remaining-step)-1e-9:
                burn *= NITRO_FUEL
            else:
                self.end_nitro(r)
                step = min(remaining, dt*(1.0 if r.human else self.opp_pace)/self.travel_time(e)); burn = need*step
        # a road made harder mid-way can cost more than planned: the racer coasts in on empty
        r.fuel_burned += min(r.fuel, burn)
        r.fuel = max(0.0, r.fuel-burn)
        r.distance += step*e.distance
        r.progress += step
        r.status = 'Riding'
        if r.progress >= 1-1e-9:
            self._arrive(r)

    def _depart(self, r, player_choice):
        if not self.usable(r):
            affordable_later = any(fuel_needed(e) <= r.fuel for x, e in self.g.adj[r.vertex])
            station = self.g.vertices[r.vertex].type == 'FuelStation'
            if not affordable_later and not station:
                r.dnf = True; r.status = 'Out of fuel'; r.nitro_left = 0.0
                self.say(f'{r.name} is out of fuel (DNF)')
            elif station and self.station_here(r) and not r.human:
                self.refuel(r)
            else:
                r.status = 'Waiting'
            return False
        if r.human:
            nxt = player_choice(self, r) if player_choice else None
        else:
            nxt = self._opponent_think(r)
        if nxt is None or not self.start_edge(r, nxt):
            r.status = 'Waiting'
            return False
        if not r.human:
            route = self.route_of(r)
            i = r.route[0] if r.route else 0
            if i+1 < len(route) and route[i] == r.vertex and route[i+1] == nxt:
                r.route = [i+1]
            if self._wants_nitro(r):
                self.use_nitro(r)
        return True

    def _arrive(self, r):
        r.vertex, r.target, r.edge, r.progress = r.target, None, None, 0.0
        v = self.g.vertices[r.vertex]
        r.trail.append(r.vertex)
        if r.next_cp <= len(self.checkpoints) and r.vertex == self.checkpoints[r.next_cp-1]:
            r.next_cp += 1
            r.leg_distance.append(r.distance-r._leg_mark); r._leg_mark = r.distance
        elif r.vertex == 0 and r.next_cp == len(self.checkpoints)+1:
            r.leg_distance.append(r.distance-r._leg_mark); r._leg_mark = r.distance
            r.lap += 1; r.next_cp = 1
            r.best_lap = min(r.best_lap, r.time-r.lap_start); r.lap_start = r.time
            r.collected = set(); r.route = [0]
            if r.lap >= self.laps:
                r.finished = True; r.status = 'Finished'; r.nitro_left = 0.0
                self.say(f'{r.name} finished in {r.time:.1f}s')
                return
            self.say(f'{r.name} starts lap {r.lap+1}')
        if v.type == 'NitroPickup' and v.active and r.vertex not in r.collected and r.nitro < MAX_NITRO:
            r.nitro += 1; r.collected.add(r.vertex)
            if r.vertex == self.booster:
                self.events.collect_booster(r.vertex)
        if r.human and r.pit_requested and self.station_here(r):
            self.refuel(r)

    def run_out(self):
        """Finish the race without input (used once the player is done)."""
        while not self.over:
            self._tick(None)
        for r in self.racers:
            if not r.done:
                r.status = 'Time limit'
