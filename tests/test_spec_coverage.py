"""Extra tests for the minimum coverage list in section 9.1 of the project brief.

Only touches the public algorithm API; it does not depend on game.py.
Run: python -m unittest discover -s tests -v
"""
import itertools, math, os, random, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))   # repo root, so `src` imports
from src.core.algorithms import (TrackGraph, Vertex, Edge, bfs, dfs, shortest_path, checkpoint_route, knapsack_dp,
                        greedy_pickups, MinHeapEvents, kruskal_mst, backtracking_place, comparator_key,
                        merge_sort, quick_sort, heap_sort, top_k, build_circuit)

INF = float('inf')


def line(n, w=1.0, directed=False):
    """0 - 1 - 2 - ... - n-1 with unit spacing."""
    vs = [Vertex(i, i * w, 0) for i in range(n)]
    es = [Edge(i, i, i + 1, w, w, 1, 1, directed=directed) for i in range(n - 1)]
    return TrackGraph('line', vs, es)


def random_graph(rng, n, extra):
    """Connected-ish random graph whose edge length >= straight-line distance (A* premise)."""
    vs = [Vertex(i, rng.uniform(0, 100), rng.uniform(0, 100)) for i in range(n)]
    es, seen = [], set()
    def add(u, v):
        if u == v or (min(u, v), max(u, v)) in seen: return
        seen.add((min(u, v), max(u, v)))
        d = math.hypot(vs[u].x - vs[v].x, vs[u].y - vs[v].y) * rng.uniform(1.0, 1.6)
        es.append(Edge(len(es), u, v, d, d / 10, d / 8, rng.randint(1, 5)))
    for i in range(1, n): add(i, rng.randrange(i))
    for _ in range(extra): add(rng.randrange(n), rng.randrange(n))
    return TrackGraph('rand', vs, es)


def floyd(g, preset):
    ids = sorted(g.vertices); d = {(a, b): (0 if a == b else INF) for a in ids for b in ids}
    for e in g.edges.values():
        if e.status == 'Blocked': continue
        c = g.edge_cost(e, preset)
        d[e.u, e.v] = min(d[e.u, e.v], c)
        if not e.directed: d[e.v, e.u] = min(d[e.v, e.u], c)
    for k in ids:
        for a in ids:
            for b in ids:
                if d[a, k] + d[k, b] < d[a, b]: d[a, b] = d[a, k] + d[k, b]
    return d


def rec(i, pts, wins, pos, lap):
    return {'id': i, 'points': pts, 'wins': wins, 'position_sum': pos, 'best_lap': lap}


