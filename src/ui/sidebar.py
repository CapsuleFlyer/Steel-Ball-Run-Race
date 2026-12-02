"""The race sidebar: header, four rider cards, event banners, progress strip and buttons, plus the algorithm drawer.

Two layers.  The top half is plain Python (RaceTracker, card_rows, progress_marks, drawer_lines): it reads a Race and
works out what to show, so it can be tested without a window.  Sidebar, below, is the Tk canvas that draws it.
Pieces come from hud_art (one art pixel = n screen pixels, whole numbers only).
"""
from __future__ import annotations
import math
from PIL import Image
from src.engine.race import LOW_FUEL, TIME_LIMIT
from src.ui import hud_art as H

OVERTAKE_SHOW = 2.5        # seconds the OVERTAKE tag stays on a card
FLASH_TIME = 0.45          # seconds a card flashes white after it gains a place
SETTLE = 0.45              # a new running order must hold this long before the cards move (stops flicker at junctions)
EVENT_SHOW = 7.0           # seconds an event banner stays up
SLIDE_SPEED = 11.0         # card slide: fraction of the remaining distance covered per second (about 0.3 s to arrive)
OPENING = 3.0              # no overtake tags this early: the riders are still leaving the start


# ---------------------------------------------------------------- what to show (no Tk)
def fmt_gap(seconds):
    return f'+{seconds:.1f}S'


class RaceTracker:
    """UI-side memory of one race: when each rider reached each checkpoint (for exact gaps) and the running order
    the cards show (with the overtake tags and flashes that go with a change)."""
    def __init__(self, race):
        self.splits = {r.id: {} for r in race.racers}
        self.shown = [r.id for r in race.standings()]
        self.candidate = None; self.candidate_since = 0.0
        self.tag = {}; self.flash = {}                    # rider id -> (until race time, text)
        self.changed = True                               # True when the order just changed
        self.update(race)

    def update(self, race):
        now = race.clock; self.changed = False
        for r in race.racers:
            self.splits[r.id].setdefault((r.lap, r.next_cp, r.finished), now)
        order = [r.id for r in race.standings()]
        if order == self.shown:
            self.candidate = None
        elif order == self.candidate:
            if now-self.candidate_since >= SETTLE:
                before = {rid: i for i, rid in enumerate(self.shown)}
                for i, rid in enumerate(order):
                    racer = race.racers[rid]
                    if i < before[rid] and now > OPENING and not racer.done:
                        self.tag[rid] = (now+OVERTAKE_SHOW, 'YOU OVERTAKE' if racer.human else 'OVERTAKE')
                        self.flash[rid] = now+FLASH_TIME
                self.shown = order; self.candidate = None; self.changed = True
        else:
            self.candidate, self.candidate_since = order, now
        return self.shown

    def gap(self, race, rid):
        """Seconds behind the leader at the last checkpoint this rider reached, or None for the leader / before any data."""
        leader = self.shown[0]
        if rid == leader: return None
        r = race.racers[rid]
        key = (r.lap, r.next_cp, r.finished)
        mine, theirs = self.splits[rid].get(key), self.splits[leader].get(key)
        if mine is None or theirs is None: return None
        return max(0.0, mine-theirs)

    def tag_for(self, rid, now):
        t = self.tag.get(rid)
        return t[1] if t and now < t[0] else ''

    def flashing(self, rid, now):
        return now < self.flash.get(rid, 0.0)


def status_word(race, r):
    if r.finished: return 'FINISHED'
    if r.dnf: return 'OUT OF FUEL' if r.status == 'Out of fuel' else 'DNF'
    if r.nitro_left > 0: return 'BOOSTING!'
    if r.stop_left > 0: return 'REFUELLING'
    if r.fuel < LOW_FUEL: return 'LOW FUEL'
    if r.strategy == 'distance' and r.nitro > 0 and r.lap < race.laps-1: return 'SAVING NITRO'
    return ''


def card_rows(race, tracker, now, clock):
    """One dict per rider, in the order the cards are shown.  now = wall-clock seconds (for blinking), clock = race time."""
    cps = len(race.checkpoints)
    rows = []
    for rank, rid in enumerate(tracker.shown, 1):
        r = race.racers[rid]
        gap = tracker.gap(race, rid)
        rows.append(dict(rid=rid, rank=rank, status=status_word(race, r), tag=tracker.tag_for(rid, clock),
                         gap=fmt_gap(gap) if gap is not None and gap >= 0.05 and not r.finished else '',
                         fuel=int(max(0.0, r.fuel)), nitro=r.nitro,
                         cooldown=math.ceil(r.nitro_cooldown) if r.nitro_cooldown > 0 and r.nitro_left <= 0 else 0,
                         cp=min(max(0, r.next_cp-1), cps) if not r.finished else cps, cps=cps, you=r.human,
                         boosting=r.nitro_left > 0, flame=int(now*10) % 3, flash=tracker.flashing(rid, clock),
                         blink=int(now*4) % 2 == 1))
    return rows


