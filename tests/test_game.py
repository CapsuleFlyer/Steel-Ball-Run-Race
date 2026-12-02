"""Run from the project folder:  python -m unittest discover tests -v"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))   # repo root, so `src` imports
from src.core.algorithms import build_circuit, shortest_path, alternative_paths, MinHeapEvents
from src.core.track_generator import generate
from src.engine.race import Race, fuel_needed, MAX_NITRO, NITRO_TIME, STEP
from src.core.tracks import make_track
from src.engine import controls
from src.ui import sprites, render_background

TRACKS = [(i, t) for i, t in enumerate(('coastal', 'desert', 'mountain'))]


def tracks():
    for i, theme in TRACKS:
        yield build_circuit(i), theme
    yield generate(1, 'palm', name='Palm Night'), 'palm_night'


def rider(race, r):
    """Autopilot player: shortest-distance line, topping up at an active station when below 60 fuel
    (as a human would; evenly spread checkpoints make laps long enough that one tank is not enough)."""
    if race.station_here(r) and r.fuel < 60 and race.refuel(r): return None
    p = shortest_path(race.g, r.vertex, race.goal(r), 'Distance')['path']
    return p[1] if len(p) > 1 else None


class RaceTests(unittest.TestCase):
    def test_everyone_completes_all_tracks(self):
        for g, _ in tracks():
            race = Race(g); race.update(400, rider); race.run_out()
            for r in race.racers:
                self.assertTrue(r.finished, f'{g.name}: {r.name} {r.status}')
                self.assertEqual(r.lap, race.laps)

    def test_race_is_deterministic(self):
        results = []
        for _ in range(2):
            race = Race(build_circuit(1)); race.update(400, rider); race.run_out()
            results.append([(r.name, round(r.time, 6), round(r.fuel, 6)) for r in race.standings()])
        self.assertEqual(*results)

    def test_opponent_two_uses_its_shortcut(self):
        for g, _ in tracks():
            race = Race(g, events=False); used = set()
            while not race.over:
                race.update(STEP, rider)
                if race.racers[2].edge: used.add(race.racers[2].edge.id)
            self.assertIn(race.designated_shortcut, used, g.name)

    def test_checkpoints_cannot_be_skipped(self):
        race = Race(build_circuit(0), events=False); you = race.racers[0]
        you.vertex = 1; you.target = 2; you.progress = 1.0
        you.next_cp = 1
        race._arrive(you)
        self.assertEqual(you.next_cp, 1)

    def test_nitro_lasts_four_seconds_and_needs_a_charge(self):
        race = Race(build_circuit(0), events=False); you = race.racers[0]
        self.assertTrue(race.use_nitro(you)); self.assertFalse(race.use_nitro(you))
        race.update(NITRO_TIME+0.1, lambda *a: None)
        self.assertEqual(you.nitro_left, 0)
        self.assertLessEqual(you.nitro, MAX_NITRO)

    def test_out_of_fuel_is_dnf(self):
        race = Race(build_circuit(0), events=False); you = race.racers[0]
        you.vertex = 1; you.fuel = 0.1
        race.update(0.1, lambda *a: None)
        self.assertTrue(you.dnf)

    def test_refuel_only_at_active_station(self):
        race = Race(build_circuit(0), events=False); you = race.racers[0]
        you.fuel = 20; you.vertex = 5
        race.g.vertices[5].active = False
        self.assertFalse(race.refuel(you))
        race.g.vertices[5].active = True
        self.assertTrue(race.refuel(you)); self.assertEqual(you.fuel, 60)


def road_ids(race, route):
    return {race.g.edge_between(a, b).id for a, b in zip(route, route[1:])}


class PersonalityTests(unittest.TestCase):
    """Gyro rides his own line, Diego boosts most, Hot Pants saves nitro for the last lap, nobody stacks."""
    SEEDS = [(i, s) for i in range(4) for s in (1, 2, 3, 4, 5)]

    def test_gyro_has_his_own_route_that_still_hits_every_checkpoint_in_order(self):
        different = 0
        for i, seed in self.SEEDS:
            race = Race(make_track(i, seed), events=False)
            at = 0
            for cp in race.checkpoints:                       # checkpoints must appear in order as a subsequence
                at = race.fixed_route.index(cp, at)
            self.assertEqual(race.fixed_route[0], 0); self.assertEqual(race.fixed_route[-1], 0)
            shared = len(road_ids(race, race.fixed_route) & road_ids(race, race.main_route))/len(road_ids(race, race.fixed_route))
            self.assertLess(shared, 1.0, f'map {i} seed {seed}: Gyro uses exactly the baseline roads')
            different += race.fixed_route != race.main_route
        self.assertEqual(different, len(self.SEEDS))

    def test_diego_boosts_more_than_the_others(self):
        totals = {1: 0, 2: 0, 3: 0}
        for i, seed in self.SEEDS:
            race = Race(make_track(i, seed)); race.update(400, rider); race.run_out()
            for k in totals: totals[k] += race.racers[k].boosts
        self.assertGreater(totals[2], totals[1]); self.assertGreater(totals[2], totals[3])

    def test_hot_pants_keeps_her_nitro_for_the_last_lap(self):
        for i, seed in self.SEEDS[:8]:
            race = Race(make_track(i, seed)); hp = race.racers[3]
            while not race.over and not hp.done:
                race.update(STEP, rider)
                if hp.lap < race.laps-1: self.assertEqual(hp.boosts, 0, f'map {i} seed {seed}: boosted before the last lap')

    def test_opponents_do_not_stack(self):
        import math
        def where(race, r):
            v = race.g.vertices[r.vertex]
            if r.target is None: return v.x, v.y
            t = race.g.vertices[r.target]; return v.x+(t.x-v.x)*r.progress, v.y+(t.y-v.y)*r.progress
        together = samples = 0
        for i, seed in self.SEEDS[::2]:
            race = Race(make_track(i, seed)); n = 0
            while not race.over:
                race.update(STEP, rider); n += 1
                if n % 30: continue
                for a in (1, 2, 3):
                    for b in range(a+1, 4):
                        samples += 1
                        together += math.dist(where(race, race.racers[a]), where(race, race.racers[b])) < 25
        self.assertLess(together/samples, 0.35, f'opponents were within 25px for {together/samples:.0%} of samples (was ~70-100%)')

    def test_nobody_is_stranded_without_fuel(self):
        """Regression: a longer route / heavy boosting once left an opponent waiting for ever."""
        cases = [(i, s) for i in range(4) for s in range(1, 13)] + [(2, 9)]
        for i, seed in cases:
            race = Race(make_track(i, seed)); race.update(400, rider); race.run_out()
            for r in race.racers: self.assertTrue(r.finished, f'map {i} seed {seed}: {r.name} {r.status}')

    def test_diego_survives_the_fuel_tight_hand_built_circuits(self):
        for i in range(3):
            race = Race(build_circuit(i)); race.update(400, rider); race.run_out()
            self.assertTrue(race.racers[2].finished, f'circuit {i}: Diego {race.racers[2].status}')


class EventTests(unittest.TestCase):
    def test_overlapping_effects_expire_independently(self):
        race = Race(build_circuit(0), events=False); ev = race.events; e = race.g.edges[2]
        base = (e.difficulty, e.status, e.speed_factor, e.obstacle)
        ev.schedule(1, 'speed', 2, 5); ev.schedule(1, 'oil', 2, 10)
        ev.update(1); self.assertEqual((e.status, e.speed_factor), ('Restricted', 1.8))
        ev.update(7); self.assertEqual((e.status, e.speed_factor), ('Open', 1.4))
        ev.update(12); self.assertEqual((e.difficulty, e.status, e.speed_factor, e.obstacle), base)

    def test_blocked_road_clears(self):
        race = Race(build_circuit(0), events=False); ev = race.events
        ev.schedule(1, 'block', 3, 4)
        ev.update(1); self.assertEqual(race.g.edges[3].status, 'Blocked')
        ev.update(5.1); self.assertEqual(race.g.edges[3].status, 'Open')

    def test_priority_sequence_and_cancellation(self):
        h = MinHeapEvents()
        h.push(2, 3, 'c'); h.push(2, 1, 'a'); dead = h.push(2, 2, 'x'); h.push(2, 3, 'd')
        h.cancel(dead)
        self.assertEqual([e['type'] for e in h.pop_due(2)], ['a', 'c', 'd'])

    def test_missing_target_is_ignored(self):
        race = Race(build_circuit(0), events=False)
        race.events.schedule(1, 'block', 999, 4)
        self.assertIn('Ignored', race.events.update(1)[0])

    def test_simultaneous_event_effects_follow_priority_and_expire_independently(self):
        race = Race(build_circuit(0), events=False)
        edge = race.g.edges[2]
        race.events.schedule(1, 'speed', edge.id, 5)
        race.events.schedule(1, 'oil', edge.id, 3)
        race.events.schedule(1, 'block', edge.id, 2)
        notes = race.events.update(1)
        self.assertEqual([note.split(':', 1)[0] for note in notes],
                         ['Road blocked', 'Oil spill', 'Speed limit'])
        self.assertEqual(edge.status, 'Blocked')
        race.events.update(3.1)
        self.assertEqual(edge.status, 'Restricted')    # speed/oil remain after block expires
        self.assertEqual(edge.speed_factor, 1.8)
        race.events.update(4.1)
        self.assertEqual(edge.status, 'Restricted')    # speed remains after oil expires
        self.assertEqual(edge.difficulty, race.events.base[edge.id][0])
        race.events.update(6.1)
        self.assertEqual((edge.status, edge.speed_factor), ('Open', 1.0))

    def test_station_and_road_effects_restore_independently(self):
        race = Race(build_circuit(0), events=False)
        station = next(v for v in race.g.vertices.values() if v.type == 'FuelStation')
        edge = race.g.edges[1]
        race.events.schedule(1, 'station_off', station.id, 2)
        race.events.schedule(1, 'oil', edge.id, 4)
        race.events.update(1)
        self.assertFalse(station.active)
        race.events.update(3.1)
        self.assertTrue(station.active)
        self.assertEqual(edge.difficulty, min(5, race.events.base[edge.id][0] + 2))
        race.events.update(5.1)
        self.assertEqual(edge.difficulty, race.events.base[edge.id][0])


class ControlTests(unittest.TestCase):
    def test_q_e_can_select_every_road(self):
        for g, theme in tracks():
            race = Race(g, events=False); r = race.racers[0]
            roads = render_background.road_points(g, theme)
            for v in g.vertices:
                r.vertex = v; got = set(); pick = None
                for _ in range(len(g.adj[v])):
                    pick = controls.cycle_road(race, r, roads, v, pick, 1); got.add(pick)
                self.assertEqual(got - {None}, {n for n, _ in g.neighbors(v)})

    def test_turn_back_respects_one_way(self):
        g = generate(1, 'palm'); race = Race(g, events=False); r = race.racers[0]
        e = next(e for e in g.edges.values() if e.directed)
        r.vertex = e.u; self.assertTrue(race.start_edge(r, e.v))
        self.assertFalse(race.turn_back(r))

    def test_diagonal_keys(self):
        x, y = controls.direction({'w', 'd'})
        self.assertGreater(x, 0); self.assertLess(y, 0)
        self.assertIsNone(controls.direction({'a', 'd'}))


class OtherTests(unittest.TestCase):
    def test_sprite_sheets(self):
        for name in ('johnny', 'gyro', 'diego', 'hotpants'):
            for key, frames in sprites.load(name).items():
                self.assertTrue(frames, (name, key))

    def test_dead_ends_and_bounded_alternatives(self):
        for i in range(3):
            g = build_circuit(i)
            self.assertTrue(any(v.type == 'DeadEnd' for v in g.vertices.values()))
            found = alternative_paths(g, 0, 6, max_paths=3)['paths']
            self.assertLessEqual(len(found), 3); self.assertTrue(found)


if __name__ == '__main__':
    unittest.main()