class GraphTests(unittest.TestCase):
    def test_single_vertex(self):
        g = TrackGraph('one', [Vertex(0, 0, 0)], [])
        self.assertEqual(bfs(g, 0, 0)['path'], [0]); self.assertEqual(dfs(g, 0)['order'], [0])
        self.assertFalse(dfs(g, 0)['cycle'])

    def test_disconnected_components_and_unreachable(self):
        g = TrackGraph('two', [Vertex(i, i, 0) for i in range(4)], [Edge(0, 0, 1, 1, 1, 1), Edge(1, 2, 3, 1, 1, 1)])
        self.assertEqual(len(dfs(g, 0)['components']), 2)
        self.assertEqual(bfs(g, 0)['reachable'], {0, 1}); self.assertEqual(bfs(g, 0, 3)['path'], [])

    def test_cycle_and_tree(self):
        tri = TrackGraph('tri', [Vertex(i, i, 0) for i in range(3)],
                         [Edge(0, 0, 1, 1, 1, 1), Edge(1, 1, 2, 1, 1, 1), Edge(2, 2, 0, 1, 1, 1)])
        self.assertTrue(dfs(tri, 0)['cycle']); self.assertFalse(dfs(line(6), 0)['cycle'])

    def test_branching_and_dead_end(self):
        # 0-1-2-3 with a stub 1-4 (4 is a dead end: one road in)
        g = TrackGraph('y', [Vertex(i, i, 0) for i in range(5)],
                       [Edge(0, 0, 1, 1, 1, 1), Edge(1, 1, 2, 1, 1, 1), Edge(2, 2, 3, 1, 1, 1), Edge(3, 1, 4, 1, 1, 1)])
        self.assertEqual([v for v in g.vertices if len(g.adj[v]) == 1 and v != 0], [3, 4])
        self.assertEqual(bfs(g, 0)['reachable'], {0, 1, 2, 3, 4})

    def test_one_way_road_respected(self):
        g = line(3, directed=True)
        self.assertEqual(bfs(g, 0, 2)['path'], [0, 1, 2]); self.assertEqual(bfs(g, 2, 0)['path'], [])
        self.assertFalse(shortest_path(g, 2, 0)['reachable'])

    def test_directed_cycle_detection_uses_active_stack(self):
        acyclic = TrackGraph('dag', [Vertex(i, i, 0) for i in range(4)], [
            Edge(0, 0, 1, 1, 1, 1, directed=True),
            Edge(1, 0, 2, 1, 1, 1, directed=True),
            Edge(2, 1, 3, 1, 1, 1, directed=True),
            Edge(3, 2, 3, 1, 1, 1, directed=True)])
        cyclic = TrackGraph('digraph', [Vertex(i, i, 0) for i in range(3)], [
            Edge(0, 0, 1, 1, 1, 1, directed=True),
            Edge(1, 1, 2, 1, 1, 1, directed=True),
            Edge(2, 2, 0, 1, 1, 1, directed=True)])
        self.assertFalse(dfs(acyclic, 0)['cycle'])
        self.assertTrue(dfs(cyclic, 0)['cycle'])

    def test_undirected_parallel_edges_form_a_cycle(self):
        g = TrackGraph('parallel', [Vertex(0, 0, 0), Vertex(1, 1, 0)], [
            Edge(0, 0, 1, 1, 1, 1), Edge(1, 0, 1, 1, 1, 1)])
        self.assertTrue(dfs(g, 0)['cycle'])

    def test_undirected_road_both_ways(self):
        self.assertEqual(bfs(line(3), 2, 0)['path'], [2, 1, 0])

    def test_bfs_is_minimum_edges_not_minimum_distance(self):
        g = TrackGraph('x', [Vertex(i, i, 0) for i in range(4)],
                       [Edge(0, 0, 3, 10, 1, 1), Edge(1, 0, 1, 2, 1, 1), Edge(2, 1, 2, 2, 1, 1), Edge(3, 2, 3, 2, 1, 1)])
        self.assertEqual(bfs(g, 0, 3)['path'], [0, 3])
        self.assertEqual(shortest_path(g, 0, 3, 'Distance')['path'], [0, 1, 2, 3])

    def test_bfs_matches_reference_on_random_graphs(self):
        rng = random.Random(3)
        for _ in range(60):
            g = random_graph(rng, rng.randint(2, 14), rng.randint(0, 10))
            ref = floyd(TrackGraph('u', list(g.vertices.values()),
                                   [Edge(e.id, e.u, e.v, 1, 1, 1) for e in g.edges.values()]), 'Distance')
            for t in g.vertices:
                p = bfs(g, 0, t)['path']
                self.assertEqual(len(p) - 1 if p else INF, ref[0, t])


