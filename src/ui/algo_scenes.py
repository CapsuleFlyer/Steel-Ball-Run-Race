"""The Route Planner and Algorithm Lab pages (Track Explorer and Algorithm Lab / Visualization in the brief).

Both are full-window pages in the same style as the championship pages (scenes.py): slanted plates, Bitter Black Italic
for headings, the 5x7 bitmap font for small text, rider colours, halftone backdrop.  They draw at logical resolution
(about 640 x 360 art pixels, the Tk side scales by a whole number) and use no Tk, so they render and test without a
window.

They never reimplement an algorithm.  The Route Planner reads src/engine/planner.py and the Lab replays the `trace`
that bfs, dfs, shortest_path, knapsack_dp, kruskal_mst and backtracking_place record, so what is shown is exactly what
the race runs.  Tab switches between the two pages, Esc goes back to the menu.
"""
from __future__ import annotations
import math
from functools import lru_cache
from PIL import Image, ImageDraw
from src.engine import planner as P
from src.ui import hud_art as H, scenes as S, ui_theme as ui

MAP_W, MAP_H = 350, 300                    # the circuit picture at art-pixel size
PIC = ui.S                                 # picture pixels per art pixel (road_points() works in picture pixels)
MUTED = (150, 152, 205)
RIDER_PRESET = {'Balanced': 'gold', 'Speed': 'pink', 'Economy': 'green', 'Safety': 'blue'}
# route layers on the map: key, label, colour, lane offset in pixels, width
LAYERS = (('bfs', 'BFS', 'pink', -3, 2), ('dij', 'DIJKSTRA', 'gold', 0, 2), ('ast', 'A*', 'teal', 3, 2), ('alt', 'ALTERNATIVES', 'white', 0, 1))


# ---------------------------------------------------------------- one circuit, ready to draw
class Context:
    """A circuit and its picture, with vertex positions in art pixels.  Built once per circuit by the game."""
    def __init__(self, index, name, seed, theme, track, roads, map_img):
        self.index, self.name, self.seed, self.theme, self.track = index, name, seed, theme, track
        self.roads = {k: [(x/PIC, y/PIC) for x, y in v] for k, v in roads.items()}
        self.map = map_img.convert('RGBA')
        self.pos = {}
        for e in track.edges.values():
            self.pos.setdefault(e.u, self.roads[e.id][0]); self.pos.setdefault(e.v, self.roads[e.id][-1])
        self.stops = P.stops(track)
        self.labels = dict(self.stops)

    def lines(self, path):
        """Road polylines along a vertex path, each ordered in the direction of travel."""
        out = []
        for a, b in zip(path, path[1:]):
            e = self.track.edge_between(a, b)
            if e is None: continue
            pts = self.roads[e.id]
            out.append(pts if e.u == a else pts[::-1])
        return out

    def nearest(self, x, y, within=14):
        best = min(self.pos.items(), key=lambda kv: (kv[1][0]-x)**2+(kv[1][1]-y)**2)
        return best[0] if math.hypot(best[1][0]-x, best[1][1]-y) <= within else None


# ---------------------------------------------------------------- small drawing helpers
def text(img, s, x, y, colour='cream', anchor='tl', bold=False):
    H.put(img, H.pix(s, colour, bold=bold), x, y, anchor)


def box(w, h, title, border, right=''):
    """Panel with a small gold heading strip."""
    img = S.panel(w, h, border)
    text(img, title, 8, 9, 'gold_l', 'cl', True)
    if right: text(img, right, w-8, 9, 'cream', 'cr')
    ImageDraw.Draw(img).rectangle([6, 15, w-7, 15], fill=ui.col(border))
    return img


def to_segments(polylines, off=0):
    segs = []
    for pts in polylines:
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            dx, dy = x1-x0, y1-y0; L = math.hypot(dx, dy) or 1
            nx, ny = -dy/L*off, dx/L*off
            segs.append(((x0+nx, y0+ny), (x1+nx, y1+ny)))
    return segs


