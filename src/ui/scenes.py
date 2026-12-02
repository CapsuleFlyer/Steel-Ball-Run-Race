"""Full-screen pages for the championship flow.  Each Scene draws one page at LOGICAL resolution (about 640 x 360 art
pixels; the Tk side scales it by a whole number) and, for animated pages, takes the time in seconds.  No Tkinter here,
so every page can be rendered and tested without a window.

Look: only the game's own pieces (see hud_art): slanted plates, Bitter Black Italic in 1-bit mode for big text and the
5x7 bitmap font for small text, halftone backdrop, rider colours.  No gradients, no emoji, no middle dots.
"""
from __future__ import annotations
import math, random
from functools import lru_cache
from PIL import Image, ImageChops, ImageDraw
from src.engine.stats import ordinal
from src.ui import hud_art as H, portraits, sprites, ui_theme as ui

NAMES = H.NAMES
CONFETTI = ('gold', 'pink', 'teal', 'lime', 'white', 'orange')


def ease_out(x):
    x = max(0.0, min(1.0, x)); return 1-(1-x)**3


def ease_back(x):
    x = max(0.0, min(1.0, x)); c = 1.70158; return 1+(c+1)*(x-1)**3+c*(x-1)**2


def display_name(rid, name=None):
    return 'YOU' if rid == 0 else (name or NAMES[rid]).upper()


# ---------------------------------------------------------------- shared pieces
@lru_cache(maxsize=8)
def backdrop(lw, lh):
    """The game's poster backdrop (indigo, sunburst, argyle, halftone) at logical size."""
    return ui.make_background(lw, lh).resize((lw, lh), Image.NEAREST)


@lru_cache(maxsize=8)
def dim_backdrop(lw, lh, amount=165):
    img = backdrop(lw, lh).copy()
    img.alpha_composite(Image.new('RGBA', (lw, lh), (6, 6, 26, amount)))
    return img


def title(text, px=26, fill=('white', 'gold_l'), extrude=('pink_d', 2)):
    return ui.lt(text.upper(), px, 'bitter_i', fill, 'ink', 1, extrude=extrude, spacing=1, hi=True)


