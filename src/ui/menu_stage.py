"""The main-menu stage: all four riders in an Araki-style group shot.

Pure PIL, no Tk: MenuStage.render(now) returns an RGBA picture of the left half of the menu and the game pastes it on its
canvas.  Everything here is drawn on the same pixel grid as the rest of the menu art.

  * group shot   Johnny in front, Gyro and Diego behind him, Hot Pants at the back (depth by size and overlap).
                 Johnny and Gyro face right, Diego and Hot Pants face left, so the group is a face-off.
  * spotlight    the highlighted menu entry picks a rider: that rider gets a pulsing "stand" aura and a burst of rays in their
                 colour, the others fall back behind a screentone shade, and a name plate slams in (MENU_FOCUS / SETUP_FOCUS).
                 After a few idle seconds the spotlight tours the whole cast by itself.
  * menace       ゴゴゴ and ドドド columns jitter behind the riders, tinted with the spotlight colour.
  * scenery      desert mesas, cacti and a tilted road, with a dust-coloured ground shadow under every horse.
  * intro        on the first menu of a run the riders gallop in one by one with a flash each (any input skips it).
"""
import math
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw
from src.ui import layout, sprites, ui_theme as ui

S = ui.S

# id matches Race (0 Johnny, 1 Gyro, 2 Diego, 3 Hot Pants)
#       sprite     name         caption        colour  dark colour  facing   dx    dy    scale   (dx, dy in "units"; dy is up from Johnny's feet)
CAST = (('johnny',   'JOHNNY',    'YOU',         'gold', 'gold_d',  'right',   0,    0,  1.0),
        ('gyro',     'GYRO',      'CALCULATING', 'teal', 'teal_d',  'right', -46,  -22,  5/6),
        ('diego',    'DIEGO',     'RECKLESS',    'green', 'green_d', 'left',   48,  -24,  5/6),
        ('hotpants', 'HOT PANTS', 'PATIENT',     'pink', 'pink_d',  'left',    6,  -50,  2/3))
# who is spotlit for each main-menu entry (None = everybody) and for each race set-up row
MENU_FOCUS = (None, 0, 1, 3, 2, 0)      # championship, quick race, route planner, algorithm lab, dashboard, how to play
SETUP_FOCUS = {'circuit': 1, 'preset': 3, 'seed': 2, 'start': 0, 'back': None}
IDLE, TOUR = 6.0, 3.2                   # seconds without input before the tour starts, and per stop on the tour
TOUR_ORDER = (None, 0, 1, 2, 3)
ENTRY = {1: 0.30, 2: 0.95, 3: 1.60, 0: 2.30}      # intro: when each rider arrives
ENTER, INTRO = 0.42, 3.4                          # seconds a rider takes to arrive, and the whole intro
PLATE_ICON = ('star', 'shortcut', 'bolt', 'drop')  # icon on each rider's plate (the race's own notification icons)
TILE = 48                                         # the picture goes to Tk in tiles this big, and only the tiles that changed
CROP_W, CROP_H, PAD = 57, 62, 6                   # a rider's cropped sprite in art pixels, and room left for the aura


_GLYPHS = {   # ゴ and ド baked as 1-bit bitmaps (Noto Sans CJK JP Black, SIL OFL), so no CJK font has to be installed
    'go': (
        '..............................##...',
        '.........................#..#####..',
        '.......................####..####..',
        '.......................#####.#####.',
        '.......................#####..#####',
        '........................#####.####.',
        '........................#####..#...',
        '.#.......................###.......',
        '.#############################.....',
        '.#############################.....',
        '.#############################.....',
        '.#############################.....',
        '.#############################.....',
        '.#############################.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '.......................#######.....',
        '##.....................#######.....',
        '##############################.....',
        '##############################.....',
        '##############################.....',
        '##############################.....',
        '##############################.....',
        '##############################.....',
        '.......................#######.....',
        '.......................#######.....',
),
    'do': (
        '......................##...',
        '########............####...',
        '.#######.........#..#####..',
        '.#######......#####..#####.',
        '.#######......#####..#####.',
        '.#######.......#####..#####',
        '.#######........#####.###..',
        '.#######........#####......',
        '.#######.........####......',
        '.#######.........#.........',
        '.#######...................',
        '.#######...................',
        '.#########.................',
        '.############..............',
        '.###############...........',
        '.##################........',
        '.####################......',
        '.#######################...',
        '.#######################...',
        '.#######..#############....',
        '.#######....###########....',
        '.#######.......#######.....',
        '.#######.........#####.....',
        '.#######...........###.....',
        '.#######...................',
        '.#######...................',
        '.#######...................',
        '.#######...................',
        '.#######...................',
        '.#######...................',
        '.#######...................',
        '.#######...................',
        '.#######...................',
        '.#######...................',
        '########...................',
),
}