def rider_fraction(race, r):
    """How far along the race a rider is, 0..1, smoothly: whole checkpoint legs plus the straight-line share of the
    current leg.  Only used to place the icons on the progress strip."""
    if r.finished: return 1.0
    legs = race._legs(); per = len(legs)
    leg = min(r.next_cp-1, per-1)
    a, b = race.g.vertices[legs[leg][0]], race.g.vertices[legs[leg][1]]
    if r.target is None:
        p = race.g.vertices[r.vertex]; x, y = p.x, p.y
    else:
        u, v = race.g.vertices[r.vertex], race.g.vertices[r.target]
        x, y = u.x+(v.x-u.x)*r.progress, u.y+(v.y-u.y)*r.progress
    whole = math.hypot(b.x-a.x, b.y-a.y) or 1.0
    part = max(0.0, min(0.97, 1.0-math.hypot(b.x-x, b.y-y)/whole))
    return min(1.0, (r.lap*per+leg+part)/(race.laps*per))


def progress_marks(race, tracker):
    marks = []
    for rid in tracker.shown:
        gap = tracker.gap(race, rid)
        marks.append((rid, round(rider_fraction(race, race.racers[rid]), 3), fmt_gap(gap) if gap is not None and gap >= 0.05 else ''))
    return tuple(marks)


END_TITLES = {'ROAD REOPENED', 'SHORTCUT OPEN', 'OIL CLEARED', 'LIMIT LIFTED', 'STATION OPEN', 'BOOSTER GONE'}


def event_where(track, kind, where):
    """A friendly place for an event instead of an internal road number: NEAR CP 4, NEAR STATION or nothing."""
    if kind in ('fuel', 'nitro'): return ''
    try: eid = int(where.split()[-1])
    except (ValueError, IndexError): return ''
    e = track.edges.get(eid)
    if e is None: return ''
    ends = [track.vertices[e.u], track.vertices[e.v]]
    for v in ends:
        if v.checkpoint_order: return f'NEAR CP {v.checkpoint_order}'
    if any(v.type == 'FuelStation' for v in ends): return 'NEAR STATION'
    return ''


def _events_page(race):
    heap = race.events.queue.heap
    lines = [(f'CLOCK {race.clock:.1f}S OF {TIME_LIMIT:.0f}S LIMIT', 'cream'), ('-', ''),
             (f'EVENT HEAP (MIN HEAP) {len(heap)} PENDING', 'gold_l')]
    if heap:
        t, pr, _, ev = heap[0]
        lines.append((f'NEXT DUE {t:.1f}S {ev["type"].upper()} ON {ev["target"]}, {race.events.queue.operations} HEAP OPS', 'cream'))
    active = list(race.events.active.values())
    lines.append((f'ACTIVE EFFECTS {len(active)}: ' + (', '.join(f'{k} {t}' for k, t in active) or 'NONE'), 'cream'))
    for note in race.events.log[-2:]:
        lines.append((note, 'lime'))
    return lines


def _routes_page(race, you, leg):
    from src.engine import planner
    leg = leg or planner.live_leg(race, you)
    lines = [(f'YOUR NEXT LEG: NODE {leg["a"]} TO NODE {leg["b"]}', 'gold_l'), (f'OBJECTIVE {leg["preset"].upper()}', 'cream')]
    info = leg['dijkstra']['info']
    if not info:
        lines.append(('NO OPEN ROAD TO THE NEXT CHECKPOINT', 'red'))
    else:
        m, am = leg['dijkstra']['metrics'], leg['astar']['metrics']
        lines += [(f'DIJKSTRA {info["roads"]} ROADS, {info["distance"]:.0f} DIST, {info["time"]:.0f}S, FUEL {info["fuel"]:.1f}', 'cream'),
                  (f'EXPANDED {m.expanded} RELAXED {m.relaxed} POPS {m.heap_pops}', 'cream'),
                  (f'A* EXPANDED {am.expanded} RELAXED {am.relaxed}, ' + ('SAME COST' if leg['same_cost'] else 'DIFFERENT COST'), 'lime')]
    lines += [('-', ''), ('SAME LEG BY OBJECTIVE', 'gold_l')]
    for p, i, differs in leg['presets']:
        if i: lines.append((f'{p.upper()}: {i["roads"]} ROADS, {i["time"]:.0f}S, FUEL {i["fuel"]:.1f}' + (' *' if differs else ''), 'cream'))
    lines += [('-', ''), ('OPPONENT ROUTES (DIJKSTRA)', 'gold_l')]
    for r in race.racers[1:]:
        lines.append((f'{r.name} {r.strategy}: {len(race.route_of(r))} NODES', 'cream'))
    return lines


