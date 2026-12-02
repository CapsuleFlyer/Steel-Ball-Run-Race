"""Route Planner / Algorithm Lab pages, their data layers and the tabbed algorithm drawer, all without a window."""
import os, tempfile
import pytest
from PIL import Image
from src.core import algorithms as A
from src.core.tracks import make_track, THEMES, CIRCUITS
from src.engine import advisor, lab as L, planner as P
from src.engine.race import Race
from src.ui import algo_scenes as AS, hud_art as H, lab_scene as LS, sidebar as sb


def context(index=1, seed=21):
    g = make_track(index, seed)
    from src.ui import render_background as rb
    path = os.path.join(tempfile.gettempdir(), f'test_map_{index}_{seed}.png')
    rb.render(g, THEMES[index], out=path, bolts=False)
    with Image.open(path) as im: m = im.convert('RGB').resize((350, 300), Image.NEAREST)
    return AS.Context(index, CIRCUITS[index], seed, THEMES[index], g, rb.road_points(g, THEMES[index]), m)


@pytest.fixture(scope='module')
def ctx(): return context()


# ---- the trace hooks only watch: results are identical with them on or off
def test_traces_do_not_change_results():
    g = make_track(1, 21)
    steps = []
    assert A.bfs(g, 0, 6, trace=steps)['path'] == A.bfs(g, 0, 6)['path'] and steps
    for astar in (False, True):
        steps = []
        a, b = A.shortest_path(g, 0, 6, 'Speed', astar, trace=steps), A.shortest_path(g, 0, 6, 'Speed', astar)
        assert a['path'] == b['path'] and a['cost'] == b['cost'] and steps
    items = [('A', 6, 30), ('B', 5, 24), ('C', 5, 24)]
    steps = []
    assert A.knapsack_dp(items, 10, trace=steps) == A.knapsack_dp(items, 10) and steps
    recs = L.standings()
    assert A.quick_sort(recs, trace=[]) == A.quick_sort(recs)
    assert A.heap_sort(recs, trace=[]) == A.heap_sort(recs)
    assert [e.id for e in A.kruskal_mst(g, trace=[])] == [e.id for e in A.kruskal_mst(g)]


def test_counting_key_and_dead_ends():
    n = [0]; key = A.counting_key(n)
    A.merge_sort(L.standings(), key=key)
    assert n[0] > 0
    g = make_track(1, 21)
    assert isinstance(A.dead_ends(g), (list, set, tuple, dict))


# ---- planner data
def test_planner_routes_and_presets():
    g = make_track(1, 21)
    plan = P.plan(g, 0, P.checkpoint_ids(g)[5])
    assert plan['reachable'] and plan['dijkstra']['info']['roads'] >= plan['bfs']['info']['roads'] - 99
    assert plan['bfs']['info']['roads'] <= plan['dijkstra']['info']['roads']        # BFS minimises roads, Dijkstra minimises cost
    assert plan['same_cost']                                                         # A* is admissible: same cost as Dijkstra
    assert len(P.compare_presets(g, 0, P.checkpoint_ids(g)[5])) == 4
    lap = P.plan(g, 0, 0, lap=True)
    assert lap['dijkstra']['info']['path'][0] == 0 and lap['dijkstra']['info']['path'][-1] == 0


def test_live_leg_follows_the_player():
    race = Race(make_track(1, 21))
    leg = P.live_leg(race, race.racers[0])
    assert leg['reachable'] and leg['a'] == race.racers[0].vertex
    assert [p[0] for p in leg['presets']] == list(P.PRESETS)


# ---- lab data: every algorithm builds and steps
@pytest.mark.parametrize('key', [a[0] for a in L.ALGOS])
def test_every_lab_algorithm_builds(key, ctx):
    run = L.build(key, ctx)
    assert run['steps'] >= 1


def test_twelve_families():
    assert len(L.ALGOS) == 12


@pytest.mark.parametrize('case', L.ITEM_CASES)
def test_dp_beats_greedy_on_the_demo_cases(case):
    name, items, budget = case
    run = L.item_run('dp', items, budget, name)
    assert run['dp']['benefit'] > run['greedy']['benefit']                          # greedy is not optimal on these
    assert run['dp']['benefit'] == run['exhaustive']                      # DP is: it matches brute force
    assert L.ITEM_CASES[0][1] == [('A', 6, 30), ('B', 5, 24), ('C', 5, 24)]          # the brief's example is the first case


# ---- pages render at several window sizes
@pytest.mark.parametrize('size', [(640, 360), (768, 432), (853, 480)])
def test_pages_render(ctx, size):
    lw, lh = size
    sc = AS.PlannerScene(lw, lh, ctx)
    assert sc.render(1.0, 0).size == size
    for key in ('1', '2', '3', '4', 'tab'): sc.on_key(key)
    assert sc.render(1.0, 0).size == size
    lab = LS.LabScene(lw, lh, ctx)
    for i in range(len(L.ALGOS)):
        lab.state['algo'] = i
        lab.on_key('d'); lab.on_key('d')
        assert lab.render(1.0, 0).size == size


def test_page_state_survives_a_circuit_change(ctx):
    sc = AS.PlannerScene(640, 360, ctx); sc.state['preset'] = 'Speed'
    again = AS.PlannerScene(640, 360, context(0, 21), sc.state)
    assert again.state['preset'] == 'Speed'


def test_keys_return_actions(ctx):
    sc = AS.PlannerScene(640, 360, ctx)
    assert sc.on_key('tab') == 'lab'
    assert LS.LabScene(640, 360, ctx).on_key('tab') == 'planner'


# ---- tabbed drawer
def test_drawer_tabs():
    race = Race(make_track(1, 21)); you = race.racers[0]; fp = advisor.advise(race, you)
    for tab in (0, 1, 2, None):
        lines = sb.drawer_lines(race, fp, you, tab)
        assert lines
        for text, _ in lines:
            assert text == '-' or H.sanitise(text) == text.upper()
        if tab is not None:
            assert H.drawer(212, 200, lines, tab).size == (212, 200)
    assert any('DIJKSTRA' in t for t, _ in sb.drawer_lines(race, fp, you, 1))
    assert any('GREEDY' in t for t, _ in sb.drawer_lines(race, fp, you, 2))
    boxes = H.drawer_tab_boxes(212)
    assert len(boxes) == 3 and boxes[0][2] < boxes[1][0] and boxes[2][2] <= 212-8