class RoutingTests(unittest.TestCase):
    def test_source_equals_target(self):
        g = build_circuit(0)
        for astar in (False, True):
            r = shortest_path(g, 4, 4, astar=astar)
            self.assertEqual((r['path'], r['cost'], r['reachable']), ([4], 0.0, True))

    def test_unreachable_and_missing_target_do_not_crash(self):
        g = TrackGraph('two', [Vertex(i, i, 0) for i in range(3)], [Edge(0, 0, 1, 1, 1, 1)])
        for astar in (False, True):
            for t in (2, 99):
                r = shortest_path(g, 0, t, astar=astar)
                self.assertEqual((r['path'], r['reachable'], r['cost']), ([], False, INF))

    def test_blocked_edge_excluded_then_restored(self):
        g = TrackGraph('sq', [Vertex(0, 0, 0), Vertex(1, 10, 0), Vertex(2, 10, 10), Vertex(3, 0, 10)],
                       [Edge(0, 0, 1, 10, 1, 1), Edge(1, 1, 2, 10, 1, 1), Edge(2, 0, 3, 10, 1, 1), Edge(3, 3, 2, 14, 1, 1)])
        self.assertEqual(shortest_path(g, 0, 2, 'Distance')['path'], [0, 1, 2])
        g.edges[1].status = 'Blocked'
        self.assertEqual(shortest_path(g, 0, 2, 'Distance')['path'], [0, 3, 2])      # recalculation after closure
        g.edges[2].status = 'Blocked'
        self.assertFalse(shortest_path(g, 0, 2, 'Distance')['reachable'])
        g.edges[1].status = g.edges[2].status = 'Open'
        self.assertEqual(shortest_path(g, 0, 2, 'Distance')['path'], [0, 1, 2])

    def test_equal_cost_paths_are_deterministic(self):
        g = TrackGraph('d', [Vertex(0, 0, 0), Vertex(1, 5, 5), Vertex(2, 5, -5), Vertex(3, 10, 0)],
                       [Edge(0, 0, 1, 8, 1, 1), Edge(1, 1, 3, 8, 1, 1), Edge(2, 0, 2, 8, 1, 1), Edge(3, 2, 3, 8, 1, 1)])
        runs = [shortest_path(g, 0, 3, 'Distance') for _ in range(5)]
        self.assertEqual(len({tuple(r['path']) for r in runs}), 1); self.assertEqual(runs[0]['cost'], 16)

    def test_zero_weight_edges(self):
        g = TrackGraph('z', [Vertex(i, i, 0) for i in range(4)],
                       [Edge(0, 0, 1, 0, 0, 0), Edge(1, 1, 2, 0, 0, 0), Edge(2, 2, 3, 5, 1, 1), Edge(3, 0, 3, 9, 1, 1)])
        for astar in (False, True):
            r = shortest_path(g, 0, 3, 'Distance', astar)
            self.assertEqual((r['cost'], r['path']), (5, [0, 1, 2, 3]))

    def test_long_route(self):
        g = line(400)
        r = shortest_path(g, 0, 399, 'Distance'); self.assertEqual((len(r['path']), r['cost']), (400, 399))
        self.assertEqual(shortest_path(g, 0, 399, 'Distance', True)['cost'], 399)

    def test_dijkstra_matches_floyd_warshall_all_presets(self):
        rng = random.Random(5)
        for _ in range(25):
            g = random_graph(rng, rng.randint(2, 12), rng.randint(0, 12))
            for preset in ('Distance', 'Balanced', 'Speed', 'Economy', 'Safety'):
                ref = floyd(g, preset)
                for t in g.vertices:
                    r = shortest_path(g, 0, t, preset)
                    self.assertAlmostEqual(r['cost'], ref[0, t], places=9)

    def test_astar_matches_dijkstra_when_edges_respect_straight_line(self):
        rng = random.Random(9)
        for _ in range(25):
            g = random_graph(rng, rng.randint(3, 14), rng.randint(0, 12))
            for preset in ('Distance', 'Balanced', 'Speed', 'Economy', 'Safety'):
                for t in g.vertices:
                    a = shortest_path(g, 0, t, preset, True)['cost']; b = shortest_path(g, 0, t, preset)['cost']
                    self.assertAlmostEqual(a, b, places=9)

    def test_astar_is_optimal_when_stored_roads_are_shorter_than_geometry(self):
        g = TrackGraph('rounded-roads',
            [Vertex(0, 0, 0), Vertex(1, 10, 0), Vertex(2, 20, 0), Vertex(3, 10, 10)],
            [Edge(0, 0, 1, 9.8, 1, 1), Edge(1, 1, 2, 9.8, 1, 1),
             Edge(2, 0, 3, 12, 1, 1), Edge(3, 3, 2, 12, 1, 1)])
        for preset in ('Distance', 'Balanced', 'Speed', 'Economy', 'Safety'):
            for source in g.vertices:
                for target in g.vertices:
                    a = shortest_path(g, source, target, preset, True)
                    d = shortest_path(g, source, target, preset, False)
                    self.assertAlmostEqual(a['cost'], d['cost'], places=9)

    def test_checkpoint_order_never_skipped(self):
        for i in range(3):
            g = build_circuit(i)
            for preset in ('Balanced', 'Speed', 'Economy', 'Safety'):
                path = checkpoint_route(g, 0, range(1, 13), 0, preset)['path']
                pos = -1
                for cp in range(1, 13):
                    pos = path.index(cp, pos + 1)           # each checkpoint appears after the previous one
                self.assertEqual(path[-1], 0)

    def test_checkpoint_route_reports_failure_when_leg_blocked(self):
        g = build_circuit(0)
        for e in g.edges.values():
            if 5 in (e.u, e.v): e.status = 'Blocked'
        r = checkpoint_route(g, 0, range(1, 13), 0)
        self.assertEqual((r['path'], r['failed_at']), ([], 5))