def _plans_page(race, fuel_plan, you):
    return [(f'NEXT CHECKPOINT {min(you.next_cp, len(race.checkpoints))}/{len(race.checkpoints)} IS GRAPH NODE {race.goal(you)}', 'cream'), ('-', ''),
            ('REFUEL PLAN (DP)', 'gold_l'),
            (f'{fuel_plan["status"].upper()}, STOPS {fuel_plan["stops"] or "NONE"}', 'cream'), ('-', ''),
            (f'NITRO PICKUPS, BUDGET {race.pickup_budget}', 'gold_l'),
            (f'DP TAKES {race.dp_plan["items"]} FOR {race.dp_plan["benefit"]}', 'lime'),
            (f'GREEDY TAKES {race.greedy_plan["items"]} FOR {race.greedy_plan["benefit"]}', 'cream'),
            (f'DP STATES {race.dp_plan["states"]}', 'cream')]


def drawer_lines(race, fuel_plan, you, tab=None, leg=None):
    """What the algorithms are doing right now, for the ALGORITHM DATA drawer.  tab 0 events, 1 routes, 2 plans; None = all three."""
    pages = (_events_page(race), _routes_page(race, you, leg), _plans_page(race, fuel_plan, you))
    if tab is not None: return tuple(pages[tab])
    out = []
    for p in pages: out += p + [('-', '')]
    return tuple(out)