# ------------------------------------------------------------------ small helpers
def ease_back(t):
    """0..1 with an overshoot, like a slammed-in comic panel."""
    t = min(1.0, max(0.0, t)) - 1
    return 1 + 2.70158 * t ** 3 + 1.70158 * t ** 2


def _light(c):
    return ui.mix(c, 'white', 0.4)


def _rider_m(k, scale):
    return max(2, round(k * scale))


def paste(base, img, x, y):
    """alpha_composite that tolerates img hanging over the edges of base."""
    x0, y0 = max(0, x), max(0, y); x1, y1 = min(base.width, x + img.width), min(base.height, y + img.height)
    if x1 > x0 and y1 > y0:
        base.alpha_composite(img.crop((x0 - x, y0 - y, x1 - x, y1 - y)), (x0, y0))


def region(W, H):
    """(x0, y0, width, height) of the stage on the screen: the left half, below the title."""
    return 0, int(H * 0.30), int(W * 0.52), int(H * 0.885) - int(H * 0.30)


def group_extent(k):
    """(left, right, top) of the whole group in screen pixels, measured from Johnny's feet, when Johnny is k pixels per art pixel."""
    left = right = top = 0
    for _, _, _, _, _, _, dx, dy, sc in CAST:
        m = _rider_m(k, sc); half = (CROP_W + 2 * PAD) * m / 2
        left, right, top = min(left, dx * k - half), max(right, dx * k + half), min(top, dy * k - (CROP_H + PAD) * m)
    return left, right, top


def unit(W, H, s):
    """Biggest k (screen pixels per art pixel for Johnny) at which the whole group fits the stage."""
    _, y0, w, _ = region(W, H)
    k = max(3, round(6 * s))
    while k > 2:
        left, right, top = group_extent(k)
        if right - left <= w - 0.03 * W and -top <= (0.855 - 0.31) * H:
            break
        k -= 1
    return k


# ------------------------------------------------------------------ cached artwork (small, at art resolution)
@lru_cache(maxsize=None)
def _frames(name, facing):
    """Idle frames cropped to one common box, so the animation does not jitter."""
    cell = sprites.load(name)[('idle', facing)]
    boxes = [f.getbbox() for f in cell]
    box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    return tuple(f.crop(box) for f in cell)


@lru_cache(maxsize=None)
def _screentone(size):
    """Every other pixel dark: the Araki/manga shading used for riders that are not in the spotlight."""
    yy, xx = np.indices((size[1], size[0]))
    return Image.fromarray(np.where((xx + yy) % 2 == 0, 255, 0).astype('uint8'), 'L')


@lru_cache(maxsize=None)
def rider_art(rid, frame, dim, r):
    """One idle frame with its outline: r = 0 plain, r > 0 a stand aura r art pixels thick; dim = shaded back into the crowd."""
    name, _, _, colour, _, facing = CAST[rid][:6]
    cell = _frames(name, facing); img = cell[frame % len(cell)]
    pad = Image.new('RGBA', (img.width + 2 * PAD, img.height + 2 * PAD), (0, 0, 0, 0)); pad.paste(img, (PAD, PAD))
    alpha = pad.getchannel('A').point(lambda v: 255 if v > 20 else 0)
    out = Image.new('RGBA', pad.size, (0, 0, 0, 0))
    if r:
        out.alpha_composite(ui.tint(ui.dilate(alpha, r + 1), 'ink'))
        out.alpha_composite(ui.tint(ui.dilate(alpha, r), colour))
        out.alpha_composite(ui.tint(ui.dilate(alpha, 2), _light(colour)))
    out.alpha_composite(ui.tint(ui.dilate(alpha, 1), 'navy'))
    body = pad
    if dim:
        shaded = Image.blend(pad.convert('RGB'), Image.new('RGB', pad.size, ui.col('navy')), 0.42).convert('RGBA'); shaded.putalpha(pad.getchannel('A'))
        tone = Image.new('RGBA', pad.size, ui.col('ink') + (255,)); tone.putalpha(Image.composite(_screentone(pad.size), Image.new('L', pad.size, 0), alpha))
        shaded.alpha_composite(tone); body = shaded
    out.alpha_composite(body)
    return out