def dash_segments(segs, on, off, phase=0.0):
    out, s, pat = [], 0.0, on+off
    for (x0, y0), (x1, y1) in segs:
        L = math.hypot(x1-x0, y1-y0)
        if L == 0: continue
        ux, uy = (x1-x0)/L, (y1-y0)/L; a = 0.0
        while a < L:
            m = (s+a+phase) % pat
            if m < on:
                run = max(min(on-m, L-a), 1e-3); out.append(((x0+ux*a, y0+uy*a), (x0+ux*(a+run), y0+uy*(a+run)))); a += run
            else:
                a += max(pat-m, 1e-3)                                    # always move forward, even when a float lands on a boundary
        s += L
    return out


def stroke(d, segs, colour, width):
    for p, q in segs: d.line([p, q], fill=colour, width=width)


@lru_cache(maxsize=64)
def tag(label, colour):
    """Small slanted name tag for a map marker."""
    w = H.pix(label, bold=True).width+14
    img, m = H.slant(w, 17, colour, colour+'_d', k=3, pad=3)
    H.put(img, H.pix(label, 'white', bold=True), w//2, 8, 'c')
    return img


@lru_cache(maxsize=64)
def plate(w, h, colour, selected=False, dim=False):
    top = colour if selected else ui.mix(colour, 'ink', .55 if dim else .3)
    img, m = H.slant(w, h, top, colour+'_d', border='white' if selected else 'ink', bw=2 if selected else 1, k=4, glow='pink_l' if selected else None, pad=4)
    H.dots(img, m, w*0.6, 80 if selected else 40)
    return img


@lru_cache(maxsize=256)
def row_plate(label, value, colour, selected, w, dim=False):
    """A setting row: label on the left, value on the right with < > when it can be changed."""
    h = 22
    img = plate(w, h, colour, selected, dim).copy()
    H.put(img, H.pix(label, 'gold_l' if selected else 'cream', bold=True), 14, h//2, 'cl')
    shade = MUTED if dim else None
    v = H.big(value, 10, (shade, shade) if shade else (('white', 'cream') if selected else ('cream', 'gold_l')))
    H.put(img, v, w-16, h//2, 'cr')
    if selected and not dim:
        H.put(img, H.pix('<', 'gold_l', bold=True), w-16-v.width-9, h//2, 'cr'); H.put(img, H.pix('>', 'gold_l', bold=True), w-12, h//2, 'cr')
    return img


@lru_cache(maxsize=64)
def tab_button(label, colour, w, active, hot):
    h = 24
    img, m = H.slant(w, h, colour if (active or hot) else ui.mix(colour, 'ink', .55), colour+'_d', border='white' if (active or hot) else 'ink',
                     bw=2 if (active or hot) else 1, k=4, glow='pink_l' if hot else None, pad=4)
    H.dots(img, m, w*0.7, 70 if active else 30)
    H.put(img, H.pix(label, 'white' if active or hot else MUTED, bold=True), w//2, h//2, 'c')
    return img


def footer(lw, hints):
    im = ui.footer_bar(lw, 17, hints)
    return im.resize((im.width//ui.S, im.height//ui.S), Image.NEAREST)


class AlgoScene(S.Scene):
    """Shared chrome of the two pages: backdrop, heading, circuit line, tab buttons, footer."""
    ACCENT = 'blue'
    TITLE = ''
    HINTS = ()
    CIRCUIT_KEYS = ('Q', 'E')

    def __init__(self, lw, lh, ctx, active):
        super().__init__(lw, lh)
        self.ctx = ctx
        self.active = active                                           # 'planner' or 'lab'
        self.hits = []                                                 # (x0, y0, x1, y1, key) for the mouse
        specs = (('planner', 'ROUTE PLANNER', 'blue', 100), ('lab', 'ALGORITHM LAB', 'purple', 100), ('back', 'BACK', 'pink', 46))
        x = lw-8
        placed = []
        for key, label, colour, w in reversed(specs):
            x -= w; placed.append(dict(key=key, label=label, colour=colour, x=x, y=2, w=w, h=24)); x -= 2
        self.buttons = list(reversed(placed))
        self.default = len(self.buttons)-1
        self.dy = max(0, (lh-360)//2)                                  # spare height on taller screens goes above and below
        self._chrome = None

    def animating(self, t):
        return True

    def draw_buttons(self, img, selected):
        for i, b in enumerate(self.buttons):
            on = b['key'] == self.active
            img.alpha_composite(tab_button(b['label'], b['colour'], b['w'], on, i == selected and not on), (b['x'], b['y']))

    def chrome(self):
        if self._chrome is None:
            lw, lh, c = self.lw, self.lh, self.ctx
            img = S.dim_backdrop(lw, lh).copy()
            title = S.title(self.TITLE, 18)
            img.alpha_composite(title, (8, 1+self.dy))
            # circuit name, seed and the Q / E switch sit between the heading and the tab buttons
            x = 8+title.width+14; y = self.dy
            text(img, c.name.upper(), x, y+9, 'gold_l', 'cl', True)
            text(img, f'SEED {c.seed}', x+H.pix(c.name.upper(), bold=True).width+8, y+9, 'cream', 'cl')
            for k, label in zip(self.CIRCUIT_KEYS, ('PREV', 'NEXT')):
                kc = ui.keycap(k); img.alpha_composite(kc, (x, y+16)); x += kc.width+3
                t = H.pix(label); H.put(img, t, x, y+22, 'cl'); x += t.width+10
            img.alpha_composite(footer(lw, self.HINTS), (0, lh-17))
            self._chrome = img
        return self._chrome.copy()


# ---------------------------------------------------------------- the Route Planner
ROWS = ('mode', 'from', 'to', 'preset')
ROW_LABEL = {'mode': 'ROUTE', 'from': 'FROM', 'to': 'TO', 'preset': 'OBJECTIVE'}
ROW_COLOUR = {'mode': 'blue', 'from': 'teal', 'to': 'pink', 'preset': 'olive'}


def default_state(ctx):
    cps = P.checkpoint_ids(ctx.track)
    to = cps[min(5, len(cps)-1)] if cps else 0
    return dict(row='to', a=P.START, b=to, preset='Balanced', lap=False, layers={'bfs': True, 'dij': True, 'ast': True, 'alt': True})


class PlannerScene(AlgoScene):
    """Track Explorer / Route Planner: the circuit graph with BFS, Dijkstra, A* and alternative routes drawn on it,
    their numbers side by side, what DFS finds, and what each objective would choose.
    ctx = Context; state = the settings to start from (kept when the circuit changes)."""
    ACCENT = 'blue'
    TITLE = 'ROUTE PLANNER'
    HINTS = (('W/S', 'ROW'), ('A/D', 'CHANGE'), ('1-4', 'LAYERS'), ('Q/E', 'CIRCUIT'), ('ENTER', 'SWAP'), ('TAB', 'LAB'), ('ESC', 'BACK'))

    def __init__(self, lw, lh, ctx, state=None):
        super().__init__(lw, lh, ctx, 'planner')
        self.state = state if state is not None else default_state(ctx)
        self.col_x = 6+MAP_W+8
        self.col_w = lw-self.col_x-6
        self._plan = self._plan_key = None
        self._presets = self._presets_key = None
        self._panel = self._panel_key = None
        self._map = self._map_key = None
        self.top = 36+self.dy

    # -- data
    def plan(self):
        s = self.state
        key = (s['a'], s['b'], s['preset'], s['lap'])
        if key != self._plan_key:
            self._plan = P.plan(self.ctx.track, s['a'], s['b'], s['preset'], s['lap']); self._plan_key = key
        return self._plan

    def presets(self):
        s = self.state
        key = (s['a'], s['b'], s['lap'])
        if key != self._presets_key:
            self._presets = P.compare_presets(self.ctx.track, s['a'], s['b'], s['lap']); self._presets_key = key
        return self._presets

    # -- input
    def on_key(self, key):
        """True = handled, a string = an action for the game (switch page, change circuit), None = not mine."""
        s = self.state
        rows = [r for r in ROWS if not (s['lap'] and r in ('from', 'to'))]
        if key in ('w', 'up', 's', 'down'):
            i = rows.index(s['row']) if s['row'] in rows else 0
            s['row'] = rows[(i+(-1 if key in ('w', 'up') else 1)) % len(rows)]; return True
        if key in ('a', 'left', 'd', 'right'):
            self.change(s['row'], -1 if key in ('a', 'left') else 1); return True
        if key in ('1', '2', '3', '4'):
            k = LAYERS[int(key)-1][0]; s['layers'][k] = not s['layers'][k]; return True
        if key in ('return', 'kp_enter', 'x') and not s['lap']:
            s['a'], s['b'] = s['b'], s['a']; return True
        if key == 'tab': return 'lab'
        if key in ('q', 'e'): return f'circuit:{-1 if key == "q" else 1}'
        return None

    def change(self, row, step):
        s = self.state; ids = [v for v, _ in self.ctx.stops]
        if row == 'mode': s['lap'] = not s['lap']
        elif row == 'preset': s['preset'] = P.PRESETS[(P.PRESETS.index(s['preset'])+step) % len(P.PRESETS)]
        elif row in ('from', 'to'):
            k = 'a' if row == 'from' else 'b'
            s[k] = ids[(ids.index(s[k])+step) % len(ids)]

    def on_click(self, x, y):
        s = self.state
        for x0, y0, x1, y1, key in self.hits:
            if x0 <= x <= x1 and y0 <= y <= y1:
                if key.startswith('row:'):
                    s['row'] = key[4:]; return True
                if key.startswith('preset:'):
                    s['preset'] = key[7:]; return True
                if key.startswith('layer:'):
                    k = key[6:]; s['layers'][k] = not s['layers'][k]; return True
        mx, my = x-6, y-(self.top)
        if 0 <= mx < MAP_W and 0 <= my < MAP_H and not s['lap']:
            v = self.ctx.nearest(mx, my)
            if v is not None:
                s['a' if s['row'] == 'from' else 'b'] = v
                if s['row'] not in ('from', 'to'): s['row'] = 'to'
                return True
        return None

    # -- the map
    def map_layer(self):
        """Circuit picture with the static route layers on it (rebuilt only when the plan or the layers change)."""
        s, c = self.state, self.ctx
        key = (self._plan_key, tuple(sorted(s['layers'].items())))
        plan = self.plan()
        if key == self._map_key: return self._map
        img = c.map.copy(); d = ImageDraw.Draw(img, 'RGBA'); g = c.track
        routes = {'alt': [], 'bfs': plan['bfs']['info'], 'dij': plan['dijkstra']['info'], 'ast': plan['astar']['info']}
        self._segs = {}
        for k, label, colour, off, width in LAYERS:
            if not s['layers'][k]: continue
            if k == 'alt':
                self._segs[k] = [to_segments(c.lines(p)) for p in plan['alts']['paths']]
            elif routes[k]:
                self._segs[k] = [to_segments(c.lines(routes[k]['path']), off)]
        for k, label, colour, off, width in LAYERS:                      # dark edge first, so each lane stays readable on any map
            for segs in self._segs.get(k, []):
                stroke(d, segs, ui.col('ink')+(235,), width+2)
        for k, label, colour, off, width in LAYERS:
            for segs in self._segs.get(k, []):
                if k == 'alt': stroke(d, dash_segments(segs, 2, 2), ui.col('white')+(255,), 1)
                elif k != 'ast': stroke(d, segs, ui.col(colour)+(255,), width)
        for v in plan['dead']:                                           # dead ends (DFS analysis): a red cross
            x, y = c.pos[v]
            for a, b in (((-3, -3), (3, 3)), ((-3, 3), (3, -3))):
                d.line([(x+a[0], y+a[1]), (x+b[0], y+b[1])], fill=ui.col('ink'), width=3)
                d.line([(x+a[0], y+a[1]), (x+b[0], y+b[1])], fill=ui.col('red'), width=1)
        self._map, self._map_key = img, key
        return img

    def draw_map(self, img, t):
        s, c = self.state, self.ctx; plan = self.plan()
        top = self.top
        base = self.map_layer().copy(); d = ImageDraw.Draw(base, 'RGBA')
        for segs in self._segs.get('ast', []):                           # A*: dashes that march along the road
            stroke(d, dash_segments(segs, 3, 2, -t*14), ui.col('teal')+(255,), 2)
        pulse = int((t*2) % 1*3)
        marks = [(plan['a'], 'START' if s['lap'] else 'FROM', 'green'), (plan['b'], 'FINISH' if s['lap'] else 'TO', 'pink')]
        if s['lap'] and plan['a'] == plan['b']: marks = marks[:1]
        for v, label, colour in marks:
            x, y = c.pos[v]
            d.ellipse([x-5-pulse, y-5-pulse, x+5+pulse, y+5+pulse], outline=ui.col('white')+(200,))
            d.ellipse([x-4, y-4, x+4, y+4], fill=ui.col('ink')); d.ellipse([x-3, y-3, x+3, y+3], fill=ui.col(colour))
        for v, label, colour in marks:
            x, y = c.pos[v]; tg = tag(label, colour)
            tx = min(max(int(x)-tg.width//2, 0), MAP_W-tg.width); ty = int(y)-14-tg.height//2
            base.alpha_composite(tg, (tx, max(0, ty)))
        if not plan['reachable']:
            ban = S.panel(220, 40, 'red'); H.put(ban, H.big('UNREACHABLE', 18, ('red', 'pink_l')), 110, 15, 'c')
            text(ban, 'NO OPEN ROAD LEADS THERE', 110, 31, 'cream', 'c')
            base.alpha_composite(ban, ((MAP_W-220)//2, (MAP_H-40)//2))
        img.alpha_composite(S.panel(MAP_W+6, MAP_H+6, 'blue'), (3, top-3))
        img.alpha_composite(base, (6, top))
        if s['lap']:
            text(img, 'FULL LAP  START TO EVERY CHECKPOINT IN ORDER, THEN FINISH', 12, top+MAP_H+8, 'cream')

    # -- the right-hand panels
    def settings(self, img, y):
        s, c = self.state, self.ctx
        values = {'mode': 'FULL LAP' if s['lap'] else 'A TO B', 'from': 'START' if s['lap'] else c.labels[s['a']],
                  'to': 'FINISH' if s['lap'] else c.labels[s['b']], 'preset': s['preset'].upper()}
        for i, r in enumerate(ROWS):
            dim = s['lap'] and r in ('from', 'to')
            yy = y+i*16
            img.alpha_composite(row_plate(ROW_LABEL[r], values[r], ROW_COLOUR[r], s['row'] == r and not dim, self.col_w, dim), (self.col_x, yy-4))
            self.hits.append((self.col_x, yy, self.col_x+self.col_w, yy+14, f'row:{r}'))
        return y+len(ROWS)*16+2

    def routes_box(self, w):
        plan, s = self.plan(), self.state
        img = box(w, 72, 'ROUTES', 'blue', 'COLOURS MATCH THE MAP')
        xs = {'name': 24, 'roads': 116, 'dist': 150, 'time': 184, 'fuel': 216, 'cost': w-8}
        for k, label in (('roads', 'ROADS'), ('dist', 'DIST'), ('time', 'TIME'), ('fuel', 'FUEL'), ('cost', 'COST')):
            text(img, label, xs[k], 22, MUTED, 'tr')
        best = plan['dijkstra']['cost'] if plan['reachable'] else None
        entries = (('bfs', plan['bfs']['info'], None), ('dij', plan['dijkstra']['info'], plan['dijkstra']['cost']), ('ast', plan['astar']['info'], plan['astar']['cost']))
        for i, (k, info, cost) in enumerate(entries):
            y = 33+i*10
            name, colour = next((l, c) for kk, l, c, _, _ in LAYERS if kk == k)
            on = s['layers'][k]
            if on: img.alpha_composite(ui.keycap(str(i+1), 9), (6, y-5))
            else: text(img, str(i+1), 9, y, MUTED, 'cl')
            text(img, name, xs['name'], y, colour if on else MUTED, 'cl', True)
            if info is None:
                text(img, 'NO ROUTE', xs['roads'], y, 'red', 'cr'); continue
            text(img, str(info['roads']), xs['roads'], y, 'cream', 'cr')
            text(img, f"{info['distance']:.0f}", xs['dist'], y, 'cream', 'cr')
            text(img, f"{info['time']:.0f}", xs['time'], y, 'cream', 'cr')
            text(img, f"{info['fuel']:.1f}", xs['fuel'], y, 'cream', 'cr')
            worse = best is not None and info['cost'] > best+1e-9
            text(img, f"{info['cost']:.3f}", xs['cost'], y, 'pink_l' if worse else 'lime', 'cr', True)
        y = 63
        kc = ui.keycap('4', 9)
        if s['layers']['alt']: img.alpha_composite(kc, (6, y-5))
        else: text(img, '4', 9, y, MUTED, 'cl')
        text(img, 'ALT ROUTES', xs['name'], y, 'white' if s['layers']['alt'] else MUTED, 'cl', True)
        n = len(plan['alts']['paths'])
        text(img, 'NOT SHOWN FOR A LAP' if s['lap'] else (f'{n} FOUND BY BOUNDED DFS' if n else 'NONE WITHIN THE LIMITS'), xs['cost'], y, 'cream', 'cr')
        return img

    def counters_box(self, w):
        plan = self.plan()
        img = box(w, 78, 'WHAT EACH ALGORITHM DID', 'blue')
        b, d, a = plan['bfs']['metrics'], plan['dijkstra']['metrics'], plan['astar']['metrics']
        rows = (('BFS', 'pink', f'VISITED {b.visited}  EDGES {b.examined_edges}', None),
                ('DIJKSTRA', 'gold', f'EXP {d.expanded}  RELAX {d.relaxed}  HEAP {d.heap_pushes+d.heap_pops}', d.expanded),
                ('A*', 'teal', f'EXP {a.expanded}  RELAX {a.relaxed}  HEAP {a.heap_pushes+a.heap_pops}', a.expanded))
        top = max(d.expanded, a.expanded, 1)
        for i, (name, colour, line, exp) in enumerate(rows):
            y = 26+i*10
            text(img, name, 8, y, colour, 'cl', True); text(img, line, 74, y, 'cream', 'cl')
            if exp is not None:
                n = max(1, round(exp/top*34)); dd = ImageDraw.Draw(img)
                dd.rectangle([w-8-34, y-3, w-9, y+3], fill=ui.col('ink')); dd.rectangle([w-8-n, y-2, w-9, y+2], fill=ui.col(colour))
        i, j = plan['bfs']['info'], plan['dijkstra']['info']
        if i and j:
            if i['roads'] < j['roads'] and i['cost'] > j['cost']+1e-9: note = f'BFS: FEWER ROADS ({i["roads"]} VS {j["roads"]}) BUT HIGHER COST'
            elif i['cost'] > j['cost']+1e-9: note = 'BFS COUNTS ROADS, NOT COST: DIJKSTRA WINS'
            else: note = 'BFS ALSO HAS THE LOWEST COST HERE'
            text(img, note, 8, 58, 'cream', 'cl')
            if plan['same_cost']:
                diff = d.expanded-a.expanded
                word = f'{abs(diff)} FEWER' if diff > 0 else (f'{abs(diff)} MORE' if diff < 0 else 'THE SAME NUMBER')
                text(img, f'A* SAME COST, EXPANDED {word}', 8, 69, 'lime', 'cl')
            else:
                text(img, 'A* COST DIFFERS FROM DIJKSTRA', 8, 69, 'red', 'cl')
        else:
            text(img, 'UNREACHABLE: BOTH SEARCHES STOPPED CLEANLY', 8, 63, 'red', 'cl')
        return img

    def facts_box(self, w):
        plan, c = self.plan(), self.ctx
        total = len([1 for v in c.track.vertices.values() if v.checkpoint_order])
        img = box(w, 46, 'GRAPH FACTS', 'blue', f'{len(plan["reach_cps"])}/{total} CHECKPOINTS REACHED')
        reach = set(plan['reach_cps'])
        dd = ImageDraw.Draw(img)
        for n in range(1, total+1):
            x = 8+(n-1)*(min(20, (w-16)//max(1, total)))
            wd = min(20, (w-16)//max(1, total))-2
            on = n in reach
            dd.rectangle([x, 21, x+wd, 30], fill=ui.col('ink'))
            dd.rectangle([x+1, 22, x+wd-1, 29], fill=ui.col('gold') if on else (36, 38, 80))
            H.put(img, H.alpha_text(str(n), 'ink' if on else MUTED), x+wd//2+1, 26, 'c')
        dead = ', '.join(str(v) for v in plan['dead']) or 'NONE'
        text(img, f'CYCLE {"YES" if plan["cycle"] else "NO"}  COMPONENTS {plan["components"]}  DEAD ENDS (RED X) {len(plan["dead"])}: {dead}', 8, 37, 'cream', 'cl')
        return img

    def presets_strip(self, w, y):
        """One chip per objective: the route it would pick, and whether that differs from Balanced."""
        s = self.state; rows = self.presets()
        cw = (w-3*3)//4
        out = Image.new('RGBA', (w+6, 40), (0, 0, 0, 0))
        for i, (name, info, differs) in enumerate(rows):
            on = name == s['preset']
            colour = RIDER_PRESET[name]
            chip, m = H.slant(cw+6, 40, colour, colour+'_d', border='white' if on else 'ink', bw=2 if on else 1, k=4, pad=3, glow='pink_l' if on else None)
            text(chip, name.upper(), 10, 11, 'white', 'cl', True)
            if info: text(chip, f'{info["roads"]} ROADS', 10, 21, 'cream', 'cl')
            else: text(chip, 'NO ROUTE', 10, 21, 'red', 'cl')
            status, shade = ('BASE', 'cream') if i == 0 else (('DIFFERS', 'gold_l') if differs else ('SAME', 'cream'))
            text(chip, status, 10, 30, shade, 'cl', differs)
            out.alpha_composite(chip, (i*(cw+3)-3, 0))
            self.hits.append((self.col_x+i*(cw+3), y, self.col_x+i*(cw+3)+cw, y+34, f'preset:{name}'))
        return out

    def right_column(self):
        """All the right-hand panels in one transparent layer, rebuilt only when something they show has changed."""
        s = self.state; self.plan()
        key = (self._plan_key, s['row'], s['preset'], s['lap'], tuple(sorted(s['layers'].items())))
        if key == self._panel_key: return self._panel
        self.hits = []
        layer = Image.new('RGBA', (self.lw, self.lh), (0, 0, 0, 0))
        x, w, y = self.col_x, self.col_w, self.top
        self.settings(layer, y); y += len(ROWS)*16+3
        layer.alpha_composite(self.routes_box(w), (x, y))
        for i, (k, _, _, _, _) in enumerate(LAYERS):                      # clicking a route row toggles its layer
            self.hits.append((x, y+28+i*10, x+w, y+38+i*10, f'layer:{k}'))
        y += 72+3
        layer.alpha_composite(self.counters_box(w), (x, y)); y += 78+3
        layer.alpha_composite(self.facts_box(w), (x, y)); y += 46+3
        layer.alpha_composite(self.presets_strip(w, y), (x-3, y-3))
        self._panel, self._panel_key = layer, key
        return layer

    def render(self, t, selected=0):
        img = self.chrome()
        layer = self.right_column()
        self.draw_map(img, t)
        img.alpha_composite(layer)
        self.draw_buttons(img, selected)
        return img
