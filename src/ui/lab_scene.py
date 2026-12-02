"""Algorithm Lab / Visualization page: pick any of the 12 algorithms, step through it on the current circuit or on
its own data, and watch the counters.  The steps come from the real implementations (see src/engine/lab.py)."""
from __future__ import annotations
import math
from functools import lru_cache
from PIL import Image, ImageDraw
from src.core.algorithms import dead_ends
from src.engine import lab as L, planner as P
from src.engine.race import LABEL
from src.ui import hud_art as H, scenes as S, ui_theme as ui
from src.ui.algo_scenes import (AlgoScene, Context, MAP_W, MAP_H, MUTED, text, box, plate, to_segments, dash_segments, stroke, tag)

LIST_W = 130
CHIP_COLOURS = ('gold', 'teal', 'green', 'pink', 'blue', 'orange', 'purple', 'lime', 'red', 'cream')
LAYER_COLOUR = {'bfs': 'pink', 'dfs': 'blue', 'dij': 'gold', 'ast': 'teal', 'mst': 'lime', 'back': 'gold'}
BLURB = {
    'bfs': 'QUEUE: ROADS COUNTED, NOT COST', 'dfs': 'STACK: DEEP FIRST, FINDS CYCLES', 'dij': 'HEAP: LOWEST COST FIRST',
    'ast': 'DIJKSTRA PLUS A DISTANCE GUIDE', 'dp': 'TABLE: BEST BENEFIT FOR EACH BUDGET', 'greedy': 'BEST RATIO FIRST, NO UNDO',
    'back': 'TRY, PRUNE, BACK UP', 'mst': 'CHEAPEST ROADS THAT KEEP IT ONE PIECE', 'heap': 'EVENTS IN TIME, PRIORITY, SEQUENCE ORDER',
    'merge': 'SPLIT, THEN MERGE, STABLE', 'quick': 'PIVOT AND PARTITION', 'hsort': 'HEAP: TAKE THE BEST EACH TIME'}


def wrap(s, chars):
    lines, cur = [], ''
    for word in s.split():
        if len(cur)+len(word)+(1 if cur else 0) > chars: lines.append(cur); cur = word
        else: cur = f'{cur} {word}'.strip()
    return lines+([cur] if cur else [])


