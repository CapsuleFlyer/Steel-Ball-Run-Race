import os, sys, unittest, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))   # repo root, so `src` imports
from src.core import track_generator as T
from src.core.algorithms import kruskal_mst, TrackGraph, Vertex, Edge

class GeneratorTests(unittest.TestCase):
    def test_generated_tracks_pass_validator(self):
        for lay in ('free', 'palm'):
            for s in (1, 2, 3, 4):
                g = T.generate(s, lay); self.assertEqual(T.validate(g), [])
                self.assertGreaterEqual(sum(1 for v in g.vertices.values() if v.checkpoint_order), 10)
                self.assertGreaterEqual(sum(e.shortcut for e in g.edges.values()), 2)
    def test_same_seed_same_circuit(self):
        a = json.dumps(T.to_json(T.generate(7)), sort_keys=True); b = json.dumps(T.to_json(T.generate(7)), sort_keys=True)
        self.assertEqual(a, b)
    def test_invalid_track_rejected(self):
        bad, why = T.invalid_example(T.generate(1)); self.assertTrue(why)
    def test_disconnected_candidate_gives_forest_not_tree(self):
        g = TrackGraph('x', [Vertex(i, i*10, 0) for i in range(4)], [Edge(0, 0, 1, 10, 1, 1), Edge(1, 2, 3, 10, 1, 1)])
        self.assertNotEqual(len(kruskal_mst(g)), len(g.vertices)-1)
    def test_checkpoints_ordered_and_unique(self):
        g = T.generate(3); o = sorted(v.checkpoint_order for v in g.vertices.values() if v.checkpoint_order)
        self.assertEqual(o, list(range(1, len(o)+1)))
    def test_bridge_detection(self):
        g = TrackGraph('x', [Vertex(i, i*10, 0) for i in range(4)], [Edge(0, 0, 1, 1, 1, 1), Edge(1, 1, 2, 1, 1, 1), Edge(2, 2, 0, 1, 1, 1), Edge(3, 2, 3, 1, 1, 1)])
        self.assertEqual(T.bridges(g), {3})
if __name__ == '__main__': unittest.main()