class ResourceTests(unittest.TestCase):
    @staticmethod
    def exhaustive(items, B):
        best = 0
        for mask in range(1 << len(items)):
            c = sum(items[i][1] for i in range(len(items)) if mask >> i & 1)
            if c <= B: best = max(best, sum(items[i][2] for i in range(len(items)) if mask >> i & 1))
        return best

    def test_knapsack_matches_exhaustive_and_plan_is_feasible(self):
        rng = random.Random(1)
        for _ in range(300):
            items = [(f'I{k}', rng.randint(0, 9), rng.randint(0, 30)) for k in range(rng.randint(0, 10))]
            B = rng.randint(0, 25); r = knapsack_dp(items, B)
            self.assertEqual(r['benefit'], self.exhaustive(items, B))
            by = {i[0]: i for i in items}
            self.assertLessEqual(sum(by[x][1] for x in r['items']), B)
            self.assertEqual(sum(by[x][2] for x in r['items']), r['benefit'])
            self.assertEqual(len(set(r['items'])), len(r['items']))             # each item at most once

    def test_greedy_is_feasible_and_never_beats_dp(self):
        rng = random.Random(2)
        for _ in range(300):
            items = [(f'I{k}', rng.randint(0, 9), rng.randint(0, 30)) for k in range(rng.randint(0, 10))]
            B = rng.randint(0, 25); g = greedy_pickups(items, B)
            self.assertLessEqual(g['cost'], B); self.assertLessEqual(g['benefit'], knapsack_dp(items, B)['benefit'])

    def test_supplied_example_greedy_worse(self):
        items = [('A', 6, 30), ('B', 5, 24), ('C', 5, 24)]
        self.assertEqual((greedy_pickups(items, 10)['benefit'], knapsack_dp(items, 10)['benefit']), (30, 48))

    def test_zero_cost_item_is_always_taken(self):
        items = [('Z', 0, 7), ('A', 5, 10)]
        self.assertIn('Z', greedy_pickups(items, 0)['items']); self.assertEqual(knapsack_dp(items, 0)['benefit'], 7)

    def test_zero_cost_zero_benefit_item_ignored_by_greedy(self):
        self.assertEqual(greedy_pickups([('Z', 0, 0)], 5)['items'], [])

    def test_infeasible_plan_is_empty(self):
        items = [('A', 9, 5), ('B', 8, 4)]
        self.assertEqual(knapsack_dp(items, 3)['items'], []); self.assertEqual(greedy_pickups(items, 3)['items'], [])

    def test_greedy_equal_ratio_tie_prefers_lower_id(self):
        self.assertEqual(greedy_pickups([('B', 5, 10), ('A', 5, 10)], 5)['items'], ['A'])

    def test_zero_budget_and_no_items(self):
        self.assertEqual(knapsack_dp([], 10)['benefit'], 0); self.assertEqual(knapsack_dp([('A', 1, 1)], 0)['items'], [])


class EventHeapTests(unittest.TestCase):
    def test_order_matches_trigger_priority_sequence(self):
        rng = random.Random(4); h = MinHeapEvents(); expect = []
        for k in range(300):
            t, p = rng.randint(0, 10), rng.randint(1, 6); eid = h.push(t, p, 'x', k); expect.append((t, p, eid))
        out = h.pop_due(10)
        self.assertEqual([e['id'] for e in out], [x[2] for x in sorted(expect)])

    def test_simultaneous_events_all_fire_before_later_ones(self):
        h = MinHeapEvents(); h.push(5, 3, 'late'); h.push(2, 9, 'a'); h.push(2, 1, 'b')
        self.assertEqual([e['type'] for e in h.pop_due(2)], ['b', 'a']); self.assertEqual(h.peek()['type'], 'late')

    def test_pop_due_leaves_future_events(self):
        h = MinHeapEvents(); h.push(1, 1, 'a'); h.push(9, 1, 'b')
        self.assertEqual(len(h.pop_due(5)), 1); self.assertEqual(len(h.pop_due(5)), 0); self.assertEqual(len(h.pop_due(9)), 1)

    def test_cancellation_is_lazy_and_idempotent(self):
        h = MinHeapEvents(); a = h.push(1, 1, 'a'); b = h.push(1, 2, 'b')
        h.cancel(a); h.cancel(a); self.assertEqual(len(h.heap), 2)       # still stored until it reaches the top
        self.assertEqual([e['type'] for e in h.pop_due(1)], ['b'])
        h.cancel(b); self.assertEqual(h.pop_due(99), [])                  # cancelling a fired event is harmless

    def test_empty_heap(self):
        h = MinHeapEvents(); self.assertEqual(h.pop_due(10), []); self.assertIsNone(h.peek())