@lru_cache(maxsize=None)
def glyph(kind, colour, angle):
    """ゴ or ド as a comic sound effect: ink outline, drop shadow and two colour bands (the same look as ui_theme.sfx)."""
    rows = _GLYPHS[kind]
    m = Image.new('L', (len(rows[0]) + 12, len(rows) + 12), 0)
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c == '#':
                m.putpixel((x + 6, y + 6), 255)
    o = ui.dilate(m, 2); out = Image.new('RGBA', m.size, (0, 0, 0, 0))
    out.alpha_composite(ui.tint(ui.ImageChops.offset(o, 2, 2), (4, 4, 16), 160)); out.alpha_composite(ui.tint(o, 'ink'))
    band = ui.banded(m.size, _light(colour), colour); lay = Image.new('RGBA', m.size, (0, 0, 0, 0)); lay.paste(band, (0, 0)); lay.putalpha(m); out.alpha_composite(lay)
    return out.rotate(angle, resample=Image.NEAREST, expand=True) if angle else out


@lru_cache(maxsize=None)
def plate_art(rid):
    """The name plate is the race's hazard-notification plate (ui_theme.toast), in the rider's colours, at the same size."""
    _, name, caption, colour, dark = CAST[rid][:5]
    return ui.toast(None, caption, name, style=(colour, dark, PLATE_ICON[rid], name))


def scaled(img, f):
    return img if f == 1 else img.resize((max(1, round(img.width * f)), max(1, round(img.height * f))), Image.NEAREST)


# ------------------------------------------------------------------ the stage
GLYPH_COLUMNS = (('go', 0.085, (0.80, 0.57, 0.34, 0.11), (-8, 6, -5, 8)),             # kind, x, y of each glyph, tilt of each (fractions of the stage)
                 ('do', 0.860, (0.78, 0.56, 0.34, 0.12), (7, -6, 5, -8)))


