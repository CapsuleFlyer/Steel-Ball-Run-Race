"""Algorithm implementations shared by gameplay and Algorithm Lab.
All routines are deterministic and instrument their principal operations.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field
from heapq import heappush, heappop
from itertools import count
from math import hypot
from typing import Any, Callable
import random, time

AVOID_PENALTY = 0.8            # a road already used by other opponents counts as 1.8x as long

@dataclass
class Metrics:
    visited: int = 0
    examined_edges: int = 0
    expanded: int = 0
    relaxed: int = 0
    heap_pushes: int = 0
    heap_pops: int = 0
    comparisons: int = 0

@dataclass
class Vertex:
    id: int; x: float; y: float; type: str = 'Intersection'
    checkpoint_order: int | None = None; active: bool = True

@dataclass
class Edge:
    id: int; u: int; v: int; distance: float; base_time: float
    fuel_cost: float; difficulty: int = 1; status: str = 'Open'
    shortcut: bool = False; directed: bool = False; obstacle: float = 0.0
    speed_factor: float = 1.0

class TrackGraph:
    def __init__(self, name='Circuit', vertices=None, edges=None):
        self.name=name; self.vertices={v.id:v for v in (vertices or [])}
        self.edges={e.id:e for e in (edges or [])}; self.adj={i:[] for i in self.vertices}
        self.avoid=frozenset()     # road ids that the 'Avoid' preset makes less attractive
        self._rebuild()
    def _rebuild(self):
        self.adj={i:[] for i in self.vertices}
        for e in self.edges.values():
            self.adj.setdefault(e.u,[]).append((e.v,e))
            if not e.directed: self.adj.setdefault(e.v,[]).append((e.u,e))
        for a in self.adj.values(): a.sort(key=lambda z:(z[0],z[1].id))
    def add_edge(self,e):
        self.edges[e.id]=e; self._rebuild()
    def neighbors(self,u): return [(v,e) for v,e in self.adj.get(u,[]) if e.status!='Blocked']
    def edge_between(self,u,v):
        return next((e for x,e in self.adj.get(u,[]) if x==v and e.status!='Blocked'),None)
    def edge_cost(self,e,preset='Balanced'):
        if preset == 'Distance': return e.distance
        # 'Avoid' = distance, but roads listed in self.avoid cost AVOID_PENALTY more. Still
        # non-negative, so Dijkstra stays optimal; used to find a route that keeps off other racers' roads.
        if preset == 'Avoid': return e.distance*(1+AVOID_PENALTY*(e.id in self.avoid))
        # Documented normalization references: distance/100, time/20, fuel/20,
        # difficulty penalty (difficulty-1)/4, obstacle penalty on 0..1 scale.
        w={'Balanced':(.25,.25,.20,.20,.10),'Speed':(.15,.55,.10,.10,.10),
           'Economy':(.15,.15,.55,.10,.05),'Safety':(.10,.15,.10,.45,.20)}[preset]
        d=e.distance/100; t=e.base_time*e.speed_factor/20
        f=e.fuel_cost/20; r=(e.difficulty-1)/4; o=e.obstacle
        return sum(a*b for a,b in zip(w,(d,t,f,r,o)))
    def path_stats(self,path,preset='Balanced'):
        dist=tm=fuel=cost=0.0
        for u,v in zip(path,path[1:]):
            e=self.edge_between(u,v)
            if e is None: return None
            dist+=e.distance; tm+=e.base_time*e.speed_factor; fuel+=e.fuel_cost*(1+.1*(e.difficulty-1)); cost+=self.edge_cost(e,preset)
        return {'distance':dist,'time':tm,'fuel':fuel,'cost':cost}

def _snap(m): return dict(vars(m))

def bfs(g:TrackGraph,start:int,target:int|None=None,trace=None):
    """trace: optional list.  When given, one step per expanded vertex is appended (the Algorithm Lab replays
    it); with trace=None nothing is recorded and the search is exactly as before."""
    m=Metrics(); q=deque([start]); parent={start:None}; order=[]
    while q:
        u=q.popleft(); order.append(u); m.visited+=1
        if u==target:
            if trace is not None: trace.append({'node':u,'new':[],'frontier':list(q),'m':_snap(m),'done':True})
            break
        found=[]
        for v,e in g.neighbors(u):
            m.examined_edges+=1
            if v not in parent: parent[v]=u; q.append(v); found.append((v,e.id))
        if trace is not None: trace.append({'node':u,'new':found,'frontier':list(q),'m':_snap(m)})
    path=[]
    if target is not None and target in parent:
        x=target
        while x is not None: path.append(x); x=parent[x]
        path.reverse()
    return {'order':order,'path':path,'reachable':set(parent),'metrics':m}

def dfs(g:TrackGraph,start:int,trace=None):
    """Iterative DFS over every component with cycle detection for mixed directed/undirected edges.
    trace: optional list of steps for the Algorithm Lab ('visit' = new vertex, 'cycle' = back edge found)."""
    m=Metrics(); color={v:0 for v in g.vertices}; order=[]; components=[]; cycle=False
    def visit(root):
        nonlocal cycle
        component=[]
        color[root]=1; order.append(root); component.append(root); m.visited+=1
        stack=[(root,iter(g.neighbors(root)),None)]
        if trace is not None: trace.append({'kind':'visit','node':root,'from':None,'stack':[root],'m':_snap(m)})
        while stack:
            u,it,parent_edge=stack[-1]
            try:
                v,e=next(it); m.examined_edges+=1
            except StopIteration:
                color[u]=2; stack.pop(); continue
            if color[v]==0:
                color[v]=1; order.append(v); component.append(v); m.visited+=1
                stack.append((v,iter(g.neighbors(v)),e.id))
                if trace is not None: trace.append({'kind':'visit','node':v,'from':u,'stack':[s[0] for s in stack],'m':_snap(m)})
            elif e.directed:
                if color[v]==1:
                    cycle=True
                    if trace is not None: trace.append({'kind':'cycle','node':u,'to':v,'stack':[s[0] for s in stack],'m':_snap(m)})
            elif e.id!=parent_edge:
                # In an undirected DFS, a visited endpoint other than the exact
                # tree edge identifies a cycle (including parallel edges/self-loops).
                cycle=True
                if trace is not None: trace.append({'kind':'cycle','node':u,'to':v,'stack':[s[0] for s in stack],'m':_snap(m)})
        components.append(component)
    if start in g.vertices:
        visit(start)
    for root in sorted(g.vertices):
        if color[root]==0:
            visit(root)
    return {'order':order,'cycle':cycle,'components':components,'metrics':m}

def alternative_paths(g,start,target,main=(),max_paths=4,max_edges=10,max_states=20000):
    """Bounded DFS: simple start->target paths that differ from the main route.
    Enumerating every simple path is exponential, so path count, length and states are capped."""
    found=[]; states=0; main=list(main)
    def visit(u,path):
        nonlocal states
        states+=1
        if len(found)>=max_paths or states>max_states: return
        if u==target:
            if path!=main: found.append(path[:])
            return
        if len(path)>max_edges: return
        for v,_ in g.neighbors(u):
            if v not in path: path.append(v); visit(v,path); path.pop()
    visit(start,[start])
    return {'paths':found,'states':states}

def _open(heap,dist,closed):
    """Vertices waiting in the priority queue with a current (not stale) entry, for the trace."""
    return sorted({x[3] for x in heap if x[1]==dist.get(x[3]) and x[3] not in closed})

def dead_ends(g,finish=0):
    """Dead ends as the brief defines them: non-mandatory vertices from which the finish cannot be reached without
    reversing.  Searches (vertex, road just used) states and never allows the immediate U-turn.  A vertex is a dead end
    when this fails for every road that leads into it.  O(V * deg * E) which is tiny for a circuit."""
    def reaches(v,came):
        seen={(v,came)}; stack=[(v,came)]
        while stack:
            u,last=stack.pop()
            if u==finish and last is not None: return True
            for w,e in g.neighbors(u):
                if e.id==last: continue
                if (w,e.id) not in seen: seen.add((w,e.id)); stack.append((w,e.id))
        return False
    out=[]
    for v in sorted(g.vertices):
        vert=g.vertices[v]
        if v==finish or vert.checkpoint_order or vert.type in ('Start','Finish'): continue
        into=[e.id for u,adj in g.adj.items() for w,e in adj if w==v and e.status!='Blocked']
        if not into or not any(reaches(v,e) for e in into): out.append(v)
    return out

def shortest_path(g,start,target,preset='Balanced',astar=False,trace=None):
    """Dijkstra (astar=False) or A*.  trace: optional list; one step per expanded vertex for the Algorithm Lab."""
    m=Metrics(); serial=count(); heap=[(0.0,0,next(serial),start)]; dist={start:0.0}; parent={}; closed=set()
    goal=g.vertices.get(target); source=g.vertices.get(start)
    # The straight-line heuristic is scaled by a conservative lower bound on
    # scalar cost per distance. A zero bound safely reduces A* to Dijkstra.
    # Stored road distance can be rounded down below the Euclidean endpoint distance.
    # Use the actual geometric length in the lower-bound ratio so h(u) <= cost(u,v)+h(v).
    ratios=[]
    for e in g.edges.values():
        if e.status=='Blocked': continue
        geometric=hypot(g.vertices[e.u].x-g.vertices[e.v].x,
                        g.vertices[e.u].y-g.vertices[e.v].y)
        if geometric>0:
            ratios.append(g.edge_cost(e,preset)/geometric)
    scale=min(ratios) if ratios else 0.0
    def h(v):
        if not astar or goal is None: return 0.0
        p=g.vertices[v]; return hypot(p.x-goal.x,p.y-goal.y)*scale
    while heap:
        f,du,_,u=heappop(heap); m.heap_pops+=1
        if du!=dist.get(u): continue
        if u in closed: continue
        closed.add(u); m.expanded+=1
        if u==target:
            if trace is not None: trace.append({'node':u,'g':du,'new':[],'frontier':_open(heap,dist,closed),'m':_snap(m),'done':True})
            break
        better=[]
        for v,e in g.neighbors(u):
            m.relaxed+=1; nd=du+g.edge_cost(e,preset)
            if nd+1e-12<dist.get(v,float('inf')):
                dist[v]=nd; parent[v]=u; heappush(heap,(nd+h(v),nd,next(serial),v)); m.heap_pushes+=1; better.append((v,nd))
        if trace is not None: trace.append({'node':u,'g':du,'new':better,'frontier':_open(heap,dist,closed),'m':_snap(m)})
    path=[]
    if start==target: path=[start]
    elif target in dist:
        x=target; path=[x]
        while x!=start: x=parent[x]; path.append(x)
        path.reverse()
    return {'path':path,'cost':dist.get(target,float('inf')),'metrics':m,'reachable':target in dist}

def checkpoint_route(g,start,checkpoints,finish,preset='Balanced',astar=False):
    route=[start]; legs=[]; cur=start
    for target in list(checkpoints)+[finish]:
        result=shortest_path(g,cur,target,preset,astar)
        if not result['path']: return {'path':[],'legs':legs,'failed_at':target}
        route.extend(result['path'][1:]); legs.append(result); cur=target
    return {'path':route,'legs':legs}

def knapsack_dp(items,budget,trace=None):
    """0/1 knapsack.  trace: optional list that receives one dict with the whole table (row i = first i items), so the
    Algorithm Lab can show it filling in row by row."""
    n=len(items); dp=[[0]*(budget+1) for _ in range(n+1)]
    for i,(iid,c,v) in enumerate(items,1):
        for b in range(budget+1):
            dp[i][b]=dp[i-1][b] if c>b else max(dp[i-1][b],dp[i-1][b-c]+v)
    chosen=[]; b=budget; path=[]
    for i in range(n,0,-1):
        if dp[i][b]!=dp[i-1][b]:
            iid,c,v=items[i-1]; chosen.append(iid); path.append((i,b)); b-=c
    if trace is not None: trace.append({'dp':[row[:] for row in dp],'items':list(items),'budget':budget,'taken':path})
    return {'benefit':dp[n][budget],'items':list(reversed(chosen)),'states':(n+1)*(budget+1)}

def greedy_pickups(items,budget,trace=None):
    """trace: optional list; one (item id, cost, benefit, taken) per item in the order greedy looked at it."""
    chosen=[]; used=0; benefit=0
    for iid,c,v in sorted((x for x in items if x[1]==0 and x[2]>0),key=lambda x:x[0]):
        chosen.append(iid); benefit+=v
        if trace is not None: trace.append((iid,c,v,True))
    rest=sorted((x for x in items if x[1]>0),key=lambda x:(-x[2]/x[1],x[0]))
    for iid,c,v in rest:
        take=used+c<=budget
        if take: chosen.append(iid); used+=c; benefit+=v
        if trace is not None: trace.append((iid,c,v,take))
    return {'benefit':benefit,'items':chosen,'cost':used}

class MinHeapEvents:
    def __init__(self): self.heap=[]; self.seq=count(); self.cancelled=set(); self.operations=0
    def push(self,trigger,priority,kind,target=None,duration=None,payload=None):
        eid=next(self.seq); heappush(self.heap,(trigger,priority,eid,{'id':eid,'type':kind,'target':target,'duration':duration,'payload':payload})); self.operations+=1; return eid
    def cancel(self,eid): self.cancelled.add(eid)
    def pop_due(self,now):
        out=[]
        while self.heap and self.heap[0][0]<=now:
            _,_,eid,event=heappop(self.heap); self.operations+=1
            if eid not in self.cancelled: out.append(event)
        return out
    def peek(self): return self.heap[0][3] if self.heap else None

class DSU:
    def __init__(self,n): self.p=list(range(n)); self.rank=[0]*n
    def find(self,x):
        while self.p[x]!=x: self.p[x]=self.p[self.p[x]]; x=self.p[x]
        return x
    def union(self,a,b):
        a=self.find(a); b=self.find(b)
        if a==b:return False
        if self.rank[a]<self.rank[b]: a,b=b,a
        self.p[b]=a
        if self.rank[a]==self.rank[b]:self.rank[a]+=1
        return True

def kruskal_mst(g,trace=None):
    """trace: optional list; one (edge id, accepted) per edge in the order Kruskal considered it."""
    d=DSU(len(g.vertices)); chosen=[]
    for e in sorted((e for e in g.edges.values() if not e.directed),key=lambda e:(e.distance,e.id)):
        ok=d.union(e.u,e.v)
        if ok: chosen.append(e)
        if trace is not None: trace.append((e.id,ok))
    return chosen

def backtracking_place(candidates,required,valid,limit=10000,trace=None):
    """trace: optional list; one (state number, candidate index, chosen so far, accepted) per state tried."""
    explored=0; answer=[]
    def rec(i):
        nonlocal explored
        explored+=1
        if explored>limit:return False
        if len(answer)==required:return True
        if i>=len(candidates) or len(candidates)-i<required-len(answer):return False
        item=candidates[i]
        ok=valid(item,answer)
        if trace is not None: trace.append((explored,i,list(answer),bool(ok)))
        if ok:
            answer.append(item)
            if rec(i+1):return True
            answer.pop()
        return rec(i+1)
    ok=rec(0)
    return {'valid':ok,'selection':answer[:] if ok else [],'states':explored,'limit':limit}

def comparator_key(r):
    return (-r['points'],-r['wins'],r['position_sum'],r['best_lap'],r['id'])
def counting_key(counter,key=comparator_key):
    """A key function that counts the comparisons a sort makes (counter is a one-item list).  The sorts and top_k use
    the same comparator; this only wraps it so the Lab and Experiment 5 can report comparison counts."""
    class Counted:
        __slots__=('k',)
        def __init__(self,k):self.k=k
        def __eq__(self,o):return self.k==o.k
        def __lt__(self,o):counter[0]+=1;return self.k<o.k
        def __le__(self,o):counter[0]+=1;return self.k<=o.k
        def __gt__(self,o):counter[0]+=1;return self.k>o.k
    return lambda r:Counted(key(r))
def merge_sort(a,key=comparator_key):
    if len(a)<=1:return a[:]
    mid=len(a)//2; l=merge_sort(a[:mid],key); r=merge_sort(a[mid:],key); out=[]; i=j=0
    while i<len(l) and j<len(r):
        if key(l[i])<=key(r[j]):out.append(l[i]);i+=1
        else:out.append(r[j]);j+=1
    return out+l[i:]+r[j:]
def merge_sort_trace(a,key=comparator_key):
    """merge_sort again, step for step, but it also records every split and merge so the standings screen can
    show the algorithm working.  Returns (sorted list, steps); a step is ('split', depth, left, right) or
    ('merge', depth, left, right, merged), in the order the sort performs them."""
    steps=[]
    def rec(a,depth):
        if len(a)<=1:return a[:]
        mid=len(a)//2; steps.append(('split',depth,a[:mid],a[mid:]))
        l=rec(a[:mid],depth+1); r=rec(a[mid:],depth+1); out=[]; i=j=0
        while i<len(l) and j<len(r):
            if key(l[i])<=key(r[j]):out.append(l[i]);i+=1
            else:out.append(r[j]);j+=1
        out+=l[i:]+r[j:]; steps.append(('merge',depth,l,r,out))
        return out
    return rec(list(a),0),steps
def quick_sort(a,key=comparator_key,trace=None):
    """In-place quicksort (middle pivot, Hoare-style partition that groups equal keys).  trace: optional list that gets
    (lo, hi, pivot record, snapshot of the whole list after that partition) once per partition."""
    a=a[:]
    def part(lo,hi):
        mid=(lo+hi)//2; pr=a[mid]; pivot=key(pr); i=lo;j=hi
        while i<=j:
            while key(a[i])<pivot:i+=1
            while key(a[j])>pivot:j-=1
            if i<=j:a[i],a[j]=a[j],a[i];i+=1;j-=1
        if trace is not None: trace.append((lo,hi,pr,list(a)))
        if lo<j:part(lo,j)
        if i<hi:part(i,hi)
    if a:part(0,len(a)-1)
    return a
def heap_sort(a,key=comparator_key,trace=None):
    """Heap sort with a binary min-heap (heapq).  trace: optional list that gets (record taken out, items left in the heap)."""
    import heapq
    h=[(key(x),i,x) for i,x in enumerate(a)]; heapq.heapify(h); out=[]
    while h:
        x=heapq.heappop(h)[2]; out.append(x)
        if trace is not None: trace.append((x,len(h)))
    return out
def top_k(a,k,key=comparator_key):
    # Keep the k best records in a bounded max-heap via reversed key wrapper.
    if k<=0: return []
    import heapq
    class Rev:
        def __init__(self,k):self.k=k
        def __lt__(self,o):return self.k>o.k
    h=[]
    for i,x in enumerate(a):
        item=(Rev(key(x)),i,x)
        if len(h)<k:heapq.heappush(h,item)
        elif key(x)<h[0][0].k:heapq.heapreplace(h,item)
    return [z[2] for z in sorted(h,key=lambda z:(key(z[2]),z[1]))]

# Circuit data: 12 mandatory checkpoint vertices on each circuit, two shortcuts,
# a cycle, branch/dead-end, service locations and alternative paths.
def build_circuit(index=0):
    names=['Coastal Sprint','Desert Run','Mountain Loop']; name=names[index%3]
    coords=[(70,250),(150,100),(250,70),(360,110),(470,80),(570,150),(620,270),(550,390),(430,430),(300,390),(170,420),(70,330),
            (220,220),(390,250),(500,300),(300,290),(600,60),(40,80),(320,500)]
    # Slightly reshape circuits for distinct topology.
    if index==1: coords=[(x,500-y) for x,y in coords]
    if index==2: coords=[(x+int(25*((i%3)-1)),y+int(20*((i%4)-1))) for i,(x,y) in enumerate(coords)]
    verts=[]
    for i,(x,y) in enumerate(coords):
        typ='Checkpoint' if 1<=i<=12 else ('Start' if i==0 else 'Finish' if i==0 else 'Intersection')
        if i in (5,10):typ='FuelStation'
        if i in (3,8,13,14,18):typ='NitroPickup'
        verts.append(Vertex(i,x,y,typ,i if 1<=i<=12 else None))
    pairs=[(0,1),(1,2),(2,3),(3,4),(4,5),(5,6),(6,7),(7,8),(8,9),(9,10),(10,11),(11,0),
           (1,12),(12,15),(15,9),(3,13),(13,7),(5,14),(14,10),(2,17),(17,0),(8,18),(18,6),(4,16),
           (12,13),(13,14),(11,12),(12,0)]
    # Preserve the ordered checkpoint backbone while changing alternate-road topology.
    if index == 1:
        pairs[12:25]=[(2,12),(12,14),(14,9),(4,13),(13,8),(6,15),(15,10),(3,17),(17,1),(7,18),(18,5),(11,15),(4,16)]
    elif index == 2:
        pairs[12:25]=[(0,15),(15,3),(3,12),(2,14),(14,7),(5,13),(13,9),(4,17),(17,0),(8,18),(18,6),(10,15),(4,16)]
    edges=[]
    for eid,(u,v) in enumerate(pairs):
        d=hypot(coords[u][0]-coords[v][0],coords[u][1]-coords[v][1]); shortcut=eid in (13,19)
        edges.append(Edge(eid,u,v,round(d,1),round(d/8+1,2),round(d/65+0.3,2),1+(eid%5), 'Open',shortcut,False,0.0,1.0))
    # Track validator: Kruskal confirms a connected undirected backbone;
    # backtracking assigns each mandatory checkpoint exactly once.
    graph=TrackGraph(name,verts,edges)
    for v in graph.vertices.values():          # label dead ends (one road in)
        if v.id!=0 and v.type=='Intersection' and len(graph.adj[v.id])==1: v.type='DeadEnd'
    if len(kruskal_mst(graph)) != len(graph.vertices)-1:
        raise ValueError(f'{name}: disconnected candidate circuit')
    placement=backtracking_place(list(range(1,13)),12,
        lambda item,chosen: item in graph.vertices and graph.vertices[item].checkpoint_order==item and item not in chosen,
        limit=1000)
    if not placement['valid']:
        raise ValueError(f'{name}: mandatory checkpoint placement failed validation')
    return graph