@lru_cache(maxsize=256)
def big_button(label, colour, w, h=26, selected=False):
    c, cd = colour, colour+'_d'
    img, m = H.slant(w, h, c if selected else ui.mix(c, 'ink', .25), cd, border='white' if selected else 'ink', bw=2 if selected else 1,
                     k=5, glow='pink_l' if selected else None, pad=4)
    H.dots(img, m, w*0.72, 80 if selected else 45)
    t = H.big(label, 13, ('white', 'cream') if selected else ('cream', 'gold_l'), extrude=(cd, 1) if selected else None)
    H.put(img, t, w//2, h//2, 'c')
    return img


def star(size=9, colour='gold'):
    return ui.licon('star', size, colour, 'ink', 1)


class Scene:
    """Base: a page with a row of buttons.  render(t, selected) -> RGBA of (lw, lh)."""
    def __init__(self, lw, lh):
        self.lw, self.lh = lw, lh
        self.buttons = []                    # dicts: key, label, colour, x, y, w, h
        self.default = None                  # button selected first (None = the last one, the main action)

    def add_buttons(self, specs, y=None, right=None, h=26, gap=6, min_w=60):
        """specs = ((key, label, colour), ...), laid out right to left ending at `right`."""
        y = self.lh-h-12 if y is None else y
        x = (self.lw-14 if right is None else right)
        placed = []
        for key, label, colour in reversed(specs):
            w = max(min_w, H.big(label, 13).width+30)
            x -= w; placed.append(dict(key=key, label=label, colour=colour, x=x, y=y, w=w, h=h)); x -= gap
        self.buttons = list(reversed(placed))

    def draw_buttons(self, img, selected):
        for i, b in enumerate(self.buttons):
            img.alpha_composite(big_button(b['label'], b['colour'], b['w'], b['h'], i == selected), (b['x'], b['y']))

    def button_at(self, x, y):
        return next((i for i, b in enumerate(self.buttons) if b['x'] <= x <= b['x']+b['w'] and b['y'] <= y <= b['y']+b['h']), None)

    def animating(self, t):
        return False

    def done_at(self):
        return 0.0


@lru_cache(maxsize=32)
def spotlight(sprite, w, h, colour):
    """Slanted frame with speed lines in the rider's colour and a close-up of their eyes, in blocky art pixels."""
    rng = random.Random(len(sprite)*7+w)
    skew = int(h*0.45)
    img = Image.new('RGBA', (w, h), ui.col(colour)+(255,)); d = ImageDraw.Draw(img)
    cx, cy = w/2, h/2
    for i in range(46):
        a = rng.uniform(0, math.tau); sp = rng.uniform(0.01, 0.05)
        d.polygon([(cx+math.cos(a)*30, cy+math.sin(a)*20), (cx+math.cos(a-sp)*w, cy+math.sin(a-sp)*w),
                   (cx+math.cos(a+sp)*w, cy+math.sin(a+sp)*w)], fill=ui.mix(colour, 'white', .55) if i % 2 else ui.mix(colour, 'ink', .3))
    art = portraits.art(sprite)
    eyes = portraits.cutin.RIDERS[sprite]['eyes']
    ex, ey = (eyes[0][0]+eyes[1][0])/2*art.width, eyes[0][1]*art.height
    k = max(2, h//16)
    box = (int(ex-w/k/2), int(ey-h/k/2), int(ex+w/k/2)+1, int(ey+h/k/2)+1)
    crop = Image.new('RGBA', (box[2]-box[0], box[3]-box[1]), (0, 0, 0, 0)); crop.paste(art, (-box[0], -box[1]))
    crop = crop.resize((crop.width*k, crop.height*k), Image.NEAREST)
    al = crop.getchannel('A'); layer = Image.new('RGBA', crop.size, (0, 0, 0, 0))
    layer.alpha_composite(ui.tint(ui.dilate(al, 1), 'ink')); layer.alpha_composite(crop)
    img.alpha_composite(layer, ((w-crop.width)//2, (h-crop.height)//2))
    pts = [(skew, 0), (w-1, 0), (w-1-skew, h-1), (0, h-1)]
    pad = 8                                                      # room for the outline and shadow (offset() wraps at the edge)
    size = (w+2*pad, h+2*pad)
    out = Image.new('RGBA', size, (0, 0, 0, 0))
    shifted = [(x+pad, y+pad) for x, y in pts]
    big_mask = ui.poly_mask(size, shifted)
    out.alpha_composite(ui.tint(ImageChops.offset(ui.dilate(big_mask, 3), 2, 2), (4, 4, 16), 170))
    out.alpha_composite(ui.tint(ui.dilate(big_mask, 3), 'ink')); out.alpha_composite(ui.tint(ui.dilate(big_mask, 2), 'white'))
    out.alpha_composite(ui.tint(big_mask, 'ink'))
    inner = Image.new('RGBA', size, (0, 0, 0, 0)); inner.paste(img, (pad, pad)); inner.putalpha(ImageChops.multiply(inner.getchannel('A'), big_mask))
    out.alpha_composite(inner)
    return out


def rider_sprite(sprite, t, anim='idle', facing='right', scale=1):
    """One animation frame with a navy outline, cropped.  Stray faint pixels in the sheet are ignored."""
    frames = sprites.load_cached(sprite)[(anim, facing)]
    f = frames[int(t*sprites.FPS[anim]) % len(frames)]
    al = f.getchannel('A').point(lambda v: 255 if v > 20 else 0)
    f = f.copy(); f.putalpha(al)
    pad = 3
    canvas = Image.new('RGBA', (f.width+2*pad, f.height+2*pad), (0, 0, 0, 0)); canvas.paste(f, (pad, pad))
    mask = canvas.getchannel('A')
    out = Image.new('RGBA', canvas.size, (0, 0, 0, 0)); out.alpha_composite(ui.tint(ui.dilate(mask, 1), 'navy')); out.alpha_composite(canvas)
    out = out.crop(out.getbbox() or (0, 0, 1, 1))
    return out if scale == 1 else out.resize((out.width*scale, out.height*scale), Image.NEAREST)


def plate_row(w, h, rid, selected=False, you=False, bw=1, flash=False):
    """A rider-coloured slanted plate (the body of result rows and standings rows)."""
    top = ui.mix(H.RIDER_MID[rid], 'white', .25 if flash else 0); bot = H.RIDER_DARK[rid]
    return H.slant(w, h, top, bot, border='white' if you or selected else 'ink', bw=2 if (you or selected) else bw, k=5, pad=3)


def arrow_between(img, x, y, colour='gold_l'):
    d = ImageDraw.Draw(img)
    d.polygon([(x, y-3), (x+4, y), (x, y+3)], fill=ui.col(colour))


# ---------------------------------------------------------------- results (B1 to B4, B8)
class ResultsScene(Scene):
    """FINISH banner slams in, winner spotlight, result cards arrive from last place to first, points count up.
    rows: dicts with id, name, pos, time, finished, dnf, pts, before, after (from Championship.award or Race.standings).
    show_points False for a quick race."""
    BANNER = 0.35; WINNER = 0.95; CARDS = 1.6; STEP = 0.5; COUNT = 0.9

    def __init__(self, lw, lh, rows, stage_text, map_img, primary, show_points=True, dnf_note=''):
        super().__init__(lw, lh)
        self.rows, self.stage_text, self.show_points = rows, stage_text, show_points
        self.map = map_img
        self.winner = next((r for r in rows if r['pos'] == 1 and r['finished']), rows[0])
        self.you = next(r for r in rows if r['id'] == 0)
        n = len(rows)
        self.count_start = self.CARDS+n*self.STEP+0.1
        self.add_buttons((('breakdown', 'RACE BREAKDOWN', 'purple'), ('menu', 'MENU', 'teal'), primary))

    def done_at(self):
        return self.count_start+self.COUNT+0.2

    def animating(self, t):
        return t < self.done_at()+0.05

    def _backdrop(self, t):
        key = ('res', self.lw, self.lh)
        if not hasattr(self, '_bg'):
            m = self.map.convert('RGBA'); s = max(self.lw/m.width, self.lh/m.height)
            m = m.resize((int(m.width*s)+1, int(m.height*s)+1), Image.NEAREST)
            m = m.crop(((m.width-self.lw)//2, (m.height-self.lh)//2, (m.width-self.lw)//2+self.lw, (m.height-self.lh)//2+self.lh))
            m.alpha_composite(Image.new('RGBA', m.size, (6, 6, 26, 175)))
            self._bg = m
        fade = ease_out(t/0.35)
        base = Image.new('RGBA', (self.lw, self.lh), (0, 0, 0, 255))
        return Image.blend(base, self._bg, 0.35+0.65*fade)

    def _card(self, row, shown, t):
        w, h = 262, 40
        rid = row['id']; you = rid == 0
        img, m = plate_row(w, h, rid, you=you)
        H.dots(img, m, w*0.78, 30)
        d = ImageDraw.Draw(img)
        H.put(img, H.big(row['pos'], 22, ('white', 'cream'), extrude=(H.RIDER_DARK[rid], 1)), 12, h//2, 'cl')
        face = portraits.face(portraits.SPRITES[rid], 28, h-10, H.RIDER_DARK[rid])
        d.rectangle([34, 4, 34+28, h-5], fill=ui.col('ink')); img.alpha_composite(face, (35, 5))
        H.put(img, H.big(display_name(rid, row['name']), 12, ('white', 'cream')), 68, 13, 'cl')
        if row['finished']:
            sub = f'{row["time"]:.1f}S' if row['pos'] == 1 else f'+{row["time"]-self.winner["time"]:.1f}S'
        else:
            sub = 'DNF' if row['dnf'] else 'TIME LIMIT'
        H.put(img, H.pix(sub, 'gold_l', bold=True), 68, 28, 'cl')
        if self.show_points:
            k = ease_out((t-self.count_start)/self.COUNT) if shown else 0
            total = round(row['before']+(row['after']-row['before'])*k)
            H.put(img, H.big(f'+{row["pts"]}' if row['pts'] else '0', 16, ('gold_l', 'gold')), w-14, 14, 'cr')
            a, b = H.pix(row['before']), H.pix(total, 'lime' if k > 0.99 else 'cream', bold=True)
            x = w-12-b.width; H.put(img, b, w-12, 30, 'cr'); arrow_between(img, x-8, 30); H.put(img, a, x-12, 30, 'cr')
        return img

    def render(self, t, selected=0):
        lw, lh = self.lw, self.lh
        img = self._backdrop(t)
        # B1 banner
        band_h = 58
        drop = ease_back((t-0.1)/self.BANNER)
        y0 = int(-band_h*1.3*(1-drop))
        band = Image.new('RGBA', (lw, band_h+8), (0, 0, 0, 0)); bd = ImageDraw.Draw(band)
        pts = [(0, 0), (lw, 0), (lw, band_h-18), (0, band_h)]
        bd.polygon([(x, y+4) for x, y in pts], fill=ui.col('ink')); bd.polygon([(x, y+2) for x, y in pts], fill=ui.col('gold_d'))
        bd.polygon(pts, fill=ui.col('gold'))
        band.alpha_composite(ui.tint(ImageChops.subtract(ui.poly_mask(band.size, pts), ImageChops.offset(ui.poly_mask(band.size, pts), 0, 1)), 'gold_l'))
        img.alpha_composite(band, (0, y0))
        img.alpha_composite(H.big('FINISH!!', 34, ('white', 'cream'), extrude=('pink_d', 2), ow=2), (18, y0+8))
        st = H.big(self.stage_text, 14, ('ink', 'ink'), outline='gold_l', ow=0)
        img.alpha_composite(st, (lw-st.width-18, y0+18))
        # B2 winner spotlight
        wk = ease_out((t-self.WINNER)/0.4)
        if wk > 0:
            sp = spotlight(portraits.SPRITES[self.winner['id']], 250, 62, H.RIDER_COLOUR[self.winner['id']])
            img.alpha_composite(sp, (int(-sp.width+(14+sp.width)*wk), 78))
            nm = display_name(self.winner['id'], self.winner['name'])
            line = 'YOU WIN' if self.winner['id'] == 0 else f'{nm} WINS'
            tx = H.big(line, 30, ('lime', 'green'), extrude=('green_d', 2), ow=2)
            img.alpha_composite(tx, (16, 150+int((1-ease_back((t-self.WINNER-0.15)/0.4))*30)))
            parts = [f'{self.winner["time"]:.1f}S']
            if self.show_points: parts.append(f'+{self.winner["pts"]} PTS')
            img.alpha_composite(H.pix('  /  '.join(parts), 'cream'), (18, 188))
            if self.winner['id'] != 0:
                you = self.you
                msg = 'TO BE CONTINUED' if you['finished'] else 'YOU DID NOT FINISH'
                img.alpha_composite(H.big(msg, 11, ('gold_l', 'gold'), extrude=('gold_d', 1)), (18, 200))
            horse = rider_sprite(portraits.SPRITES[self.winner['id']], t, scale=2)
            img.alpha_composite(horse, (96, lh-horse.height-40))
        # B3 cards, last place first
        n = len(self.rows)
        x0 = lw-262-18; top = 74
        for pos in range(n, 0, -1):
            row = self.rows[pos-1]
            start = self.CARDS+(n-pos)*self.STEP
            k = ease_out((t-start)/0.28)
            if k <= 0: continue
            card = self._card(row, t >= self.count_start, t)
            y = top+(pos-1)*44
            img.alpha_composite(card, (int(x0+(1-k)*(lw-x0)), y))
        if t > self.done_at()-0.6:
            self.draw_buttons(img, selected)
        return img


# ---------------------------------------------------------------- race breakdown (B5 to B7)
def panel(w, h, border='gold', fill=(8, 9, 26)):
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w-1, h-1], fill=ui.col('ink')); d.rectangle([1, 1, w-2, h-2], fill=ui.col(border)); d.rectangle([3, 3, w-4, h-4], fill=fill)
    return img


@lru_cache(maxsize=64)
def podium_block(place, w, h, name):
    c, cd = {1: ('gold', 'gold_d'), 2: ((200, 200, 224), (120, 120, 160)), 3: ('orange', 'orange_d')}[place]
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w-1, h-1], fill=ui.col('ink')); d.rectangle([1, 1, w-2, h-2], fill=ui.col(cd)); d.rectangle([1, 1, w-2, h//2], fill=ui.col(c))
    H.put(img, H.big(place, 22, ('ink', 'ink'), outline=c, ow=0), w//2, h//2-4, 'c')
    H.put(img, H.pix(name, 'cream', bold=True), w//2, h-8, 'c')
    return img


class BreakdownScene(Scene):
    """Podium (B5), race awards (B6) and your ride against the shortest route (B7).
    podium = [(rider id, sprite), ...] top three; awards = {'fastest'|'boosts'|'fuel': (rid, name, text) or None};
    ride = stats.ride_report(...); track = TrackGraph (for the little map)."""
    def __init__(self, lw, lh, podium, awards, ride, track, primary_label='BACK'):
        super().__init__(lw, lh)
        self.podium, self.awards, self.ride, self.track = podium, awards, ride, track
        self.add_buttons((('back', primary_label, 'pink'),), right=lw-14)

    def animating(self, t):
        return True

    def _map(self, w, h):
        key = (w, h)
        if getattr(self, '_mapkey', None) == key: return self._mapimg
        g = self.track
        xs = [v.x for v in g.vertices.values()]; ys = [v.y for v in g.vertices.values()]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        s = min((w-10)/(x1-x0), (h-10)/(y1-y0))
        ox = (w-(x1-x0)*s)/2-x0*s; oy = (h-(y1-y0)*s)/2-y0*s
        pt = lambda v: (g.vertices[v].x*s+ox, g.vertices[v].y*s+oy)
        img = Image.new('RGBA', (w, h), (22, 24, 66, 255)); d = ImageDraw.Draw(img)
        for e in g.edges.values():
            d.line([pt(e.u), pt(e.v)], fill=(48, 48, 110), width=1)
        r = self.ride
        for a, b in zip(r['shortest'], r['shortest'][1:]):                 # shortest line: dashed blue
            (xa, ya), (xb, yb) = pt(a), pt(b); n = max(1, int(math.hypot(xb-xa, yb-ya)//3))
            for i in range(0, n, 2):
                d.line([(xa+(xb-xa)*i/n, ya+(yb-ya)*i/n), (xa+(xb-xa)*(i+1)/n, ya+(yb-ya)*(i+1)/n)], fill=ui.col('blue'), width=1)
        for a, b in zip(r['trail'], r['trail'][1:]):                       # your line: solid gold
            if a != b: d.line([pt(a), pt(b)], fill=ui.col('gold'), width=1)
        sx, sy = pt(0); d.rectangle([sx-2, sy-2, sx+2, sy+2], fill=ui.col('white'), outline=ui.col('ink'))
        self._mapkey, self._mapimg = key, img
        return img

    def render(self, t, selected=0):
        lw, lh = self.lw, self.lh
        img = dim_backdrop(lw, lh).copy()
        img.alpha_composite(title('RACE BREAKDOWN', 26), (22, 14))
        d = ImageDraw.Draw(img); d.rectangle([22, 52, 300, 53], fill=ui.col('gold'))
        # B5 podium: 2, 1, 3
        heights = {1: 70, 2: 54, 3: 42}
        floor = 224
        for slot, place in enumerate((2, 1, 3)):
            if place > len(self.podium): continue
            rid, sprite = self.podium[place-1]
            bx = 30+slot*88
            img.alpha_composite(podium_block(place, 80, heights[place], display_name(rid)), (bx, floor-heights[place]))
            spr = rider_sprite(sprite, t+slot*0.3, scale=1)
            img.alpha_composite(spr, (bx+40-spr.width//2, floor-heights[place]-spr.height+4))
        # B6 awards
        ax = 330; aw = lw-ax-22
        for i, (key, label, colour) in enumerate((('fastest', 'FASTEST LAP', 'green'), ('boosts', 'NITRO MANIAC', 'orange'), ('fuel', 'FUEL SAVER', 'teal'))):
            item = self.awards.get(key); y = 18+i*44
            if item is None: continue
            rid, who, text = item
            plate, m = H.slant(aw, 40, ui.mix(H.RIDER_MID[rid], 'ink', 0), H.RIDER_DARK[rid], k=5, pad=3)
            pd = ImageDraw.Draw(plate)
            plate.alpha_composite(portraits.face(portraits.SPRITES[rid], 28, 30, H.RIDER_DARK[rid]), (14, 5))
            H.put(plate, H.pix(label, 'gold_l', bold=True), 50, 12, 'cl')
            H.put(plate, H.big(f'{display_name(rid, who)}  {text}', 13, ('white', 'cream')), 50, 27, 'cl')
            img.alpha_composite(plate, (ax, y))
        # B7 your ride
        px, py, pw, ph = 22, 232, lw-44, 84
        box = panel(pw, ph); bd = ImageDraw.Draw(box)
        r = self.ride
        H.put(box, H.big('YOUR RIDE', 14, ('gold_l', 'gold')), 12, 14, 'cl')
        lines = [f'DISTANCE  {r["distance"]:,.0f}', f'REFUELS  {r["refuels"]} (PLAN: {r["planned"]})', f'BOOSTS  {r["boosts"]}', f'FUEL LEFT  {r["fuel_left"]:.1f}']
        for i, text in enumerate(lines):
            H.put(box, H.pix(text, 'cream'), 12, 30+i*13, 'cl')
        mp = self._map(190, ph-12)
        box.alpha_composite(mp, (150, 6))
        H.put(box, H.pix('YOUR ROUTE', 'gold'), 352, 16, 'cl'); bd.rectangle([342, 14, 347, 19], fill=ui.col('gold'))
        H.put(box, H.pix('SHORTEST ROUTE', 'blue'), 352, 28, 'cl'); bd.rectangle([342, 26, 347, 31], fill=ui.col('blue'))
        e = r['extra']*100
        H.put(box, H.big(f'+{e:.0f}% DISTANCE' if e >= 0.5 else 'SHORTEST LINE', 16, ('white', 'cream')), 342, 50, 'cl')
        if r['detour']:
            leg = r['detour'][0]
            note = f'DETOUR BEFORE CP {leg+1}' if leg < len(self.track.vertices) and leg < 12 else 'DETOUR ON THE RUN HOME'
        else:
            note = 'NO BIG DETOURS'
        H.put(box, H.pix(note, 'cream'), 342, 68, 'cl')
        img.alpha_composite(box, (px, py))
        self.draw_buttons(img, selected)
        return img


# ---------------------------------------------------------------- stage intro (C2, C4, C7, C9, C10)
class StageIntroScene(Scene):
    """Before each race: track picture, stage number, journey strip, standings, title stakes, difficulty, buttons.
    stage_no 1..3 (1 = first), entries = Championship.entries, winners = stage winners so far (rider ids)."""
    def __init__(self, lw, lh, stage_no, stages, track_name, map_img, entries, winners, headline, detail, difficulty, locked, leader_id=None, can_save=True):
        super().__init__(lw, lh)
        self.stage_no, self.stages, self.track_name, self.map = stage_no, stages, track_name, map_img
        self.entries, self.winners, self.headline, self.detail = entries, winners, headline, detail
        self.difficulty, self.locked = difficulty, locked
        left = 292
        self.left_w = left
        specs = []
        if not locked:
            specs += [('diff:Easy', 'EASY', 'green'), ('diff:Normal', 'NORMAL', 'gold'), ('diff:Hard', 'HARD', 'red')]
        self.diff_specs = specs
        self.buttons = []
        x = 20
        y_d = lh-34-28
        for key, label, colour in specs:
            w = 60; self.buttons.append(dict(key=key, label=label, colour=colour, x=x, y=y_d, w=w, h=22)); x += w+5
        self.buttons += [dict(key='ride', label='RIDE OUT', colour='pink', x=16, y=lh-34, w=128, h=26)]
        if can_save:
            self.buttons += [dict(key='save', label='SAVE AND QUIT', colour='blue', x=150, y=lh-34, w=112, h=26)]
        self.default = next(i for i, b in enumerate(self.buttons) if b['key'] == 'ride')

    def draw_buttons(self, img, selected):
        for i, b in enumerate(self.buttons):
            if b['key'].startswith('diff:'):
                on = b['key'][5:] == self.difficulty
                plate = H.button(b['label'], b['colour'], b['w'], b['h'], on or i == selected)
                img.alpha_composite(plate, (b['x'], b['y']))
                if on: ImageDraw.Draw(img).rectangle([b['x']+12, b['y']+b['h']-6, b['x']+b['w']-14, b['y']+b['h']-5], fill=ui.col('white'))
            else:
                img.alpha_composite(big_button(b['label'], b['colour'], b['w'], b['h'], i == selected), (b['x'], b['y']))

    def render(self, t, selected=None):
        selected = self.default if selected is None else selected
        lw, lh = self.lw, self.lh
        img = Image.new('RGBA', (lw, lh), ui.col('indigo')+(255,))
        # track picture on the right, 1:1 art pixels
        m = self.map.convert('RGBA')
        mx = lw-m.width; my = (lh-m.height)//2
        img.alpha_composite(backdrop(lw, lh), (0, 0))
        img.alpha_composite(m, (mx, my))
        # left panel: slanted edge
        left = Image.new('RGBA', (lw, lh), (0, 0, 0, 0)); ld = ImageDraw.Draw(left)
        pts = [(0, 0), (self.left_w+22, 0), (self.left_w-14, lh), (0, lh)]
        ld.polygon([(x+3, y) for x, y in pts], fill=ui.col('ink')); ld.polygon([(x+1, y) for x, y in pts], fill=ui.col('white'))
        ld.polygon(pts, fill=(52, 20, 110))
        img.alpha_composite(left)
        last = self.stage_no == self.stages
        H.put(img, H.pix(f'{"FINAL STAGE" if last else "STAGE"}  {self.stage_no} OF {self.stages}', 'gold_l', bold=True), 20, 20, 'cl')
        words = self.track_name.upper().split(' ', 1)
        y = 44
        for wd in words:
            img.alpha_composite(title(wd, 26), (16, y-12)); y += 28
        # C4 journey strip
        jy = y+6
        d = ImageDraw.Draw(img)
        d.rectangle([34, jy+12, self.left_w-40, jy+14], fill=ui.col('gold'))
        step = (self.left_w-100)/(self.stages-1) if self.stages > 1 else 0
        for i in range(self.stages):
            cx = int(46+i*step)
            if i < len(self.winners):
                wid = self.winners[i]
                d.rectangle([cx-13, jy-1, cx+13, jy+27], fill=ui.col(H.RIDER_COLOUR[wid] if wid is not None else 'ink'))
                if wid is not None: img.alpha_composite(portraits.face(portraits.SPRITES[wid], 24, 24, H.RIDER_DARK[wid]), (cx-12, jy+1))
                H.put(img, H.pix('DONE', 'lime'), cx, jy+34, 'c')
            else:
                cur = i == self.stage_no-1
                d.rectangle([cx-13, jy-1, cx+13, jy+27], fill=ui.col('ink')); d.rectangle([cx-12, jy, cx+12, jy+26], fill=ui.col('pink') if cur else (40, 38, 108))
                H.put(img, H.big(i+1, 18, ('white', 'cream')), cx, jy+13, 'c')
                H.put(img, H.pix(f'STAGE {i+1}', 'gold_l' if cur else 'cream'), cx, jy+34, 'c')
        # standings with leader star
        sy = jy+46
        order = sorted(self.entries.values(), key=lambda e: (-e['points'], -e['wins'], e['position_sum'], e['best_lap'], e['id'])) if self.entries else \
            [dict(id=i, name=NAMES[i], points=0) for i in range(4)]
        for i, e in enumerate(order[:4]):
            rid = e['id']
            plate, mk = plate_row(self.left_w-26, 20, rid, you=rid == 0)
            H.put(plate, H.pix(f'{i+1}  {display_name(rid, e["name"])}', 'cream', bold=True), 12, 11, 'cl')
            if i == 0 and self.entries:
                H.put(plate, H.pix('LEADER', 'gold_l', bold=True), 112, 11, 'cl'); plate.alpha_composite(star(9), (92, 5))
            H.put(plate, H.big(e['points'], 12, ('white', 'cream')), self.left_w-26-14, 11, 'cr')
            img.alpha_composite(plate, (14, sy+i*22))
        # C7 stakes banner
        by = sy+4*22+4
        ban, mk = H.slant(self.left_w-18, 34 if self.detail else 26, 'gold', 'gold_d', k=6, pad=3)
        H.put(ban, H.big(self.headline, 11, ('ink', 'ink'), outline='gold_l', ow=0), 14, 11 if self.detail else 14, 'cl')
        if self.detail: H.put(ban, H.alpha_text(self.detail, 'ink'), 15, 25, 'cl')
        img.alpha_composite(ban, (10, by))
        # C9 difficulty row label
        if self.diff_specs:
            H.put(img, H.pix('DIFFICULTY', 'cream'), 20, lh-34-28-8, 'cl')
        else:
            H.put(img, H.pix(f'DIFFICULTY {self.difficulty.upper()} (LOCKED)', 'cream'), 20, lh-34-12, 'cl')
        self.draw_buttons(img, selected)
        return img


# ---------------------------------------------------------------- standings between stages (C3, C8, C12)
def tie_note(ranked):
    """One line saying how the first tie in the table was settled, from the real numbers."""
    for a, b in zip(ranked, ranked[1:]):
        if a['points'] == b['points']:
            for key, text in (('wins', 'WINS'), ('position_sum', 'POSITION SUM'), ('best_lap', 'BEST LAP')):
                if a[key] != b[key]:
                    return f'{a["points"]} POINT TIE: {display_name(a["id"], a["name"])} ABOVE {display_name(b["id"], b["name"])} ON {text}'
            return f'{a["points"]} POINT TIE: DECIDED BY RIDER ID'
    return 'NO TIES: POINTS DECIDE'


class StandingsScene(Scene):
    """Points bars growing, rider cards changing places, and the merge sort that ranks them step by step."""
    GROW = 1.3; STEP = 0.9

    def __init__(self, lw, lh, stage_no, rows, entries_input, ranked, steps, bonus=False, primary=('next', 'NEXT STAGE', 'pink')):
        super().__init__(lw, lh)
        self.stage_no, self.rows, self.input, self.ranked, self.steps, self.bonus = stage_no, rows, entries_input, ranked, steps, bonus
        self.before = {r['id']: r['before'] for r in rows}; self.after = {r['id']: r['after'] for r in rows}; self.gain = {r['id']: r['pts']+r.get('bonus', 0) for r in rows}
        self.prev_order = sorted(self.before, key=lambda i: (-self.before[i], i))
        self.new_order = [e['id'] for e in ranked]
        self.add_buttons((primary,))

    def done_at(self):
        return self.GROW+0.5+len(self.steps)*self.STEP+0.6

    def animating(self, t):
        return t < self.done_at()+0.05

    def _chip(self, e, w=92):
        rid = e['id']; plate, m = plate_row(w, 16, rid, you=rid == 0, bw=1)
        H.put(plate, H.pix(f'{display_name(rid, e["name"])} {e["points"]}', 'cream', bold=True), w//2, 9, 'c')
        return plate

    def _merge_panel(self, w, h, t):
        box = panel(w, h, 'purple')
        H.put(box, H.big('MERGE SORT', 14, ('gold_l', 'gold')), w//2, 14, 'c')
        reveal = t-(self.GROW+0.5)
        shown = max(0, int(reveal/self.STEP)+1) if reveal >= 0 else 0
        by = {e['id']: e for e in self.input}
        H.put(box, H.pix('INPUT', 'cream'), w//2, 30, 'c')
        cw = (w-20)//2
        for i, e in enumerate(self.input):
            box.alpha_composite(self._chip(e, cw-2), (10+(i % 2)*cw, 36+(i//2)*18))
        rows_in = (len(self.input)+1)//2
        half_y = 36+rows_in*18+22
        # state of the halves after each step
        halves = None; result = None
        for k, st in enumerate(self.steps[:shown]):
            if st[0] == 'split' and st[1] == 0:
                halves = [list(st[2]), list(st[3])]
            elif st[0] == 'merge' and st[1] == 0:
                result = st[4]
            elif st[0] == 'merge' and halves is not None:
                ids = {e['id'] for e in st[4]}
                for hi in range(2):
                    if halves[hi] and {e['id'] for e in halves[hi]} == ids: halves[hi] = list(st[4])
        if halves:
            H.put(box, H.pix('SPLIT AND SORT HALVES', 'cream'), w//2, half_y-8, 'c')
            for hi, half in enumerate(halves):
                for j, e in enumerate(half):
                    box.alpha_composite(self._chip(e, w//2-14), (8+hi*(w//2-6), half_y+j*18))
        if result:
            y0 = half_y+18*max(len(h_) for h_ in halves)+14 if halves else half_y
            H.put(box, H.pix('MERGE', 'cream'), w//2, y0-8, 'c')
            for j, e in enumerate(result):
                if y0+j*18 < h-24: box.alpha_composite(self._chip(e, w-24), (12, y0+j*18))
            if t > self.done_at()-0.8:
                H.put(box, H.pix(tie_note(self.ranked), 'cream'), w//2, h-10, 'c')
        return box

    def render(self, t, selected=0):
        lw, lh = self.lw, self.lh
        img = dim_backdrop(lw, lh).copy()
        img.alpha_composite(title(f'STANDINGS AFTER STAGE {self.stage_no}', 24), (20, 12))
        k = ease_out(t/self.GROW)
        # rows glide from the old order to the new one
        n = len(self.new_order); rh = 52; top = 58; barmax = 250
        peak = max(max(self.after.values()), 1)
        for rid in self.new_order:
            a, b = self.prev_order.index(rid), self.new_order.index(rid)
            slot = a+(b-a)*k
            y = int(top+slot*rh); total = self.before[rid]+(self.after[rid]-self.before[rid])*k
            rank = b+1 if k > 0.6 else a+1
            plate, mk = plate_row(86+barmax, 44, rid, you=rid == 0)
            d = ImageDraw.Draw(plate)
            H.put(plate, H.big(rank, 22, ('white', 'cream')), 16, 22, 'c')
            d.rectangle([30, 4, 30+30, 4+34], fill=ui.col('ink')); plate.alpha_composite(portraits.face(portraits.SPRITES[rid], 28, 32, H.RIDER_DARK[rid]), (31, 5))
            L = int(barmax*total/peak)
            d.rectangle([68, 6, 68+barmax, 38], fill=(8, 9, 26))
            if L > 0:
                d.rectangle([68, 6, 68+L, 38], fill=ui.col(H.RIDER_COLOUR[rid])); d.rectangle([68, 6, 68+L, 14], fill=ui.mix(H.RIDER_COLOUR[rid], 'white', .3))
            H.put(plate, H.big(display_name(rid, next(r['name'] for r in self.rows if r['id'] == rid)), 13, ('ink', 'ink'), outline=ui.mix(H.RIDER_COLOUR[rid], 'white', .5), ow=0), 74, 22, 'cl')
            if L > 44:
                H.put(plate, H.big(round(total), 15, ('ink', 'ink'), outline='cream', ow=0), 68+L-6, 22, 'cr')
            else:
                H.put(plate, H.big(round(total), 15, ('white', 'cream')), 68+L+6, 22, 'cl')
            img.alpha_composite(plate, (20, y))
            g = self.gain[rid]
            gt = H.big(f'+{g}', 14, ('lime', 'lime'))
            if k > 0.3: img.alpha_composite(gt, (20+86+barmax+12, y+16))
            if self.bonus:
                bn = next((r['bonus'] for r in self.rows if r['id'] == rid), 0)
                if bn and k > 0.3: img.alpha_composite(H.pix('INCL. FASTEST LAP BONUS', 'gold_l'), (20+86+barmax+12, y+34))
        mx = 20+86+barmax+60
        img.alpha_composite(self._merge_panel(lw-mx-16, 4*rh+4+50, t), (mx, 58))
        if self.bonus:
            H.put(img, H.pix('BONUS RULE ON: +1 POINT FOR THE FASTEST LAP OF A STAGE', 'gold_l'), 22, lh-64, 'cl')
        if t > self.done_at()-0.6:
            self.draw_buttons(img, selected)
        return img


# ---------------------------------------------------------------- champion (C5)
def trophy(scale=3):
    img = Image.new('RGBA', (30, 40), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    gold, dark, ink = ui.col('gold'), ui.col('gold_d'), ui.col('ink')
    d.rectangle([7, 3, 22, 20], fill=ink); d.rectangle([8, 4, 21, 19], fill=gold); d.rectangle([8, 13, 21, 19], fill=dark); d.rectangle([8, 4, 11, 16], fill=ui.col('gold_l'))
    d.rectangle([1, 6, 7, 8], fill=ink); d.rectangle([1, 6, 3, 15], fill=ink); d.rectangle([2, 7, 3, 14], fill=gold); d.rectangle([2, 14, 8, 15], fill=gold)
    d.rectangle([22, 6, 28, 8], fill=ink); d.rectangle([26, 6, 28, 15], fill=ink); d.rectangle([26, 7, 27, 14], fill=gold); d.rectangle([21, 14, 27, 15], fill=gold)
    d.rectangle([13, 20, 16, 30], fill=ink); d.rectangle([14, 20, 15, 29], fill=dark)
    d.rectangle([8, 30, 21, 37], fill=ink); d.rectangle([9, 31, 20, 36], fill=gold); d.rectangle([9, 34, 20, 36], fill=dark)
    return img.resize((img.width*scale//3, img.height*scale//3), Image.NEAREST) if scale != 3 else img.resize((img.width*2, img.height*2), Image.NEAREST)


class ChampionScene(Scene):
    """Winner portrait, horse, trophy, confetti and the other three finishers.  ranked = Championship.ranking()."""
    def __init__(self, lw, lh, ranked, stage_wins, primary=('new', 'NEW CHAMPIONSHIP', 'pink')):
        super().__init__(lw, lh)
        self.ranked, self.winner = ranked, ranked[0]
        self.wins = ranked[0]['wins']
        self.add_buttons((primary, ('records', 'VIEW RECORDS', 'purple')), y=lh-40)
        self._rays = None
        self.default = 0

    def animating(self, t):
        return True

    def _sunburst(self, colour):
        if self._rays is None:
            img = Image.new('RGBA', (self.lw, self.lh), ui.mix(colour, 'ink', .55)+(255,)); d = ImageDraw.Draw(img)
            cx, cy = self.lw/2, self.lh*0.42; n = 28
            for i in range(0, n, 2):
                a0, a1 = math.tau*i/n, math.tau*(i+1)/n
                d.polygon([(cx, cy), (cx+900*math.cos(a0), cy+900*math.sin(a0)), (cx+900*math.cos(a1), cy+900*math.sin(a1))], fill=ui.mix(colour, 'ink', .7))
            self._rays = img
        return self._rays

    def render(self, t, selected=0):
        lw, lh = self.lw, self.lh
        rid = self.winner['id']; colour = H.RIDER_COLOUR[rid]
        img = self._sunburst(colour).copy()
        rot = int(t*6) % 2                                            # the rays flicker between two frames
        if rot: img = ImageChops.offset(img, 1, 0)
        ttl = title('CHAMPION', 40, ('gold_l', 'gold'), ('ink', 2))
        sc = star(22)
        total = sc.width*2+ttl.width+16; x = (lw-total)//2
        drop = int((1-ease_back(t/0.6))*-60)
        img.alpha_composite(sc, (x, 14+drop)); img.alpha_composite(ttl, (x+sc.width+8, 8+drop)); img.alpha_composite(sc, (x+sc.width+16+ttl.width, 14+drop))
        sp = spotlight(portraits.SPRITES[rid], 300, 74, colour)
        k = ease_out((t-0.4)/0.5)
        img.alpha_composite(sp, ((lw-sp.width)//2, int(70+(1-k)*-160)))
        nm = title(display_name(rid, self.winner['name']), 34, ('white', 'cream'), ('ink', 2))
        img.alpha_composite(nm, ((lw-nm.width)//2, 160))
        sub = H.pix(f'{self.winner["points"]} POINTS  /  {self.wins} STAGE WIN{"S" if self.wins != 1 else ""}', 'cream', bold=True)
        img.alpha_composite(sub, ((lw-sub.width)//2, 196))
        horse = rider_sprite(portraits.SPRITES[rid], t, 'gallop', 'right', 2)
        img.alpha_composite(horse, (int(-horse.width+(70+horse.width)*ease_out((t-0.2)/0.8)), lh-horse.height-80))
        tr = trophy()
        img.alpha_composite(tr, (lw-tr.width-60, int(lh-tr.height-84+(1-ease_out((t-0.8)/0.6))*80)))
        rng = random.Random(5)                                         # pixel confetti
        d = ImageDraw.Draw(img)
        for i in range(70):
            x0 = rng.uniform(0, lw); sp_ = rng.uniform(18, 46); ph = rng.uniform(0, 9); sz = rng.choice((2, 3, 3, 4))
            y = ((t*sp_+rng.uniform(0, lh+20)) % (lh+20))-10
            x = x0+math.sin(t*2+ph)*6
            d.rectangle([x, y, x+sz, y+sz-1], fill=ui.col(CONFETTI[i % len(CONFETTI)]))
        for i, e in enumerate(self.ranked[1:4]):
            r = e['id']; plate, m = plate_row(112, 18, r, you=r == 0)
            H.put(plate, H.pix(f'{i+2}  {display_name(r, e["name"])}  {e["points"]}', 'cream', bold=True), 56, 10, 'c')
            img.alpha_composite(plate, (lw//2-170+i*118, lh-84))
        self.draw_buttons(img, selected)
        return img


# ---------------------------------------------------------------- records, hall of fame, continue (C1, C6, C10, C11)
class RecordsScene(Scene):
    """History table (riders down the side, stages across the top), hall of fame, and the saved game if there is one."""
    def __init__(self, lw, lh, champ, hall, saved, circuits):
        super().__init__(lw, lh)
        self.champ, self.hall, self.saved, self.circuits = champ, hall, saved, circuits
        specs = (('continue', 'CONTINUE', 'pink'), ('menu', 'BACK TO MENU', 'teal')) if saved else (('menu', 'BACK TO MENU', 'teal'),)
        self.panel_buttons = specs
        self.buttons = []
        self.default = 0
        self.render(0)                                   # lays the buttons out

    def _layout_buttons(self, x, y, w):
        self.buttons = []
        for i, (key, label, colour) in enumerate(self.panel_buttons):
            self.buttons.append(dict(key=key, label=label, colour=colour, x=x, y=y+i*34, w=w, h=26))

    def render(self, t, selected=0):
        lw, lh = self.lw, self.lh
        img = dim_backdrop(lw, lh).copy()
        img.alpha_composite(title('RECORDS', 28), (22, 12))
        champ = self.champ
        tw, th = lw-44, 138
        table = Image.new('RGBA', (tw, th), (0, 0, 0, 0)); d = ImageDraw.Draw(table)
        d.rectangle([0, 0, tw-1, th-1], fill=ui.col('ink')); d.rectangle([1, 1, tw-2, th-2], fill=ui.col('gold'))
        n_stage = 3
        heads = ['RIDER']+[(champ.stages[i]['name'].split()[0].upper() if champ and i < len(champ.stages) else f'STAGE {i+1}') for i in range(n_stage)]+['BEST LAP', 'TOTAL']
        xs = [12, 120, 230, 340, 450, 540]
        d.rectangle([2, 2, tw-3, 24], fill=ui.col('gold'))
        for x, hd in zip(xs, heads):
            table.alpha_composite(ui.lt(hd, 1, 'pixel_b', ('ink', 'ink'), 'gold', 0, shadow=False, hi=False), (x, 9))
        if champ and champ.entries:
            for i, e in enumerate(champ.ranking()[:4]):
                rid = e['id']; y = 26+i*28
                d.rectangle([2, y, tw-3, y+26], fill=H.RIDER_DARK[rid])
                H.put(table, H.pix(f'{i+1}  {display_name(rid, e["name"])}', 'cream', bold=True), xs[0], y+13, 'cl')
                for s in range(n_stage):
                    row = champ.stage_row(s, rid)
                    if not row: continue
                    cell = 'DNF' if not row['finished'] else f'{ordinal(row["pos"])}  {row["time"]:.1f}S'
                    x = xs[1+s]
                    if row['pos'] == 1 and row['finished']:
                        table.alpha_composite(star(9), (x-1, y+8)); x += 11
                    H.put(table, H.pix(cell, 'gold_l' if row['pos'] == 1 else 'cream'), x, y+13, 'cl')
                H.put(table, H.pix(f'{e["best_lap"]:.2f}' if e['best_lap'] < 9000 else '-', 'cream'), xs[4], y+13, 'cl')
                H.put(table, H.big(e['points'], 14, ('white', 'cream')), xs[5], y+13, 'cl')
        else:
            H.put(table, H.pix('NO CHAMPIONSHIP YET. START ONE FROM THE MAIN MENU.', 'cream'), tw//2, th//2+10, 'c')
        img.alpha_composite(table, (22, 56))
        # hall of fame
        bw = 300; by = 56+th+10; bh = lh-by-12
        hof = panel(bw, bh, 'purple'); hall = self.hall
        H.put(hof, H.big('HALL OF FAME', 14, ('gold_l', 'gold')), 14, 16, 'cl')
        y = 36
        if hall['champions']:
            top = hall['champions'][0]
            rid = next((i for i, n in enumerate(NAMES) if n == top['name'].upper()), None)
            rid = {'JOHNNY': 0, 'GYRO': 1, 'DIEGO': 2, 'HOT PANTS': 3}.get(top['name'].upper(), rid)
            if rid is not None:
                hof.alpha_composite(portraits.face(portraits.SPRITES[rid], 32, 32, H.RIDER_DARK[rid]), (14, y))
            H.put(hof, H.pix(f'{display_name(rid, top["name"]) if rid is not None else top["name"].upper()}  {top["points"]} PTS', 'cream', bold=True), 54, y+8, 'cl')
            H.put(hof, H.pix(f'SEED {top["seed"]}', 'cream'), 54, y+22, 'cl'); y += 38
        else:
            H.put(hof, H.pix('NO CHAMPIONS YET', 'cream'), 14, y+8, 'cl'); y += 24
        ImageDraw.Draw(hof).line([(14, y), (bw-14, y)], fill=ui.col('purple'))
        y += 8
        for name in self.circuits:
            bt = hall['best_times'].get(name)
            H.put(hof, H.pix(f'FASTEST {name.split()[0]}  {bt["time"]:.1f}S ({bt["rider"].upper()})' if bt else f'FASTEST {name.split()[0]}  NONE YET', 'cream'), 14, y, 'cl'); y += 10
        bf = hall['best_finish']
        H.put(hof, H.pix(f'YOUR BEST FINISH  {ordinal(bf)}' if bf else 'YOUR BEST FINISH  NONE YET', 'cream'), 14, y+2, 'cl')
        img.alpha_composite(hof, (22, by))
        # continue
        cw = lw-22-bw-14-22
        cont = panel(cw, bh, 'teal')
        if self.saved:
            s = self.saved
            H.put(cont, H.big('CONTINUE?', 14, ('gold_l', 'gold')), 14, 16, 'cl')
            you = s.entries.get(0); rank = [e['id'] for e in s.ranking()].index(0)+1 if you else 0
            H.put(cont, H.pix('SAVED CHAMPIONSHIP', 'cream'), 14, 34, 'cl')
            H.put(cont, H.pix(f'STAGE {s.race_no} OF 3 COMPLETE', 'cream'), 14, 45, 'cl')
            if you: H.put(cont, H.pix(f'YOU: {ordinal(rank)}  {you["points"]} PTS', 'cream'), 14, 56, 'cl')
            self._layout_buttons(22+bw+14+14, by+68, cw-28)
        else:
            H.put(cont, H.big('NO SAVED GAME', 14, ('gold_l', 'gold')), 14, 16, 'cl')
            H.put(cont, H.pix('USE SAVE AND QUIT ON A STAGE', 'cream'), 14, 36, 'cl'); H.put(cont, H.pix('INTRO SCREEN TO CONTINUE LATER', 'cream'), 14, 48, 'cl')
            self._layout_buttons(22+bw+14+14, by+bh-34, cw-28)
        img.alpha_composite(cont, (22+bw+14, by))
        self.draw_buttons(img, selected)
        return img
