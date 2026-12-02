"""Tests for src/refuel_dp.py.  Run: python -m unittest discover -s tests -v"""
import os, sys, random, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))   # repo root, so `src` imports
from src.core.refuel_dp import refuel_plan, refuel_bruteforce, refuel_problem_from_route, to_units
from src.core.algorithms import build_circuit, checkpoint_route


class RefuelDPTests(unittest.TestCase):
    def test_no_stop_needed(self):
        r = refuel_plan([30, 30], 100, 100, [True, True])
        self.assertTrue(r['feasible']); self.assertEqual(r['stop_time'], 0); self.assertEqual(r['purchases'], [])

    def test_zero_legs(self):
        r = refuel_plan([], 100, 50, [])
        self.assertTrue(r['feasible']); self.assertEqual(r['arrival_fuel'], 50)

    def test_one_stop_is_enough_and_cheaper_than_two(self):
        r = refuel_plan([70, 70], 100, 100, [False, True], max_buy=40, stop_time=3)
        self.assertEqual((r['stop_time'], r['purchases']), (3, [(1, 40)]))

    def test_unavailable_station_makes_plan_infeasible(self):
        self.assertFalse(refuel_plan([60, 60], 100, 100, [False, False])['feasible'])

    def test_purchase_cap_per_stop_binds(self):
        # needs 50 extra at one stop but only 40 may be bought there
        self.assertFalse(refuel_plan([100, 90], 100, 100, [False, True], max_buy=40)['feasible'])

    def test_capacity_binds(self):
        # tank 50: a single 80-unit leg can never be driven, whatever is bought
        self.assertFalse(refuel_plan([80], 50, 50, [True], max_buy=100)['feasible'])

    def test_two_stops_when_forced(self):
        r = refuel_plan([60, 60, 60], 100, 100, [False, True, True])
        self.assertEqual((r['stop_time'], len(r['purchases'])), (4, 2))

    def test_prefers_fewer_units_on_equal_time(self):
        r = refuel_plan([10, 10], 100, 5, [True, True], stop_time=2)
        self.assertEqual(r['fuel_bought'], 15)            # buys the 15 it needs, not a full tank

    def test_bad_inputs_rejected(self):
        with self.assertRaises(ValueError): refuel_plan([5], 10, 11, [True])
        with self.assertRaises(ValueError): refuel_plan([5], 10, 5, [])
        with self.assertRaises(ValueError): refuel_plan([-1], 10, 5, [True])

    def test_matches_exhaustive_search_on_random_small_cases(self):
        rng = random.Random(7)
        for _ in range(400):
            m = rng.randint(0, 5); C = rng.randint(1, 12)
            args = ([rng.randint(0, C + 2) for _ in range(m)], C, rng.randint(0, C),
                    [rng.random() < .7 for _ in range(m)], rng.randint(0, 8), rng.randint(0, 3))
            a, b = refuel_plan(*args), refuel_bruteforce(*args)
            self.assertEqual(a['feasible'], b['feasible'], args)
            if a['feasible']:
                self.assertEqual((a['stop_time'], a['fuel_bought'], a['arrival_fuel']),
                                 (b['stop_time'], b['fuel_bought'], b['arrival_fuel']), args)

    def test_plan_replays_without_running_dry(self):
        rng = random.Random(11)
        for _ in range(200):
            m = rng.randint(1, 6); C = rng.randint(10, 40)
            d = [rng.randint(0, C) for _ in range(m)]; av = [rng.random() < .8 for _ in range(m)]
            r = refuel_plan(d, C, C, av, max_buy=15, stop_time=2)
            if not r['feasible']: continue
            buy = dict(r['purchases']); f = C
            for j in range(m):
                a = buy.get(j, 0)
                self.assertTrue(av[j] or a == 0); self.assertLessEqual(a, 15); self.assertLessEqual(f + a, C)
                f += a - d[j]; self.assertGreaterEqual(f, 0)
            self.assertEqual(f, r['arrival_fuel'])

    def test_scaling_is_conservative(self):
        self.assertEqual(to_units(12.31, 10, 'ceil'), 124); self.assertEqual(to_units(99.99, 10, 'floor'), 999)

    def test_route_helper_on_real_circuits(self):
        for i in range(3):
            g = build_circuit(i)
            path = checkpoint_route(g, 0, range(1, 13), 0, 'Balanced')['path']
            # two laps: concatenate the lap route twice
            two_laps = path + path[1:]
            prob = refuel_problem_from_route(g, two_laps, capacity=100, scale=1)
            stops = prob.pop('stops')
            self.assertEqual(stops[0], 0)
            plan = refuel_plan(**prob, stop_time=2)
            # feasibility must agree with an independent total-fuel check when no stop is possible
            if plan['feasible']:
                f = prob['start_fuel']; buy = dict(plan['purchases'])
                for j, d in enumerate(prob['demands']):
                    f += buy.get(j, 0) - d; self.assertGreaterEqual(f, 0)

    def test_route_helper_rejects_blocked_road(self):
        g = build_circuit(0)
        path = checkpoint_route(g, 0, range(1, 13), 0)['path']
        g.edges[g.edge_between(path[0], path[1]).id].status = 'Blocked'
        with self.assertRaises(ValueError): refuel_problem_from_route(g, path)


if __name__ == '__main__':
    unittest.main()