@lru_cache(maxsize=256)
def chip(rid, w=19, h=12, dim=False, label=None):
    colour = CHIP_COLOURS[rid % len(CHIP_COLOURS)]
    img = Image.new('RGBA', (w+2, h+2), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    base = ui.col(colour) if not dim else ui.mix(colour, 'ink', .6)
    d.rectangle([0, 0, w, h], fill=ui.col('ink')); d.rectangle([1, 1, w-1, h-1], fill=base)
    d.rectangle([1, 1, w-1, 2], fill=ui.mix(base, 'white', .35))
    H.put(img, H.alpha_text(label if label is not None else str(rid), 'ink' if not dim else MUTED), w//2+1, h//2+1, 'c')
    return img


class LabScene(AlgoScene):
    """ctx = Context; state = {'algo', 'choice', 'step', 'preset'} kept when the circuit changes or the page is left."""
    ACCENT = 'purple'
    TITLE = 'ALGORITHM LAB'
    CIRCUIT_KEYS = ('Z', 'C')
    HINTS = (('W/S', 'ALGORITHM'), ('A/D', 'STEP'), ('SPACE', 'PLAY'), ('Q/E', 'DATA'), ('R', 'RESET'), ('Z/C', 'CIRCUIT'), ('TAB', 'PLANNER'), ('ESC', 'BACK'))

    def __init__(self, lw, lh, ctx, state=None):
        super().__init__(lw, lh, ctx, 'lab')
        self.state = state if state is not None else dict(algo=0, choice={}, step={}, preset='Balanced')
        self.top = 36+self.dy
        self.stage_x = 6+LIST_W+6
        self.right_x = self.stage_x+MAP_W+6
        self.right_w = lw-self.right_x-6
        self.playing = False; self.play_t0 = 0.0; self.play_base = 0; self.rate = 4.0
        self._runs = {}
        self._static = {}

    # -- data
    @property
    def key(self): return L.ALGOS[self.state['algo']][0]

    def choices(self): return L.datasets(self.key, self.ctx)

    def choice_index(self):
        n = len(self.choices())
        if self.key in L.TARGET_KEYS:
            ids = [v for v, _ in self.ctx.stops]
            want = self.state['choice'].get(self.key, P.checkpoint_ids(self.ctx.track)[min(5, len(P.checkpoint_ids(self.ctx.track))-1)])
            return ids.index(want) if want in ids else 0
        return self.state['choice'].get(self.key, 0) % n

    def run(self):
        key, preset = self.key, self.state['preset']
        ci = self.choice_index()
        ck = (key, ci, preset if key in ('dij', 'ast') else None)
        if ck not in self._runs:
            val = self.choices()[ci][1]
            self._runs[ck] = L.build(key, self.ctx, val, preset)
            if key in ('dp', 'greedy'): self._runs[ck]['name'] = self.choices()[ci][0]
        return self._runs[ck]

    def step(self):
        return max(0, min(self.state['step'].get(self.key, 0), self.run()['steps']-1))

    def set_step(self, i):
        self.state['step'][self.key] = max(0, min(i, self.run()['steps']-1))

    # -- input
    def on_key(self, key):
        s = self.state
        if key in ('w', 'up', 's', 'down'):
            s['algo'] = (s['algo']+(-1 if key in ('w', 'up') else 1)) % len(L.ALGOS); self.playing = False; return True
        if key in ('a', 'left'): self.playing = False; self.set_step(self.step()-1); return True
        if key in ('d', 'right'): self.playing = False; self.set_step(self.step()+1); return True
        if key in ('space', 'return', 'kp_enter'):
            if self.playing: self.playing = False
            else:
                if self.step() >= self.run()['steps']-1: self.set_step(0)
                self.playing = True; self.play_t0 = None; self.play_base = self.step()
                n = self.run()['steps']; self.rate = max(3.0, n/9.0)
            return True
        if key == 'r': self.playing = False; self.set_step(0); return True
        if key == 'home': self.playing = False; self.set_step(0); return True
        if key == 'end': self.playing = False; self.set_step(10**6); return True
        if key in ('q', 'e'): self.change_data(-1 if key == 'q' else 1); return True
        if key == 'p':
            s['preset'] = P.PRESETS[(P.PRESETS.index(s['preset'])+1) % len(P.PRESETS)]; self.set_step(0); return True
        if key in ('z', 'c'): return f'circuit:{-1 if key == "z" else 1}'
        if key == 'tab': return 'planner'
        return None

    def change_data(self, step):
        n = len(self.choices())
        if n <= 1: return
        i = (self.choice_index()+step) % n
        self.state['choice'][self.key] = self.choices()[i][1] if self.key in L.TARGET_KEYS else i
        self.playing = False; self.set_step(0)

    def on_click(self, x, y):
        for x0, y0, x1, y1, key in self.hits:
            if x0 <= x <= x1 and y0 <= y <= y1:
                if key.startswith('algo:'):
                    self.state['algo'] = int(key[5:]); self.playing = False; return True
                if key == 'bar':
                    n = self.run()['steps']; self.playing = False
                    self.set_step(round((x-x0)/max(1, x1-x0)*(n-1))); return True
        return None

    # -- drawing: left column
    def left_column(self, img):
        s = self.state; x = 6; self.hits = []
        for i, (key, label, group) in enumerate(L.ALGOS):
            y = self.top+i*19
            on = i == s['algo']
            colour = L.GROUP_COLOUR[group]
            p = plate(LIST_W, 22, colour, on).copy()
            H.put(p, H.pix(f'{i+1}', 'gold_l' if on else MUTED, bold=True), 12, 11, 'cl')
            H.put(p, H.pix(label, 'white' if on else 'cream', bold=on), 28, 11, 'cl')
            img.alpha_composite(p, (x-4, y-4))
            self.hits.append((x, y, x+LIST_W, y+14, f'algo:{i}'))

    def control_box(self, t):
        run = self.run(); step = self.step(); n = run['steps']
        bx = box(LIST_W, 68, 'STEP', 'purple', 'PLAYING' if self.playing else 'PAUSED')
        H.put(bx, H.big(f'{step+1}', 15, ('white', 'cream')), 10, 31, 'cl')
        text(bx, f'OF {n}', 10+H.big(f'{step+1}', 15).width+4, 34, 'cream', 'cl')
        d = ImageDraw.Draw(bx)
        d.rectangle([8, 44, LIST_W-9, 50], fill=ui.col('ink')); d.rectangle([9, 45, LIST_W-10, 49], fill=(36, 38, 80))
        fill = int((LIST_W-20)*(step+1)/n); d.rectangle([9, 45, 9+fill, 49], fill=ui.col(L.GROUP_COLOUR[L.ALGOS[self.state['algo']][2]]))
        choice = self.choices()[self.choice_index()][0]
        what = 'TARGET' if self.key in L.TARGET_KEYS else ('DATA' if choice else '')
        if self.key in ('dij', 'ast'): text(bx, f'{self.state["preset"].upper()} (P)', 8, 58, 'gold_l', 'cl')
        elif choice: text(bx, f'{what} {choice}', 8, 58, 'gold_l', 'cl')
        return bx

    # -- drawing: map stages
    def map_image(self, run, step, t):
        c = self.ctx; key = run['kind'] if run['kind'] in ('mst', 'back') else run['key']
        img = c.map.copy(); d = ImageDraw.Draw(img, 'RGBA')
        colour = LAYER_COLOUR[key]
        if run['kind'] == 'graph': self.draw_graph(d, img, run, step, t, colour)
        elif run['kind'] == 'mst': self.draw_mst(d, img, run, step, t)
        else: self.draw_back(d, img, run, step, t)
        return img

    def node_dot(self, d, v, fill, r=3, ring=None):
        x, y = self.ctx.pos[v]
        d.ellipse([x-r-1, y-r-1, x+r+1, y+r+1], fill=ui.col('ink')); d.ellipse([x-r, y-r, x+r, y+r], fill=ui.col(fill) if isinstance(fill, str) else fill)
        if ring: d.ellipse([x-r-3, y-r-3, x+r+3, y+r+3], outline=ui.col(ring)+(230,))

    def draw_graph(self, d, img, run, step, t, colour):
        c = self.ctx; st = L.graph_state(run, step)
        seg = lambda a, b: to_segments(c.lines([a, b]))
        for u, v in st['tree']:                                              # explored roads
            stroke(d, seg(u, v), ui.col('ink')+(220,), 4);
        for u, v in st['tree']:
            stroke(d, seg(u, v), ui.col(colour)+(255,), 2)
        for u, v in st['cycles']:
            stroke(d, dash_segments(to_segments([[c.pos[u], c.pos[v]]]), 2, 2), ui.col('red')+(255,), 1)
        if run['path'] and st['done']:                                       # the answer, drawn over everything
            segs = to_segments(c.lines(run['path']))
            stroke(d, segs, ui.col('ink')+(255,), 5); stroke(d, segs, ui.col('white')+(255,), 3); stroke(d, segs, ui.col(colour)+(255,), 1)
        for v in st['visited']: self.node_dot(d, v, ui.mix(colour, 'ink', .25), 2)
        for v in st['frontier']: self.node_dot(d, v, 'cream', 2, 'white')
        for v in st['new']: self.node_dot(d, v, colour, 3)
        if st['current'] is not None:
            self.node_dot(d, st['current'], 'white', 4, colour)
        a, b = run['a'], run['b']
        self.node_dot(d, a, 'green', 4)
        if run['key'] != 'dfs': self.node_dot(d, b, 'pink', 4)
        for v, label, col in ((a, 'START', 'green'),) + (() if run['key'] == 'dfs' else ((b, c.labels[b], 'pink'),)):
            x, y = c.pos[v]; tg = tag(label, col)
            img.alpha_composite(tg, (min(max(int(x)-tg.width//2, 0), MAP_W-tg.width), max(0, int(y)-14-tg.height//2)))

    def draw_mst(self, d, img, run, step, t):
        c = self.ctx; g = c.track
        accepted = [eid for eid, ok in run['trace'][:step+1] if ok]
        rejected = [eid for eid, ok in run['trace'][:step+1] if not ok]
        for eid in rejected: stroke(d, dash_segments(to_segments([c.roads[eid]]), 2, 3), ui.col('red')+(255,), 1)
        for eid in accepted: stroke(d, to_segments([c.roads[eid]]), ui.col('ink')+(230,), 4)
        for eid in accepted: stroke(d, to_segments([c.roads[eid]]), ui.col('lime')+(255,), 2)
        eid, ok = run['trace'][step]
        stroke(d, to_segments([c.roads[eid]]), ui.col('ink')+(255,), 5); stroke(d, to_segments([c.roads[eid]]), ui.col('white' if int(t*4) % 2 else 'gold')+(255,), 3)
        for v in g.vertices: self.node_dot(d, v, 'cream', 2)

    def draw_back(self, d, img, run, step, t):
        c = self.ctx; st = L.back_state(run, step)
        for v in run['cands']: self.node_dot(d, v, (90, 94, 150), 2)
        for v in st['rejected']:
            x, y = c.pos[v]
            for a, b in (((-3, -3), (3, 3)), ((-3, 3), (3, -3))):
                d.line([(x+a[0], y+a[1]), (x+b[0], y+b[1])], fill=ui.col('ink'), width=3); d.line([(x+a[0], y+a[1]), (x+b[0], y+b[1])], fill=ui.col('red'), width=1)
        for i, v in enumerate(st['chosen']):
            self.node_dot(d, v, 'gold', 5, 'white')
            H.put(img, H.alpha_text(str(i+1), 'ink'), int(c.pos[v][0])+1, int(c.pos[v][1])+1, 'c')
        if st['tried'] is not None:
            x, y = c.pos[st['tried']]
            d.ellipse([x-8, y-8, x+8, y+8], outline=ui.col('lime' if st['ok'] else 'red')+(255,), width=2)

    # -- drawing: table and list stages
    def stage_frame(self):
        return S.panel(MAP_W+6, MAP_H+6, 'purple')

    def stage_dp(self, run, step):
        img = Image.new('RGBA', (MAP_W, MAP_H), (10, 11, 32, 255)); d = ImageDraw.Draw(img)
        items, B = run['items'], run['budget']; table = run['table']['dp']; n = len(items)
        text(img, f'{run["name"]}: BUDGET {B}', 8, 10, 'gold_l', 'cl', True); text(img, 'DP[I][B]: BEST BENEFIT, FIRST I ITEMS, BUDGET B', 8, 21, MUTED, 'cl')
        cw = min(26, (MAP_W-70)//(B+1)); x0, y0 = 60, 36; rh = 18
        for b in range(B+1): text(img, str(b), x0+b*cw+cw//2, y0-9, MUTED, 'c')
        text(img, 'b', 8, y0-9, MUTED, 'cl');
        taken = set(run['table']['taken']) if step >= n else set()
        for i in range(n+1):
            y = y0+i*rh
            label = 'NO ITEMS' if i == 0 else f'{self.item_name(items[i-1][0])} {items[i-1][1]}/{items[i-1][2]}'
            shown = i <= step
            text(img, label, 8, y+rh//2, 'cream' if shown else MUTED, 'cl', i == step)
            for b in range(B+1):
                cx = x0+b*cw
                fill = (38, 40, 92) if shown else (20, 22, 52)
                if i == step and step < n+1: fill = (96, 72, 20)
                if (i, b) in taken: fill = ui.col('lime_d')
                d.rectangle([cx, y, cx+cw-2, y+rh-2], fill=ui.col('ink')); d.rectangle([cx+1, y+1, cx+cw-3, y+rh-3], fill=fill)
                if shown: text(img, str(table[i][b]), cx+cw//2, y+rh//2, 'lime' if (i, b) in taken else 'cream', 'c', i == step)
        text(img, 'GOLD ROW: FILLING NOW.  GREEN: TRACED BACK FROM THE LAST CELL', 8, y0+(n+1)*rh+8, MUTED, 'cl')
        gy = y0+(n+1)*rh+26
        self.compare_strip(img, run, gy, step >= n)
        return img

    def item_name(self, iid):
        return str(iid) if isinstance(iid, str) else self.ctx.labels.get(iid, str(iid))

    def compare_strip(self, img, run, y, reveal):
        dpv, gv = run['dp'], run['greedy']
        d = ImageDraw.Draw(img)
        rows = (('GREEDY', 'orange', gv), ('DP', 'lime', dpv))
        for i, (name, colour, r) in enumerate(rows):
            yy = y+i*30
            d.rectangle([8, yy, MAP_W-9, yy+24], fill=ui.col('ink')); d.rectangle([9, yy+1, MAP_W-10, yy+23], fill=(24, 26, 64))
            text(img, name, 16, yy+9, colour, 'cl', True)
            picks = ', '.join(self.item_name(x) for x in r['items']) or 'NOTHING'
            text(img, f'PICKS {picks}', 16, yy+18, 'cream', 'cl')
            if reveal or name == 'GREEDY':
                H.put(img, H.big(str(r['benefit']), 14, ('white', 'cream')), MAP_W-16, yy+12, 'cr')
        if reveal:
            gap = dpv['benefit']-gv['benefit']
            msg = f'GREEDY IS {gap} BELOW THE OPTIMUM' if gap > 0 else 'GREEDY MATCHES THE OPTIMUM HERE'
            text(img, msg, 8, y+66, 'pink_l' if gap > 0 else 'lime', 'cl', True)
            ex = run['exhaustive']
            if ex is not None: text(img, f'EXHAUSTIVE SEARCH: {ex}  {"= DP, CORRECT" if ex == dpv["benefit"] else "DIFFERS FROM DP"}', 8, y+78, 'lime' if ex == dpv['benefit'] else 'red', 'cl')

    def stage_greedy(self, run, step):
        img = Image.new('RGBA', (MAP_W, MAP_H), (10, 11, 32, 255)); d = ImageDraw.Draw(img)
        B = run['budget']; used = 0
        text(img, f'{run["name"]}: BUDGET {B}', 8, 10, 'gold_l', 'cl', True); text(img, 'BEST BENEFIT PER COST FIRST, NEVER GO BACK', 8, 21, MUTED, 'cl')
        for j, h in enumerate(('ITEM', 'COST', 'BENEFIT', 'RATIO', 'DECISION')):
            text(img, h, (8, 90, 140, 190, 240)[j], 28, MUTED, 'cl')
        for i, (iid, c, v, take) in enumerate(run['gtrace']):
            y = 42+i*15; shown = i <= step
            if shown and take: used += c
            d.rectangle([6, y-6, MAP_W-7, y+7], fill=(30, 32, 78) if i == step else (18, 20, 50))
            col = 'cream' if shown else MUTED
            text(img, self.item_name(iid), 8, y, col, 'cl', i == step); text(img, str(c), 90, y, col, 'cl'); text(img, str(v), 140, y, col, 'cl')
            text(img, f'{v/c:.1f}' if c else 'FREE', 190, y, col, 'cl')
            if shown: text(img, 'TAKEN' if take else 'SKIPPED, TOO BIG', 240, y, 'lime' if take else 'pink_l', 'cl', True)
        by = 42+len(run['gtrace'])*15+10
        text(img, f'BUDGET USED {used} OF {B}', 8, by, 'cream', 'cl')
        d.rectangle([8, by+8, MAP_W-9, by+16], fill=ui.col('ink')); d.rectangle([9, by+9, MAP_W-10, by+15], fill=(36, 38, 80))
        if B: d.rectangle([9, by+9, 9+int((MAP_W-20)*used/B), by+15], fill=ui.col('green'))
        if step >= len(run['gtrace'])-1:
            self.compare_strip(img, run, by+30, True)
        return img

    def stage_heap(self, run, step):
        img = Image.new('RGBA', (MAP_W, MAP_H), (10, 11, 32, 255)); d = ImageDraw.Draw(img)
        text(img, 'INSERTED IN THIS ORDER', 8, 10, 'gold_l', 'cl', True); text(img, 'COMES BACK IN THIS ORDER', 184, 10, 'gold_l', 'cl', True)
        info = {x[0]: x for x in run['inserted']}
        def row(eid, y, x0, w, status=None):
            eid, trig, pri, kind, target = info[eid]
            colour = {'block': 'red', 'shortcut_close': 'orange', 'oil': 'olive', 'speed': 'blue', 'station_off': 'teal', 'booster': 'lime'}[kind]
            d.rectangle([x0, y-6, x0+w, y+7], fill=ui.col('ink')); d.rectangle([x0+1, y-5, x0+w-1, y+6], fill=ui.mix(colour, 'ink', .5 if status != 'SKIPPED' else .85))
            text(img, f'#{eid}', x0+4, y, 'cream', 'cl')
            text(img, f'T{trig} P{pri}', x0+24, y, 'gold_l', 'cl')
            short = {'block': 'BLOCK', 'shortcut_close': 'SHORTCUT', 'oil': 'OIL', 'speed': 'SPEED', 'station_off': 'STATION', 'booster': 'NITRO'}[kind]
            if status == 'SKIPPED': text(img, f'{short} SKIPPED', x0+60, y, 'pink_l', 'cl', True)
            else: text(img, LABEL[kind].upper() if w > 165 else short, x0+60, y, 'cream', 'cl')
        for i, x in enumerate(run['inserted']): row(x[0], 28+i*16, 6, 168)
        y = 28
        for k in range(step+1):
            sd = run['steps_data'][k]
            text(img, f'CLOCK REACHES {sd["time"]}', 184, y, 'lime', 'cl', True); y += 13
            for eid, status in sd['order']:
                row(eid, y, 184, 160, status)
                y += 15
            y += 3
        text(img, 'SAME TIME: LOWER PRIORITY FIRST, THEN INSERTED FIRST', 8, MAP_H-24, MUTED, 'cl')
        text(img, 'CANCELLED ONES ARE SKIPPED WHEN THEY SURFACE (LAZY)' if run['cancelled'] else 'PRESS E: CANCEL THE ROAD BLOCK AT T12', 8, MAP_H-12, MUTED, 'cl')
        return img

    def stage_sort(self, run, step):
        img = Image.new('RGBA', (MAP_W, MAP_H), (10, 11, 32, 255)); d = ImageDraw.Draw(img)
        rows = {r['id']: r for r in run['rows']}
        key = run['key']
        head = {'merge': 'SPLIT IN HALVES, MERGE BACK IN ORDER', 'quick': 'PARTITION AROUND A PIVOT, RECURSE ON BOTH SIDES', 'hsort': 'TAKE THE BEST FROM THE HEAP, ONE AT A TIME'}[key]
        text(img, head, 8, 10, 'gold_l', 'cl', True)
        text(img, 'CHIP = RACER ID. RANK: PTS, WINS, POS SUM, LAP, THEN ID', 8, 21, MUTED, 'cl')
        log = run['log']; first = max(0, step-13)
        for i in range(first, step+1):
            s = log[i]; y = 36+(i-first)*16; cur = i == step
            d.rectangle([6, y-7, MAP_W-7, y+7], fill=(38, 34, 96) if cur else (16, 18, 46))
            if key == 'merge':
                ind = 8+s['depth']*8
                text(img, 'SPLIT' if s['kind'] == 'split' else 'MERGE', ind, y, 'cream' if s['kind'] == 'split' else 'lime', 'cl', True)
                x = ind+42
                for rid in s['left']: img.alpha_composite(chip(rid, 15, 11), (x, y-6)); x += 17
                text(img, '|' if s['kind'] == 'split' else '+', x+1, y, MUTED, 'cl'); x += 8
                for rid in s['right']: img.alpha_composite(chip(rid, 15, 11), (x, y-6)); x += 17
                if s['kind'] == 'merge':
                    text(img, '>', x+1, y, 'lime', 'cl', True); x += 9
                    for rid in s['out']: img.alpha_composite(chip(rid, 15, 11), (x, y-6)); x += 17
            elif key == 'quick':
                text(img, f'PIVOT #{s["pivot"]}  RANGE {s["lo"]}-{s["hi"]}', 8, y, 'gold_l', 'cl', True)
                x = 130
                for j, rid in enumerate(s['order']):
                    img.alpha_composite(chip(rid, 15, 11, dim=not (s['lo'] <= j <= s['hi'])), (x, y-6)); x += 17
            else:
                text(img, f'TAKE #{s["taken"]}  HEAP LEFT {s["left"]}', 8, y, 'gold_l', 'cl', True)
                x = 140
                for rid in s['out']: img.alpha_composite(chip(rid, 12, 11), (x, y-6)); x += 14
        if step >= len(log)-1:
            y = MAP_H-52
            d.rectangle([6, y-9, MAP_W-7, y+25], fill=ui.col('ink')); d.rectangle([7, y-8, MAP_W-8, y+24], fill=(14, 40, 30))
            text(img, 'FINAL RANKING' + ('   ALL THREE SORTS AGREE' if run['agree'] else '   SORTS DISAGREE'), 12, y, 'lime' if run['agree'] else 'red', 'cl', True)
            x = 12
            for rid in run['order']: img.alpha_composite(chip(rid, 22, 13), (x, y+8)); x += 25
            text(img, 'IDS 3 AND 4, AND 1 AND 9, TIE ON EVERYTHING: LOWER ID FIRST', 12, y+30, MUTED, 'cl')
        return img

    # -- right panel
    def right_panel(self, run, step):
        w = self.right_w; key = self.key
        img = box(w, MAP_H+6, 'COUNTERS', 'purple')
        y = 25
        def line(label, value, colour='cream'):
            nonlocal y
            text(img, label, 8, y, MUTED, 'cl'); text(img, str(value), w-8, y, colour, 'cr', True); y += 11
        def note(s, colour='cream', gap=3):
            nonlocal y
            for ln in wrap(s, (w-14)//6): text(img, ln, 8, y, colour, 'cl'); y += 10
            y += gap
        note(BLURB[key], 'gold_l', 4)
        if run['kind'] == 'graph':
            st = L.graph_state(run, step); m = st['m']
            if key in ('bfs', 'dfs'):
                line('VISITED', m.get('visited', 0), 'lime'); line('EDGES LOOKED AT', m.get('examined_edges', 0))
            else:
                line('EXPANDED', m.get('expanded', 0), 'lime'); line('RELAXED', m.get('relaxed', 0)); line('HEAP PUSHES', m.get('heap_pushes', 0)); line('HEAP POPS', m.get('heap_pops', 0))
            line('WAITING' if key != 'dfs' else 'STACK DEPTH', len(st['frontier']))
            note(f'{"STACK" if key == "dfs" else ("QUEUE" if key == "bfs" else "OPEN SET")}: '+', '.join(self.ctx.labels.get(v, str(v)) for v in st['frontier'][:6])+(' ...' if len(st['frontier']) > 6 else ''), MUTED, 5)
            note(L.step_text(run, st, self.ctx.labels), 'cream', 5)
            if st['done']:
                if key == 'dfs':
                    r = run['result']; note(f'DONE. CYCLE {"YES" if r["cycle"] else "NO"}, {len(r["components"])} COMPONENT(S), DEAD ENDS {len(dead_ends(self.ctx.track))}', 'lime')
                elif run['path']:
                    info = P.describe(self.ctx.track, run['path'], run['preset'])
                    note(f'DONE. {info["roads"]} ROADS, COST {info["cost"]:.3f}', 'lime')
                else: note('DONE. NO ROUTE EXISTS', 'red')
        elif run['kind'] in ('dp', 'greedy'):
            line('ITEMS', len(run['items'])); line('BUDGET', run['budget']); line('DP STATES', run['dp']['states'], 'lime')
            line('DP BENEFIT', run['dp']['benefit'], 'lime'); line('GREEDY BENEFIT', run['greedy']['benefit'], 'orange')
            note('DP TIME O(mB), SPACE O(mB) WITH TRACEBACK. GREEDY IS O(m LOG m) BUT CAN BE WRONG.', MUTED)
        elif run['kind'] == 'mst':
            acc = sum(1 for _, ok in run['trace'][:step+1] if ok)
            line('EDGES TRIED', step+1); line('ACCEPTED', acc, 'lime'); line('REJECTED', step+1-acc, 'pink_l'); line('NEEDED', len(self.ctx.track.vertices)-1)
            note('A ROAD IS REJECTED IF IT WOULD CLOSE A LOOP (UNION-FIND).', MUTED, 4)
            note(f'TOTAL LENGTH {run["total"]:.0f}' if step >= run['steps']-1 else 'KRUSKAL: SORTED BY LENGTH, O(E LOG E)', 'lime' if step >= run['steps']-1 else MUTED)
        elif run['kind'] == 'back':
            st = L.back_state(run, step)
            line('STATES TRIED', st['n']); line('CHOSEN', len(st['chosen']), 'lime'); line('PRUNED SPOTS', len(st['rejected']), 'pink_l'); line('BACKED UP', st['backs']); line('NEEDED', run['k'])
            note(f'RULE: STATIONS AT LEAST {run["min_d"]} UNITS APART. A FAILED CHECK PRUNES THAT BRANCH.', MUTED, 4)
            if st['final']: note('PLACED.' if run['valid'] else 'NO VALID PLACEMENT FOUND.', 'lime' if run['valid'] else 'red')
        elif run['kind'] == 'heap':
            sd = run['steps_data'][step]
            line('HEAP OPERATIONS', sd['ops'], 'lime'); line('LEFT IN HEAP', sd['size']); line('FIRED THIS TICK', sum(1 for _, s in sd['order'] if s == 'FIRED'))
            line('SKIPPED', sum(1 for _, s in sd['order'] if s == 'SKIPPED'), 'pink_l')
            note('INSERT AND REMOVE ARE O(LOG n), PEEK IS O(1). THE RACE USES THIS SAME QUEUE FOR ROAD BLOCKS, OIL AND STATIONS.', MUTED)
        else:
            cnt = L.sort_counts()
            note('COMPARISONS AT THE CHAMPIONSHIP COMPARATOR', 'gold_l', 2)
            for n in (10, 200):
                text(img, f'n = {n}', 8, y, 'cream', 'cl', True); y += 11
                for nm, lab in (('merge', 'MERGE'), ('quick', 'QUICK'), ('hsort', 'HEAP')):
                    line(f'  {lab}', cnt[n][nm], 'lime' if nm == key else 'cream')
                line('  TOP 3 (HEAP)', cnt[n]['topk3'], 'gold_l')
            note('TOP K READS ONLY WHAT IT NEEDS: O(n LOG k).', MUTED)
        return img

    # -- compose
    def render(self, t, selected=0):
        run = self.run()
        if self.playing:
            if self.play_t0 is None: self.play_t0 = t
            i = self.play_base+int((t-self.play_t0)*self.rate)
            self.set_step(i)
            if i >= run['steps']-1: self.playing = False
        step = self.step()
        img = self.chrome()
        self.left_column(img)
        img.alpha_composite(self.control_box(t), (6, self.top+232))
        self.hits.append((6+8, self.top+232+45, 6+LIST_W-8, self.top+232+49, 'bar'))
        kind = run['kind']
        key = (self.key, self.choice_index(), self.state['preset'], step)
        if kind in ('graph', 'mst', 'back'):
            stage = self.map_image(run, step, t)
        else:
            stage = {'dp': self.stage_dp, 'greedy': self.stage_greedy, 'heap': self.stage_heap, 'sort': self.stage_sort}[kind if kind != 'sort' else 'sort'](run, step)
        img.alpha_composite(self.stage_frame(), (self.stage_x-3, self.top-3))
        img.alpha_composite(stage, (self.stage_x, self.top))
        img.alpha_composite(self.right_panel(run, step), (self.right_x, self.top-3))
        self.draw_buttons(img, selected)
        return img
