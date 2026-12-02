import os,sys,unittest,random
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))   # repo root, so `src` imports
from src.core.algorithms import *
class AlgorithmTests(unittest.TestCase):
 def test_bfs_shortest_edges(self):
  g=TrackGraph('x',[Vertex(0,0,0),Vertex(1,1,0),Vertex(2,2,0),Vertex(3,1,1)],[Edge(0,0,2,10,1,1),Edge(1,0,1,1,1,1),Edge(2,1,3,1,1,1),Edge(3,3,2,1,1,1)])
  self.assertEqual(len(bfs(g,0,2)['path']),2)
 def test_unreachable(self):
  g=TrackGraph('x',[Vertex(0,0,0),Vertex(1,1,0)],[]);self.assertEqual(bfs(g,0,1)['path'],[]);self.assertFalse(shortest_path(g,0,1)['reachable'])
 def test_dijkstra_astar_equal(self):
  for i in range(3):
   g=build_circuit(i);self.assertAlmostEqual(shortest_path(g,0,8)['cost'],shortest_path(g,0,8,astar=True)['cost'])
 def test_all_checkpoint_legs_reachable(self):
  for i in range(3):
   g=build_circuit(i)
   for preset in ('Balanced','Speed','Economy','Safety'):
    self.assertTrue(checkpoint_route(g,0,range(1,13),0,preset)['path'])
 def test_preset_can_change_route(self):
  g=build_circuit(2)
  self.assertNotEqual(shortest_path(g,0,6,'Balanced')['path'],shortest_path(g,0,6,'Safety')['path'])
 def test_knapsack(self):
  items=[('A',6,30),('B',5,24),('C',5,24)];self.assertEqual(knapsack_dp(items,10)['benefit'],48);self.assertEqual(greedy_pickups(items,10)['benefit'],30)
 def test_sorting_topk(self):
  a=[{'id':i,'points':p,'wins':w,'position_sum':s,'best_lap':b} for i,(p,w,s,b) in enumerate([(2,0,3,50),(9,1,1,40),(9,1,1,41),(4,0,2,45)])]
  expected=merge_sort(a);self.assertEqual(quick_sort(a),expected);self.assertEqual(heap_sort(a),expected);self.assertEqual(top_k(a,2),expected[:2])
 def test_event_order_and_cancel(self):
  h=MinHeapEvents();a=h.push(2,2,'a');h.push(2,1,'b');h.push(2,1,'c');h.cancel(a);self.assertEqual([x['type'] for x in h.pop_due(2)],['b','c'])
 def test_mst(self):
  for i in range(3):
   g=build_circuit(i);self.assertEqual(len(kruskal_mst(g)),len(g.vertices)-1)
if __name__=='__main__':unittest.main()