class MenuStage:
    def __init__(self, W, H, ui_scale, intro=False, background=None):
        self.W, self.H, self.s = W, H, ui_scale
        self.x0, self.y0, self.w, self.h = region(W, H)
        self.key = (W, H, ui_scale)
        self.p = max(2, round(S * ui_scale))               # one pixel of the background effects, in screen pixels
        self.k = unit(W, H, ui_scale)
        self.ew, self.eh = -(-self.w // self.p), -(-self.h // self.p)
        left, right, _ = group_extent(self.k)
        ax = 0.265 * W - (left + right) / 2 - self.x0       # Johnny's centre and feet, stage coordinates
        ay = 0.855 * H - self.y0
        self.place = []                                     # per rider: centre x, feet y, art-pixel size
        for _, _, _, _, _, _, dx, dy, sc in CAST:
            self.place.append((ax + dx * self.k, ay + dy * self.k, _rider_m(self.k, sc)))
        z = layout.map_layout(W, H)['zoom']
        self.plate_scale = max(2, round(z * S)) / S          # exactly what the race does for its toasts: screens.snap(zoom, 2)
        self.bg = (background.convert('RGBA').crop((self.x0, self.y0, self.x0 + self.w, self.y0 + self.h)) if background is not None
                   else Image.new('RGBA', (self.w, self.h), ui.col('navy') + (255,)))      # frames are opaque: Tk blits them much faster than alpha images
        self.t0 = None; self.intro = intro; self._sig = None
        self.tiles = [(x, y, min(x + TILE, self.w), min(y + TILE, self.h)) for y in range(0, self.h, TILE) for x in range(0, self.w, TILE)]
        self._prev = [None] * len(self.tiles)
        self.focus, self.cut = None, -99.0
        self.sel, self.last_input = None, 0.0
        self.boxes = {}
        for name, facing in {(c[0], c[5]) for c in CAST}:
            _frames(name, facing)
        self.fade = self._make_fade()                       # the effects dissolve (halftone dither) towards the top and right edges
        self.fade_full = self.fade.resize((self.ew * self.p, self.eh * self.p), Image.NEAREST).crop((0, 0, self.w, self.h))
        self.scenery = self._make_scenery()

    # ---------------------------------------------------------------- input
    def update(self, key, focus, now):
        """key changes whenever the player moves the selection; focus is the rider (or None) that selection points at."""
        if self.t0 is None:
            self.t0 = now; self.sel = key; self.last_input = now; self.focus = focus; return
        if key != self.sel:
            self.sel = key; self.last_input = now; self.intro = False
            if focus != self.focus:
                self._cut(focus, now)
        elif not self.intro and now - self.last_input > IDLE:
            stop = TOUR_ORDER[int((now - self.last_input - IDLE) // TOUR) % len(TOUR_ORDER)]
            if stop != self.focus:
                self._cut(stop, now)

    def _cut(self, focus, now):
        self.focus, self.cut = focus, now

    def _spot(self, now):
        """(who is in the spotlight, when it started) including the intro, in which each arrival is a cut."""
        if self.intro:
            t = now - self.t0
            if t >= INTRO:
                self.intro = False
            else:
                came = [(e, i) for i, e in ENTRY.items() if t >= e]
                if not came:
                    return None, self.t0
                e, i = max(came)
                return (i if t - e < 0.9 else None), self.t0 + e
        return self.focus, self.cut

    # ---------------------------------------------------------------- layout
    def _positions(self, now):
        """{rider: (centre x, feet y, visible)} in stage coordinates, including the gallop-in of the intro."""
        out = {}
        t = now - self.t0 if self.intro else 1e9
        for i, (cx, fy, m) in enumerate(self.place):
            if t < 1e8:
                a = (t - ENTRY[i]) / ENTER
                if a < 0:
                    out[i] = (cx, fy, False); continue
                dirx, diry = {0: (-0.5, 1.0), 1: (-1.0, 0.25), 2: (1.0, 0.2), 3: (0.0, -1.0)}[i]
                far = (self.w if i in (1, 2) else self.h) * 0.8
                gone = 1 - ease_back(a) if a < 1 else 0.0
                out[i] = (cx + dirx * far * gone, fy + diry * far * gone, True)
            else:
                out[i] = (cx, fy, True)
        return out

    def _make_fade(self):
        bayer = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0
        yy, xx = np.indices((self.eh, self.ew))
        keep = np.minimum(np.clip(yy / (0.10 * self.eh), 0, 1), np.clip((self.ew - 1 - xx) / (0.14 * self.ew), 0, 1))
        return Image.fromarray(np.where(bayer[yy % 4, xx % 4] < keep + 1e-9, 255, 0).astype('uint8'), 'L')

    # ---------------------------------------------------------------- scenery (drawn once)
    def _make_scenery(self):
        ew, eh, p = self.ew, self.eh, self.p
        img = Image.new('RGBA', (ew, eh), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        horizon = int((self.place[1][1] - 2 * self.k) / p)                # just behind the back row's feet
        front = int(self.place[0][1] / p)
        d.rectangle([0, horizon, ew, eh], fill=ui.col('navy') + (115,))   # ground
        rock, rim = (34, 22, 82, 235), ui.col('indigo2') + (255,)
        for cx, wd, ht in ((0.10, 0.26, 0.20), (0.36, 0.17, 0.10), (0.60, 0.30, 0.25), (0.90, 0.22, 0.13)):
            c, w, h = cx * ew, wd * ew, ht * eh
            d.polygon([(c - w / 2, horizon), (c - w * 0.40, horizon - h * 0.55), (c - w * 0.30, horizon - h * 0.55), (c - w * 0.22, horizon - h),
                       (c + w * 0.22, horizon - h), (c + w * 0.30, horizon - h * 0.55), (c + w * 0.45, horizon - h * 0.50), (c + w / 2, horizon)], fill=rock)
            d.line([(c - w * 0.22, horizon - h), (c + w * 0.22, horizon - h)], fill=rim)
        for cx, ht in ((0.04, 22), (0.97, 17), (0.50, 13)):                # saguaro cacti
            x, top = int(cx * ew), horizon - ht
            d.rectangle([x, top, x + 2, horizon], fill=(22, 60, 70, 255)); d.rectangle([x - 4, top + ht * 0.35, x - 2, top + ht * 0.6], fill=(22, 60, 70, 255))
            d.rectangle([x - 4, top + ht * 0.6, x, top + ht * 0.6 + 1], fill=(22, 60, 70, 255)); d.rectangle([x + 5, top + ht * 0.2, x + 7, top + ht * 0.45], fill=(22, 60, 70, 255))
            d.rectangle([x + 2, top + ht * 0.45, x + 7, top + ht * 0.45 + 1], fill=(22, 60, 70, 255))
        rise = 6                                                           # the road climbs to the right, like the tilted title
        d.polygon([(0, front + 1), (ew, front + 1 - rise), (ew, front + 12 - rise), (0, front + 12)], fill=ui.col('ink') + (170,))
        for x in range(2, ew, 14):
            y = front + 6 - rise * x / ew; d.line([(x, y), (x + 6, y - rise * 6 / ew)], fill=ui.col('cream') + (200,))
        return img

    # ---------------------------------------------------------------- handing a frame to Tk
    def reset_diff(self):
        """Forget the last frame, so the next changed() returns every tile (after the canvas was rebuilt)."""
        self._prev = [None] * len(self.tiles)

    def changed(self, img):
        """[(index, box, tile picture)] for the tiles of img that differ from the previous img given to this method.
        Tk's cost is proportional to the pixels it is given, so the game only sends these."""
        out = []
        for i, box in enumerate(self.tiles):
            piece = img.crop(box); data = piece.tobytes()
            if data != self._prev[i]:
                self._prev[i] = data; out.append((i, box, piece))
        return out

    # ---------------------------------------------------------------- one frame
    def render(self, now, force=False):
        """The next picture (opaque RGB), or None when nothing would look different from the last one.
        Time is snapped to a grid: 12 fps normally (riders step at 6 fps inside it), 20 during a cut, 30 in the intro."""
        if self.t0 is None:
            self.t0 = now
        focus, cut = self._spot(now)
        fps = 30 if self.intro else 20 if now - cut < 0.4 else 12
        q = int(now * fps) / float(fps)
        sig = (q, focus, cut, self.intro)
        if sig == self._sig and not force:
            return None
        self._sig = sig; now = q; age = max(0.0, now - cut)
        pos = self._positions(now); p = self.p
        E = Image.new('RGBA', (self.ew, self.eh), (0, 0, 0, 0)); E.alpha_composite(self.scenery)
        self._rays(E, focus, pos, now, age); self._menace(E, focus, now)
        shadow = Image.new('RGBA', E.size, (0, 0, 0, 0)); sd = ImageDraw.Draw(shadow)
        for i, (cx, fy, vis) in pos.items():
            if vis:
                m = self.place[i][2]; rx, ry = CROP_W * m * 0.36 / p, max(2.0, 2.6 * m / p)
                sd.ellipse([cx / p - rx, fy / p - ry, cx / p + rx, fy / p + ry * 0.7], fill=(6, 7, 20, 130))
        E.alpha_composite(shadow)
        E.putalpha(ui.ImageChops.multiply(E.getchannel('A'), self.fade))
        base = self.bg.copy(); base.alpha_composite(E.resize((self.ew * p, self.eh * p), Image.NEAREST).crop((0, 0, self.w, self.h)))
        self.boxes = {}
        for i in sorted(pos, key=lambda r: self.place[r][1]):                # back to front
            cx, fy, vis = pos[i]
            if not vis:
                continue
            m = self.place[i][2]; lit = focus == i
            if lit:                                                          # a slammed-in shake that settles
                amp = max(0.0, 1 - age / 0.35) * 1.4 * m; n = int(now * 20)
                cx += ((n * 7919) % 3 - 1) * amp; fy += ((n * 104729) % 3 - 1) * amp * 0.5
            if focus is None:
                r = (1, 2, 1, 0)[(int(now * 2) + i) % 4] if not self.intro else 0      # quiet shared glow while nobody is spotlit
            else:
                r = (3, 4, 5, 4)[int(now * 6) % 4] if lit else 0
            art = rider_art(i, int(now * 6) + 2 * i, focus is not None and not lit, r)
            img = art.resize((art.width * m, art.height * m), Image.NEAREST)
            x, y = int(cx - img.width / 2), int(fy - (img.height - PAD * m))
            paste(base, img, x, y); self.boxes[i] = (x + PAD * m, y + PAD * m, x + img.width - PAD * m, y + img.height - PAD * m)    # the sprite itself, without aura room
        if focus is not None:
            self._plate(base, focus, age)
        if age < 0.22:                                                       # the cut: a white-to-colour flash over everything
            a = (1 - age / 0.22) * 0.55
            colour = (255, 255, 255) if age < 0.06 else ui.col(CAST[focus][3] if focus is not None else 'gold')
            flash = Image.new('RGBA', base.size, colour + (255,)); flash.putalpha(self.fade_full.point(lambda v: int(v * a)))
            base.alpha_composite(flash)
        return base.convert('RGB')

    def _rays(self, E, focus, pos, now, age):
        """Speed-line wedges around the spotlit rider (or the middle of the group), and impact lines at the cut."""
        if focus is None:
            cx, cy = self.ew * 0.5, self.eh * 0.55; cols = (ui.col('pink') + (30,), ui.col('gold') + (22,))
        else:
            cx, cy, _ = pos[focus]; cx, cy = cx / self.p, (cy - CROP_H * self.place[focus][2] / 2) / self.p
            c = ui.col(CAST[focus][3]); cols = (c + (78,), ui.mix(c, 'white', 0.5) + (40,))
        lay = Image.new('RGBA', E.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        n, spin, R = 16, 0.3, max(self.ew, self.eh) * 1.3        # the rays stand still: a turning fan would change every tile of the picture
        for j in range(n):
            a0 = spin + j * 2 * math.pi / n; a1 = a0 + math.pi / n * 0.8
            d.polygon([(cx, cy), (cx + R * math.cos(a0), cy + R * math.sin(a0)), (cx + R * math.cos(a1), cy + R * math.sin(a1))], fill=cols[j % 2])
        if age < 0.3:
            for j in range(30):
                a = j * 2 * math.pi / 30 + math.sin(j * 12.9) * 0.1; r0 = 14 + 150 * age / 0.3
                d.line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)), (cx + (r0 + 46) * math.cos(a), cy + (r0 + 46) * math.sin(a))], fill=(255, 255, 255, int(235 * (1 - age / 0.3))))
        E.alpha_composite(lay)

    def _menace(self, E, focus, now):
        """ゴゴゴゴ and ドドドド shaking behind the riders."""
        colour = CAST[focus][3] if focus is not None else 'pink'
        jit = 2 if focus is not None else 1; n = int(now * 12)
        for ci, (kind, fx, ys, angles) in enumerate(GLYPH_COLUMNS):
            for gi, (fy, ang) in enumerate(zip(ys, angles)):
                k = ci * 4 + gi                                              # each glyph shakes at 4 Hz, out of step with its neighbours:
                g = glyph(kind, colour, ang); seed = ((n + k) // 3) * 31 + ci * 7 + gi * 13      # a steady shiver, and far fewer pixels change per frame
                dx, dy = (seed * 7919 % (2 * jit + 1)) - jit, (seed * 104729 % (2 * jit + 1)) - jit
                paste(E, g, int(max(fx * self.ew, g.width / 2 + 2) - g.width / 2) + dx, int(fy * self.eh - g.height / 2) + dy)

    def _plate(self, base, focus, age):
        img = scaled(plate_art(focus), self.plate_scale)             # same size as the race notifications, top-left
        slide = (1 - ease_back(age / 0.22)) * (img.width + 0.05 * self.W) if age < 0.22 else 0.0       # slams in from the left and settles
        paste(base, img, int(0.012 * self.W - self.x0 - slide), int(0.03 * self.H))