# ---------------------------------------------------------------- Tk view
def pick_scale(screen_w, screen_h, side_w):
    """Whole-number pixel size for the sidebar and the logical size it gives: about 360 art rows tall, at least 190 wide."""
    n = max(1, min(round(screen_h/360), screen_h//H_NEEDED))
    while n > 1 and side_w//n < 190: n -= 1
    return n, side_w//n, screen_h//n


H_NEEDED = 348


class Sidebar:
    """Draws the sidebar on a Tk canvas.  refresh() rebuilds the pictures (a few times a second); tick() only slides cards."""
    MARGIN = 4

    def __init__(self, canvas, side_w, screen_h, screen_w, name, stage, stages, seed, note, on_button):
        from PIL import ImageTk
        self.ImageTk = ImageTk
        self.c = canvas; self.on_button = on_button
        self.n, self.lw, self.lh = pick_scale(screen_w, screen_h, side_w)
        self.args = (name, stage, stages, seed, note)
        self.photos = {}; self.keys = {}; self.refs = {}; self.items = {}; self.y = {}; self.target = {}
        self.events = []; self.drawer_open = False; self.drawer_tab = 0; self.leg_key = None; self.leg = None; self.hover = None; self.last = None
        m, lw, lh = self.MARGIN, self.lw, self.lh
        self.card_w = lw-2*m
        self.header_y = m
        self.cards_top = m+34
        spare = lh-H_NEEDED
        self.card_gap = 2+max(0, min(4, spare//8))
        self.events_top = self.cards_top+4*(H.CARD_H+self.card_gap)+2
        self.strip_y = lh-m-H.BUTTON_H-4-H.STRIP_H
        self.button_y = lh-m-H.BUTTON_H
        self.labels = (('ALGORITHM DATA', 'purple', 'algorithm'), ('ROUTE PLAN', 'blue', 'route'), ('MENU', 'pink', 'menu'))
        self.widths = H.button_widths([l[0] for l in self.labels], self.card_w, 3)
        self.hits = []
        x = m
        for (label, colour, key), w in zip(self.labels, self.widths):
            self.hits.append((x, self.button_y, x+w, self.button_y+H.BUTTON_H, key)); x += w+3
        self.draw_header()
        self.draw_buttons()

    # -- helpers
    def photo(self, name, img):
        """Set a canvas item's picture to img (scaled), only when it changed."""
        key = id(img)
        if self.keys.get(name) == key and name in self.items: return self.items[name]
        big = img.resize((img.width*self.n, img.height*self.n), Image.NEAREST)
        self.photos[name] = self.ImageTk.PhotoImage(big); self.keys[name] = key
        self.refs[name] = img                           # keeps id(img) unique while it is on screen
        if name in self.items: self.c.itemconfigure(self.items[name], image=self.photos[name])
        return self.items.get(name)

    def put(self, name, img, x, y, tags=None):
        item = self.photo(name, img)
        if item is None:
            self.items[name] = self.c.create_image(round(x*self.n), round(y*self.n), image=self.photos[name], anchor='nw', tags=tags or ())
        else:
            self.c.coords(item, round(x*self.n), round(y*self.n))
        return self.items[name]

    def draw_header(self):
        name, stage, stages, seed, note = self.args
        self.put('header', H.header(self.card_w, name, stage, stages, seed, note), self.MARGIN, self.header_y)

    def draw_buttons(self):
        for i, ((label, colour, key), (x0, y0, x1, y1, _)) in enumerate(zip(self.labels, self.hits)):
            on = self.hover == key or (key == 'algorithm' and self.drawer_open)
            self.put(f'btn{i}', H.button(label, colour, x1-x0, H.BUTTON_H, on), x0, y0)

    # -- updates
    def refresh(self, race, tracker, clock, now, fuel_plan, events):
        """Rebuild everything that can have changed.  events = [(race time, kind, title, detail, ended)], newest last."""
        rows = card_rows(race, tracker, now, clock)
        for slot, row in enumerate(rows):
            rid = row['rid']; name = f'card{rid}'
            img = H.rider_card(self.card_w, H.CARD_H, row['rid'], row['rank'], row['status'], row['tag'], row['gap'], row['fuel'], row['nitro'],
                               row['cooldown'], row['cp'], row['cps'], row['you'], row['boosting'], row['flame'], row['flash'], row['blink'])
            ty = self.cards_top+slot*(H.CARD_H+self.card_gap)
            self.target[rid] = ty
            self.y.setdefault(rid, ty)
            self.put(name, img, self.MARGIN, self.y[rid], tags='card')
            if row['flash']: self.c.tag_raise(self.items[name])
        # event banners: newest on top, two at most, gone after a few seconds
        shown = [e for e in events if clock-e[0] < EVENT_SHOW][-2:][::-1]
        for i in range(2):
            name = f'event{i}'; y = self.events_top+i*(H.EVENT_H+2)
            if i < len(shown):
                _, kind, title, detail, ended = shown[i]
                self.put(name, H.event_banner(self.card_w, kind, title, detail, ended), self.MARGIN, y)
                self.c.itemconfigure(self.items[name], state='normal')
            elif name in self.items:
                self.c.itemconfigure(self.items[name], state='hidden')
        self.put('strip', H.progress_strip(self.card_w, progress_marks(race, tracker)), self.MARGIN, self.strip_y)
        if self.drawer_open:
            top = self.cards_top
            h = self.strip_y-4-top
            self.drawer_box = (top, h)
            self.put('drawer', H.drawer(self.card_w, h, drawer_lines(race, fuel_plan, race.racers[0], self.drawer_tab, self.live_leg(race)), self.drawer_tab), self.MARGIN, top)
            self.c.itemconfigure(self.items['drawer'], state='normal'); self.c.tag_raise(self.items['drawer'])
        elif 'drawer' in self.items:
            self.c.itemconfigure(self.items['drawer'], state='hidden')
        self.draw_buttons()

    def tick(self, dt):
        """Slide the cards towards their slots (about 0.3 s)."""
        k = min(1.0, dt*SLIDE_SPEED)
        for rid, ty in self.target.items():
            y = self.y[rid]
            if abs(ty-y) > 0.3:
                y += (ty-y)*k
            else:
                y = ty
            if y != self.y[rid]:
                self.y[rid] = y
                item = self.items.get(f'card{rid}')
                if item is not None:
                    self.c.coords(item, round(self.MARGIN*self.n), round(round(y)*self.n))

    def live_leg(self, race):
        """The ROUTES tab's data, replanned only when the advisor's state changes (not every frame)."""
        from src.engine import advisor, planner
        if self.drawer_tab != 1: return None
        key = advisor.state_key(race, race.racers[0])
        if key != self.leg_key: self.leg_key = key; self.leg = planner.live_leg(race, race.racers[0])
        return self.leg

    def set_tab(self, i):
        self.drawer_tab = i % 3

    def toggle_drawer(self):
        self.drawer_open = not self.drawer_open
        if not self.drawer_open and 'drawer' in self.items: self.c.itemconfigure(self.items['drawer'], state='hidden')
        self.draw_buttons()
        return self.drawer_open

    # -- mouse
    def button_at(self, px, py):
        x, y = px/self.n, py/self.n
        return next((k for x0, y0, x1, y1, k in self.hits if x0 <= x <= x1 and y0 <= y <= y1), None)

    def move(self, px, py):
        key = self.button_at(px, py)
        if key != self.hover:
            self.hover = key; self.draw_buttons()
            self.c.configure(cursor='hand2' if key else '')

    def click(self, px, py):
        if self.drawer_open and getattr(self, 'drawer_box', None):
            x, y = px/self.n-self.MARGIN, py/self.n-self.drawer_box[0]
            for i, (x0, y0, x1, y1) in enumerate(H.drawer_tab_boxes(self.card_w)):
                if x0 <= x <= x1 and y0 <= y <= y1: self.set_tab(i); return
        key = self.button_at(px, py)
        if key: self.on_button(key)