class SortingTests(unittest.TestCase):
    def check_all(self, data):
        snapshot = [dict(r) for r in data]; want = sorted(data, key=comparator_key)
        for fn in (merge_sort, quick_sort, heap_sort):
            self.assertEqual(fn(data), want, fn.__name__)
        self.assertEqual(data, snapshot)                                   # inputs are not mutated
        for k in range(1, len(data) + 3):
            self.assertEqual(top_k(data, k), want[:k], f'k={k}')

    def test_empty_and_singleton(self):
        self.check_all([]); self.check_all([rec(1, 5, 0, 1, 40)])

    def test_random_sorted_reversed(self):
        rng = random.Random(6)
        for n in (2, 7, 50, 200):
            data = [rec(i, rng.randint(0, 25), rng.randint(0, 3), rng.randint(1, 30), rng.uniform(30, 60)) for i in range(n)]
            self.check_all(data); self.check_all(sorted(data, key=comparator_key)); self.check_all(sorted(data, key=comparator_key)[::-1])

    def test_duplicate_heavy(self):
        rng = random.Random(8)
        data = [rec(i, rng.choice((10, 20)), rng.choice((0, 1)), rng.choice((3, 4)), rng.choice((40.0, 41.0))) for i in range(120)]
        self.check_all(data)

    def test_racer_id_is_the_final_tie_breaker(self):
        data = [rec(i, 10, 1, 2, 40.0) for i in (5, 3, 9, 1)]
        for fn in (merge_sort, quick_sort, heap_sort): self.assertEqual([r['id'] for r in fn(data)], [1, 3, 5, 9])

    def test_each_tie_break_level_is_applied_in_order(self):
        a = rec(9, 10, 2, 5, 50.0); b = rec(8, 10, 1, 1, 30.0)            # wins beat position sum
        c = rec(7, 10, 2, 4, 60.0); d = rec(6, 10, 2, 4, 55.0)            # lower position sum, then lower best lap
        self.assertEqual([r['id'] for r in merge_sort([a, b, c, d])], [6, 7, 9, 8])

    def test_top_k_with_k_zero_returns_empty_list(self):
        self.assertEqual(top_k([rec(1, 5, 0, 1, 40)], 0), [])

    def test_top_k_larger_than_n_returns_everything(self):
        data = [rec(i, i, 0, 1, 40.0) for i in range(4)]
        self.assertEqual(top_k(data, 10), sorted(data, key=comparator_key))


class MSTAndBacktrackingTests(unittest.TestCase):
    @staticmethod
    def prim_weight(g):
        import heapq
        seen = {0}; h = [(e.distance, e.id, v) for v, e in g.adj[0]]; heapq.heapify(h); total = 0
        while h and len(seen) < len(g.vertices):
            w, _, v = heapq.heappop(h)
            if v in seen: continue
            seen.add(v); total += w
            for x, e in g.adj[v]:
                if x not in seen: heapq.heappush(h, (e.distance, e.id, x))
        return total

    def test_kruskal_weight_equals_prim_on_random_connected_graphs(self):
        rng = random.Random(10)
        for _ in range(40):
            g = random_graph(rng, rng.randint(2, 15), rng.randint(0, 15))
            mst = kruskal_mst(g)
            self.assertEqual(len(mst), len(g.vertices) - 1)
            self.assertAlmostEqual(sum(e.distance for e in mst), self.prim_weight(g), places=9)

    def test_mst_is_acyclic(self):
        g = random_graph(random.Random(12), 12, 10); mst = kruskal_mst(g)
        sub = TrackGraph('t', list(g.vertices.values()), [Edge(e.id, e.u, e.v, e.distance, 1, 1) for e in mst])
        self.assertFalse(dfs(sub, 0)['cycle'])

    def test_backtracking_finds_valid_placement(self):
        r = backtracking_place(list(range(10)), 3, lambda x, chosen: all(abs(x - c) >= 3 for c in chosen))
        self.assertTrue(r['valid']); self.assertEqual(len(r['selection']), 3)

    def test_backtracking_reports_infeasible(self):
        r = backtracking_place(list(range(5)), 4, lambda x, chosen: all(abs(x - c) >= 3 for c in chosen))
        self.assertFalse(r['valid']); self.assertEqual(r['selection'], [])

    def test_backtracking_respects_state_limit(self):
        r = backtracking_place(list(range(30)), 15, lambda x, chosen: False, limit=50)
        self.assertFalse(r['valid']); self.assertLessEqual(r['states'], 52)


if __name__ == '__main__':
    unittest.main()
