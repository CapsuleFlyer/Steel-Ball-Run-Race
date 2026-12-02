"""ui_theme.py - pixel-art comic look for the racing game's menus and in-game text.

Everything is drawn at LOGICAL resolution and scaled up with nearest-neighbour by S=3, the same grid
the maps use (they are drawn on 350x300 and shown at 1050x900).  So text, plates and icons share the
pixel size of the art: hard 1px outlines, hard drop shadows, banded two-tone shading, dithered halftone.
Every function returns a ready-to-paste RGBA image at screen size, so a Tk front end only needs
ImageTk.PhotoImage (and a cache).

Type: Bitter Black / Black Italic (slab serif, SIL OFL) in 1-bit mode, a heavy comic-menu face that survives
low resolution.  Colour = meaning: pink focus, gold you/info, red danger, purple oil, teal shortcut,
blue fuel, orange nitro, lime gain.  Fonts live in assets/fonts (see the OFL files there).
"""
import math, os, random
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageChops

S = 3                                    # one logical pixel = S screen pixels (maps: 350x300 -> 1050x900)
from src import paths

PAL = dict(
    navy=(13, 16, 44), ink=(8, 9, 26), indigo=(40, 38, 108), indigo2=(66, 60, 156),
    pink=(255, 60, 130), pink_l=(255, 134, 178), pink_d=(140, 18, 78),
    gold=(255, 201, 60), gold_l=(255, 233, 140), gold_d=(205, 112, 12),
    cream=(255, 245, 218), white=(255, 255, 255),
    teal=(28, 200, 188), teal_d=(6, 84, 98), lime=(190, 255, 66), lime_d=(40, 130, 30),
    red=(255, 76, 66), red_d=(124, 16, 32), orange=(255, 136, 40), orange_d=(142, 58, 8),
    purple=(160, 92, 238), purple_d=(66, 24, 116), blue=(66, 136, 255), blue_d=(16, 46, 142),
    olive=(190, 170, 30), olive_d=(86, 76, 8), green=(60, 190, 80), green_d=(14, 80, 30),
)


def col(c):
    return PAL[c] if isinstance(c, str) else tuple(c)[:3]


def mix(a, b, t):
    a, b = col(a), col(b)
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def up(img, s=S):
    return img.resize((img.width * s, img.height * s), Image.NEAREST)


# ------------------------------------------------------------------ fonts
_FACES = {'bitter': ('Bitter-VF.ttf', 900), 'bitter_i': ('Bitter-Italic-VF.ttf', 900),
          'body': ('Bitter-VF.ttf', 700), 'body_i': ('Bitter-Italic-VF.ttf', 700)}
_DIRS = [paths.FONTS, '/usr/share/fonts/truetype/google-fonts/ofl/bitter']
_ALT = {'Bitter-VF.ttf': 'Bitter[wght].ttf', 'Bitter-Italic-VF.ttf': 'Bitter-Italic[wght].ttf'}


@lru_cache(maxsize=None)
def font(face, px):
    name, wght = _FACES[face]
    for d in _DIRS:
        for n in (name, _ALT[name]):
            p = os.path.join(d, n)
            if os.path.exists(p):
                f = ImageFont.truetype(p, int(px))
                try:
                    f.set_variation_by_axes([wght])
                except Exception:
                    pass
                return f
    for n in ('DejaVuSans-Bold.ttf', 'arialbd.ttf'):
        try:
            return ImageFont.truetype(n, int(px))
        except OSError:
            pass
    return ImageFont.load_default(size=int(px))


# ------------------------------------------------------------------ small helpers
def put(base, img, cx, cy, anchor='c'):
    """Paste img onto base (screen coords), snapped to the pixel grid so blocks line up."""
    w, h = img.size
    x, y = {'c': (cx - w // 2, cy - h // 2), 'tl': (cx, cy), 'bl': (cx, cy - h), 'bc': (cx - w // 2, cy - h),
            'tr': (cx - w, cy), 'cl': (cx, cy - h // 2), 'cr': (cx - w, cy - h // 2)}[anchor]
    x, y = int(x) // S * S, int(y) // S * S
    layer = Image.new('RGBA', base.size, (0, 0, 0, 0)); layer.paste(img, (x, y)); base.alpha_composite(layer)


def lput(base, img, cx, cy, anchor='c'):
    """Same as put but in LOGICAL coordinates, on a logical canvas (no snapping needed)."""
    w, h = img.size
    x, y = {'c': (cx - w // 2, cy - h // 2), 'tl': (cx, cy), 'bl': (cx, cy - h), 'bc': (cx - w // 2, cy - h),
            'tr': (cx - w, cy), 'cl': (cx, cy - h // 2), 'cr': (cx - w, cy - h // 2)}[anchor]
    layer = Image.new('RGBA', base.size, (0, 0, 0, 0)); layer.paste(img, (int(x), int(y))); base.alpha_composite(layer)


def trim(img, margin=0):
    b = img.getbbox()
    if not b:
        return img
    return img.crop((max(0, b[0] - margin), max(0, b[1] - margin), min(img.width, b[2] + margin), min(img.height, b[3] + margin)))


def tint(mask, color, alpha=255):
    layer = Image.new('RGBA', mask.size, col(color) + (255,))
    layer.putalpha(mask.point(lambda v: v * alpha // 255) if alpha != 255 else mask)
    return layer


def dilate(m, r):
    if r <= 0:
        return m
    o = m
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r + 1:
                o = ImageChops.lighter(o, ImageChops.offset(m, dx, dy))
    return o


def poly_mask(size, pts):
    m = Image.new('L', size, 0); ImageDraw.Draw(m).polygon(pts, fill=255); return m


def banded(size, top, bottom, split=0.55):
    """Two flat colour bands (pixel-art shading) instead of a smooth gradient."""
    w, h = size
    im = Image.new('RGBA', size, col(bottom) + (255,)); ImageDraw.Draw(im).rectangle([0, 0, w, int(h * split) - 1], fill=col(top) + (255,)); return im


def finish(img, rotate=0, s=S):
    if rotate:
        img = img.rotate(rotate, resample=Image.NEAREST, expand=True)
    return up(trim(img, 1), s)



# ------------------------------------------------------------------ 5x7 bitmap font (tiny labels)
_G = {}
def _def(ch, rows): _G[ch] = rows
_def('A', ['.###.', '#...#', '#...#', '#####', '#...#', '#...#', '#...#']); _def('B', ['####.', '#...#', '#...#', '####.', '#...#', '#...#', '####.'])
_def('C', ['.###.', '#...#', '#....', '#....', '#....', '#...#', '.###.']); _def('D', ['####.', '#...#', '#...#', '#...#', '#...#', '#...#', '####.'])
_def('E', ['#####', '#....', '#....', '####.', '#....', '#....', '#####']); _def('F', ['#####', '#....', '#....', '####.', '#....', '#....', '#....'])
_def('G', ['.####', '#....', '#....', '#..##', '#...#', '#...#', '.###.']); _def('H', ['#...#', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'])
_def('I', ['.###.', '..#..', '..#..', '..#..', '..#..', '..#..', '.###.']); _def('J', ['..###', '...#.', '...#.', '...#.', '...#.', '#..#.', '.##..'])
_def('K', ['#...#', '#..#.', '#.#..', '##...', '#.#..', '#..#.', '#...#']); _def('L', ['#....', '#....', '#....', '#....', '#....', '#....', '#####'])
_def('M', ['#...#', '##.##', '#.#.#', '#.#.#', '#...#', '#...#', '#...#']); _def('N', ['#...#', '##..#', '#.#.#', '#..##', '#...#', '#...#', '#...#'])
_def('O', ['.###.', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.']); _def('P', ['####.', '#...#', '#...#', '####.', '#....', '#....', '#....'])
_def('Q', ['.###.', '#...#', '#...#', '#...#', '#.#.#', '#..#.', '.##.#']); _def('R', ['####.', '#...#', '#...#', '####.', '#.#..', '#..#.', '#...#'])
_def('S', ['.####', '#....', '#....', '.###.', '....#', '....#', '####.']); _def('T', ['#####', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..'])
_def('U', ['#...#', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.']); _def('V', ['#...#', '#...#', '#...#', '#...#', '#...#', '.#.#.', '..#..'])
_def('W', ['#...#', '#...#', '#...#', '#.#.#', '#.#.#', '##.##', '#...#']); _def('X', ['#...#', '#...#', '.#.#.', '..#..', '.#.#.', '#...#', '#...#'])
_def('Y', ['#...#', '#...#', '.#.#.', '..#..', '..#..', '..#..', '..#..']); _def('Z', ['#####', '....#', '...#.', '..#..', '.#...', '#....', '#####'])
_def('0', ['.###.', '#...#', '#..##', '#.#.#', '##..#', '#...#', '.###.']); _def('1', ['..#..', '.##..', '..#..', '..#..', '..#..', '..#..', '.###.'])
_def('2', ['.###.', '#...#', '....#', '...#.', '..#..', '.#...', '#####']); _def('3', ['.###.', '#...#', '....#', '..##.', '....#', '#...#', '.###.'])
_def('4', ['...#.', '..##.', '.#.#.', '#..#.', '#####', '...#.', '...#.']); _def('5', ['#####', '#....', '####.', '....#', '....#', '#...#', '.###.'])
_def('6', ['.###.', '#....', '#....', '####.', '#...#', '#...#', '.###.']); _def('7', ['#####', '....#', '...#.', '..#..', '.#...', '.#...', '.#...'])
_def('8', ['.###.', '#...#', '#...#', '.###.', '#...#', '#...#', '.###.']); _def('9', ['.###.', '#...#', '#...#', '.####', '....#', '....#', '.###.'])
_def('.', ['.....', '.....', '.....', '.....', '.....', '.##..', '.##..']); _def('-', ['.....', '.....', '.....', '#####', '.....', '.....', '.....'])
_def('+', ['.....', '..#..', '..#..', '#####', '..#..', '..#..', '.....']); _def('/', ['....#', '....#', '...#.', '..#..', '.#...', '#....', '#....'])
_def('!', ['..#..', '..#..', '..#..', '..#..', '..#..', '.....', '..#..']); _def(':', ['.....', '.##..', '.##..', '.....', '.##..', '.##..', '.....'])
_def('%', ['##..#', '##..#', '...#.', '..#..', '.#...', '#..##', '#..##']); _def('?', ['.###.', '#...#', '....#', '...#.', '..#..', '.....', '..#..'])
_def('*', ['.....', '.#.#.', '..#..', '#####', '..#..', '.#.#.', '.....']); _def('=', ['.....', '.....', '#####', '.....', '#####', '.....', '.....']); _def(',', ['.....', '.....', '.....', '.....', '.##..', '..#..', '.#...'])
_def("'", ['..#..', '..#..', '.#...', '.....', '.....', '.....', '.....']); _def('(', ['...#.', '..#..', '.#...', '.#...', '.#...', '..#..', '...#.'])
_def(')', ['.#...', '..#..', '...#.', '...#.', '...#.', '..#..', '.#...']); _def('<', ['...#.', '..#..', '.#...', '#....', '.#...', '..#..', '...#.']); _def('>', ['.#...', '..#..', '...#.', '....#', '...#.', '..#..', '.#...'])
_def('_', ['.....', '.....', '.....', '.....', '.....', '.....', '#####']); _def(';', ['.....', '.##..', '.##..', '.....', '.##..', '..#..', '.#...'])
_def('[', ['.###.', '.#...', '.#...', '.#...', '.#...', '.#...', '.###.']); _def(']', ['.###.', '...#.', '...#.', '...#.', '...#.', '...#.', '.###.'])
_def('|', ['..#..', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..']); _def('#', ['.#.#.', '#####', '.#.#.', '.#.#.', '.#.#.', '#####', '.#.#.'])


def bitmap_mask(text, k=1, bold=False, spacing=1):
    """5x7 arcade-style glyphs as an L mask.  k = integer scale; bold doubles the stems."""
    adv = (6 if not bold else 7) * k + (spacing - 1)
    W = max(1, sum((3 * k if ch == ' ' else adv) for ch in text)); H = 7 * k
    m = Image.new('L', (W + 2, H), 0); px = m.load(); x = 0
    for ch in text.upper():
        if ch == ' ':
            x += 3 * k; continue
        rows = _G.get(ch, _G['?'])
        for ry, row in enumerate(rows):
            for rx, c in enumerate(row):
                if c == '#':
                    for dx in range(k):
                        for dy in range(k):
                            px[x + rx * k + dx, ry * k + dy] = 255
                            if bold:
                                px[x + rx * k + dx + k, ry * k + dy] = 255
        x += adv
    return m


# ------------------------------------------------------------------ pixel lettering
def ptext(text, px=12, face='bitter_i', fill=('cream', 'gold_l'), outline='ink', outline_px=1, extrude=None,
          shadow=True, spacing=0, wave=0, rotate=0, hi=True, logical=False):
    """1-bit text with a hard outline, optional extrusion, a hard drop shadow and two-tone fill.
    px is the font size in LOGICAL pixels (screen size = px * 3).  Returns a screen-size image
    unless logical=True."""
    depth = extrude[1] if extrude else 0
    if face == 'pixel' or face == 'pixel_b':
        bm = bitmap_mask(text, int(px), bold=(face == 'pixel_b'), spacing=1 + spacing)
        pad = outline_px + depth + 3
        W, H = bm.width + 2 * pad, bm.height + 2 * pad
        M = Image.new('L', (W, H), 0); M.paste(bm, (pad, pad))
    else:
        f = font(face, px)
        asc, desc = f.getmetrics(); th = asc + desc
        pad = outline_px + depth + 3 + abs(wave)
        per = bool(spacing or wave)
        adv = [f.getlength(c) + spacing for c in text] if per else [f.getlength(text)]
        W = int(sum(adv)) + 2 * pad + 2; H = th + 2 * pad + 2 * abs(wave)
        M = Image.new('L', (W, H), 0); d = ImageDraw.Draw(M); d.fontmode = '1'
        if per:
            x = pad
            for i, c in enumerate(text):
                d.text((x, pad + abs(wave) + (wave * math.sin(i * 0.9))), c, font=f, fill=255); x += adv[i]
        else:
            d.text((pad, pad + abs(wave)), text, font=f, fill=255)
    O = dilate(M, outline_px)
    E = O
    for i in range(1, depth + 1):
        E = ImageChops.lighter(E, ImageChops.offset(O, i, i))
    out = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    if shadow:
        sh = ImageChops.offset(E, 1, 2); out.alpha_composite(tint(sh, (4, 4, 16), 150))
    if extrude:
        out.alpha_composite(tint(E, extrude[0]))
    if outline_px:
        out.alpha_composite(tint(O, outline))
    bb = M.getbbox() or (0, 0, W, H)
    g = banded((bb[2] - bb[0], bb[3] - bb[1]), fill[0], fill[1])
    fl = Image.new('RGBA', (W, H), (0, 0, 0, 0)); fl.paste(g, (bb[0], bb[1])); fl.putalpha(M); out.alpha_composite(fl)
    if hi:
        top = ImageChops.subtract(M, ImageChops.offset(M, 0, 1)); out.alpha_composite(tint(top, mix(fill[0], 'white', .55), 255))
    if logical:
        return trim(out.rotate(rotate, resample=Image.NEAREST, expand=True) if rotate else out, 0)
    return finish(out, rotate)


def lt(*a, **k):                                 # logical-size text for building plates
    return ptext(*a, logical=True, **k)


# ------------------------------------------------------------------ icons (pixel shapes)
_ICON = {
    'bolt': lambda d, s: d.polygon([(.60 * s, .0), (.14 * s, .56 * s), (.44 * s, .56 * s), (.30 * s, 1.0 * s), (.86 * s, .36 * s), (.54 * s, .36 * s)], fill=255),
    'drop': lambda d, s: (d.ellipse([.2 * s, .4 * s, .8 * s, 1.0 * s], fill=255), d.polygon([(.5 * s, .0), (.8 * s, .6 * s), (.2 * s, .6 * s)], fill=255)),
    'flag': lambda d, s: (d.rectangle([.14 * s, .0, .28 * s, 1.0 * s], fill=255), d.polygon([(.28 * s, .02 * s), (.94 * s, .24 * s), (.28 * s, .5 * s)], fill=255)),
    'block': lambda d, s: (d.ellipse([0, 0, s, s], fill=255), d.line([(.2 * s, .8 * s), (.8 * s, .2 * s)], fill=0, width=max(2, int(.2 * s)))),
    'oil': lambda d, s: (d.ellipse([0, .66 * s, s, 1.0 * s], fill=255), d.polygon([(.5 * s, .0), (.78 * s, .46 * s), (.22 * s, .46 * s)], fill=255), d.ellipse([.22 * s, .26 * s, .78 * s, .7 * s], fill=255)),
    'speed': lambda d, s: (d.polygon([(.5 * s, .0), (1.0 * s, .96 * s), (0, .96 * s)], fill=255), d.rectangle([.44 * s, .34 * s, .56 * s, .66 * s], fill=0), d.rectangle([.44 * s, .74 * s, .56 * s, .86 * s], fill=0)),
    'shortcut': lambda d, s: d.polygon([(0, .38 * s), (.56 * s, .38 * s), (.56 * s, .1 * s), (1.0 * s, .5 * s), (.56 * s, .9 * s), (.56 * s, .62 * s), (0, .62 * s)], fill=255),
    'star': lambda d, s: d.polygon(star_points(.5 * s, .55 * s, .52 * s, .22 * s), fill=255),
}


def star_points(cx, cy, R, r, rot=-90, n=5):
    return [(cx + (R if i % 2 == 0 else r) * math.cos(math.radians(rot + i * 180 / n)), cy + (R if i % 2 == 0 else r) * math.sin(math.radians(rot + i * 180 / n))) for i in range(n * 2)]


def licon(name, size=12, color='gold', outline='navy', ow=1):
    """Icon at LOGICAL size (screen = size*3)."""
    m = Image.new('L', (size, size), 0); _ICON[name](ImageDraw.Draw(m), size - 1)
    pad = ow + 1; c = Image.new('L', (size + 2 * pad, size + 2 * pad), 0); c.paste(m, (pad, pad))
    out = Image.new('RGBA', c.size, (0, 0, 0, 0)); out.alpha_composite(tint(dilate(c, ow), outline)); out.alpha_composite(tint(c, color))
    return out


def icon(name, size=12, color='gold', outline='navy', ow=1):
    return up(licon(name, size, color, outline, ow))


# ------------------------------------------------------------------ background
_BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0


def _dither_mask(strength):
    h, w = strength.shape
    thr = np.tile(_BAYER, (h // 4 + 1, w // 4 + 1))[:h, :w]
    return strength > thr


def make_background(w=533, h=300, seed=7, sun=(0.30, 0.36)):
    """Pixel-art backdrop at LOGICAL size: dithered indigo, sunburst, argyle, graph web with a glowing route, halftone, splatter."""
    rng = random.Random(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    t = yy / (h - 1)
    c0, c1 = np.array((26, 24, 88)), np.array((54, 48, 138))
    levels = 6; q = t * (levels - 1); lo = np.floor(q); frac = q - lo
    idx = lo + _dither_mask(frac).astype(int)
    arr = (c0[None, None, :] + (c1 - c0)[None, None, :] * (idx[..., None] / (levels - 1))).astype(np.uint8)
    img = Image.fromarray(arr, 'RGB').convert('RGBA')
    ov = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    cx, cy = int(w * sun[0]), int(h * sun[1]); n = 22
    for i in range(0, n, 2):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        d.polygon([(cx, cy), (cx + 900 * math.cos(a0), cy + 900 * math.sin(a0)), (cx + 900 * math.cos(a1), cy + 900 * math.sin(a1))], fill=(255, 150, 70, 34))
    cw, ch = 40, 64
    for r in range(-1, h // (ch // 2) + 2):
        for c in range(-1, w // cw + 2):
            x = c * cw + (cw // 2 if r % 2 else 0); y = r * ch // 2
            d.polygon([(x, y - ch // 2), (x + cw // 2, y), (x, y + ch // 2), (x - cw // 2, y)], outline=(18, 16, 64, 130))
    pts = [(rng.randint(10, w - 10), rng.randint(10, h - 40)) for _ in range(34)]
    for a in pts:
        for j in sorted(range(len(pts)), key=lambda j: (pts[j][0] - a[0]) ** 2 + (pts[j][1] - a[1]) ** 2)[1:3]:
            d.line([a, pts[j]], fill=(255, 245, 218, 40), width=1)
    for a in pts:
        d.rectangle([a[0] - 1, a[1] - 1, a[0] + 1, a[1] + 1], fill=(255, 245, 218, 90))
    route = sorted(rng.sample(pts, 8), key=lambda p: p[0])
    d.line(route, fill=col('gold') + (255,), width=2)
    for p in route:
        d.ellipse([p[0] - 3, p[1] - 3, p[0] + 3, p[1] + 3], fill=col('gold') + (255,), outline=col('navy') + (255,))
    for (hx, hy, R) in ((w, h, 240), (0, 0, 170)):                       # halftone dots
        for gy in range(0, h, 6):
            for gx in range(0, w, 6):
                dist = math.hypot(gx - hx, gy - hy)
                if dist < R:
                    r = int(round(2.6 * (1 - dist / R) ** 0.9))
                    if r >= 1:
                        d.ellipse([gx - r + 1, gy - r + 1, gx + r - 1, gy + r - 1], fill=col('pink') + (140,))
    for (sx, sy) in ((w * .02, h * .80), (w * .55, h * .02), (w * .97, h * .35), (w * .70, h * .86)):   # splatter
        for _ in range(14):
            ang = rng.uniform(0, 6.28); dist = rng.uniform(0, 48); r = max(1, int(rng.uniform(1, 5) * (1.5 - dist / 48)))
            x, y = sx + dist * math.cos(ang), sy + dist * math.sin(ang)
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 245, 218, 200))
    img.alpha_composite(ov)
    v = (((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / 2
    dark = _dither_mask(np.clip((v - 0.38) * 1.6, 0, 1))
    shade = Image.new('RGBA', (w, h), (6, 6, 26, 0)); shade.putalpha(Image.fromarray((dark * 170).astype(np.uint8), 'L')); img.alpha_composite(shade)
    return up(img)


def checker_strip(w, h, cell=3, a='white', b='navy'):
    im = Image.new('RGBA', (w, h), col(a) + (255,)); d = ImageDraw.Draw(im)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            if ((x // cell) + (y // cell)) % 2:
                d.rectangle([x, y, x + cell - 1, y + cell - 1], fill=col(b) + (255,))
    return im


# ------------------------------------------------------------------ plates
def _plate(w, h, k, body_top, body_bot, border, border_w=1, shadow=True, pad=5, glow=None, split=0.55):
    """Slanted parallelogram plate: hard shadow, outline, two-band body, 1px top highlight.  Logical size."""
    cw, ch = w + 2 * pad, h + 2 * pad
    pts = [(pad + k, pad), (pad + w - 1, pad), (pad + w - 1 - k, pad + h - 1), (pad, pad + h - 1)]
    m = poly_mask((cw, ch), pts)
    out = Image.new('RGBA', (cw, ch), (0, 0, 0, 0))
    if glow:
        out.alpha_composite(tint(dilate(m, border_w + 2), glow, 150))
    if shadow:
        out.alpha_composite(tint(ImageChops.offset(dilate(m, border_w), 2, 2), (4, 4, 16), 170))
    out.alpha_composite(tint(dilate(m, border_w), border))
    body = banded((cw, ch), body_top, body_bot, split=0.5 + (pad / ch) * 0.0 + 0.05); layer = Image.new('RGBA', (cw, ch), (0, 0, 0, 0))
    y0 = pad; hh = h
    band = Image.new('RGBA', (cw, ch), col(body_bot) + (255,)); ImageDraw.Draw(band).rectangle([0, 0, cw, y0 + int(hh * split) - 1], fill=col(body_top) + (255,))
    layer.paste(band, (0, 0)); layer.putalpha(m); out.alpha_composite(layer)
    hl = ImageChops.subtract(m, ImageChops.offset(m, 0, 1)); out.alpha_composite(tint(hl, mix(body_top, 'white', .55)))
    return out, m, pts


# ------------------------------------------------------------------ menu pieces
def menu_bar(label, color, color_d, selected=False, w=190, h=22, tilt=-3.0, sub=None):
    k = h // 3 + 1
    top = color if selected else mix(color, 'ink', .22)
    out, m, pts = _plate(w, h, k, top, color_d, 'white' if selected else 'ink', border_w=2 if selected else 1, glow='pink_l' if selected else None, pad=7)
    # halftone dots on the right third
    dots = Image.new('RGBA', out.size, (0, 0, 0, 0)); dd = ImageDraw.Draw(dots)
    x0 = out.width * 0.58
    for y in range(7, 7 + h):
        for x in range(int(x0), out.width - 7):
            gx = (x - int(x0)) / (out.width - 7 - x0)
            if (x % 3 == 0 and y % 3 == 0 and gx > 0.1) or (gx > .55 and (x + y) % 3 == 1 and x % 3 == 1 and y % 3 == 1):
                dd.point((x, y), fill=(255, 255, 255, 90 if selected else 50))
    dots.putalpha(ImageChops.multiply(dots.getchannel('A'), m)); out.alpha_composite(dots)
    px = 15 if selected else 13
    txt = lt(label, px, 'bitter_i', ('white', 'cream') if selected else ('cream', 'gold_l'), 'pink_d' if selected else 'ink', 1, extrude=(color_d, 1) if selected else None)
    lput(out, txt, k + 11, out.height // 2, 'cl')
    if sub:
        lput(out, lt(sub, 1, 'pixel_b', ('gold_l', 'gold'), 'ink', 1, shadow=False, hi=False), out.width - 12, out.height // 2 + 4, 'cr')
    return finish(out, tilt)


def keycap(text, h=11):
    t = lt(text, 1, 'pixel_b', ('ink', 'ink'), 'cream', 0, shadow=False, hi=False)
    w = t.width + 6
    im = Image.new('RGBA', (w + 2, h + 2), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rectangle([0, 2, w + 1, h + 1], fill=col('gold_d')); d.rectangle([0, 0, w + 1, h - 1], fill=col('ink')); d.rectangle([1, 1, w, h - 2], fill=col('cream'))
    for p in ((0, 0), (w + 1, 0)): d.point(p, fill=(0, 0, 0, 0))
    lput(im, tint(t.getchannel('A'), 'ink'), im.width // 2, (h) // 2, 'c')
    return im


def footer_bar(w=233, h=17, hints=(), tip=10):
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    pts = [(0, 0), (w - tip, 0), (w - 1, h // 2), (w - tip, h - 1), (0, h - 1)]
    d.polygon(pts, fill=col('ink')); d.polygon([(1, 1), (w - tip - 1, 1), (w - 3, h // 2), (w - tip - 1, h - 2), (1, h - 2)], fill=col('gold'))
    d.rectangle([1, h - 5, w - tip - 2, h - 2], fill=col('gold_d'))
    im.alpha_composite(checker_strip(12, h, 3)); x = 17
    for key, what in hints:
        kc = keycap(key); lput(im, kc, x, h // 2 - 1, 'cl'); x += kc.width + 3
        tx = lt(what, 1, 'pixel_b', ('ink', 'ink'), 'gold', 0, shadow=False, hi=False); lput(im, tint(tx.getchannel('A'), 'ink'), x, h // 2 - 1, 'cl'); x += tx.width + 9
    return up(im)


def description_strip(w, h, title, text):
    im = Image.new('RGBA', (w, h), (8, 9, 26, 232)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w, 0], fill=col('gold')); d.rectangle([0, h - 1, w, h - 1], fill=col('pink'))
    t = lt(title, 12, 'bitter_i', ('gold_l', 'gold'), 'ink', 1)
    b = lt(text, 1, 'pixel', ('cream', 'cream'), 'ink', 0, shadow=False, hi=False)
    x = (w - (t.width + 8 + b.width)) // 2
    lput(im, t, x, h // 2, 'cl'); lput(im, b, x + t.width + 8, h // 2, 'cl')
    return up(im)


# ------------------------------------------------------------------ sprites
def sprite(name, row, col_i, scale=3, outline='navy', assets=None):
    """One animation frame from an 880x1152 sheet (80x64 cells), cropped, 1px outlined, scaled with nearest-neighbour."""
    for base in ([assets] if assets else []) + [paths.SPRITES, paths.ASSETS]:
        p = os.path.join(base, f'{name}.png')
        if os.path.exists(p):
            sheet = Image.open(p).convert('RGBA'); break
    else:
        raise FileNotFoundError(name)
    fr = trim(sheet.crop((col_i * 80, row * 64, col_i * 80 + 80, row * 64 + 64)))
    pad = 2; canvas = Image.new('RGBA', (fr.width + 2 * pad, fr.height + 2 * pad), (0, 0, 0, 0)); canvas.paste(fr, (pad, pad))
    al = canvas.getchannel('A').point(lambda v: 255 if v > 20 else 0)
    out = Image.new('RGBA', canvas.size, (0, 0, 0, 0)); out.alpha_composite(tint(dilate(al, 1), outline)); out.alpha_composite(canvas)
    return out.resize((out.width * scale, out.height * scale), Image.NEAREST)


# ------------------------------------------------------------------ in-game text pieces
def nameplate(text, color='teal', color_d='teal_d', you=False, rank=None, bob=0):
    """Pennant above a racer.  you = gold plate + bobbing chevron."""
    if you:
        color, color_d = 'gold', 'gold_d'
    t = lt(text, 1, 'pixel_b', ('white', 'cream'), 'ink', 1, shadow=False, hi=False)
    k = 3; lw = t.width + 2 * k + 6 + (11 if rank else 0); lh = t.height + 5
    out, m, pts = _plate(lw, lh, k, color, color_d, 'ink', pad=4)
    cx = out.width // 2
    d = ImageDraw.Draw(out); ty = 4 + lh
    d.polygon([(cx - 3, ty), (cx + 3, ty), (cx, ty + 3)], fill=col(color_d), outline=col('ink'))
    lput(out, t, cx + (6 if rank else 0), 4 + lh // 2, 'c')
    if rank:
        d.ellipse([4, 4 + lh // 2 - 5, 14, 4 + lh // 2 + 5], fill=col('cream'), outline=col('ink'))
        rt = lt(str(rank), 1, 'pixel', ('ink', 'ink'), 'cream', 0, shadow=False, hi=False); lput(out, tint(rt.getchannel('A'), 'ink'), 9, 4 + lh // 2, 'c')
    if you:
        full = Image.new('RGBA', (out.width, out.height + 9), (0, 0, 0, 0)); full.alpha_composite(out, (0, 9))
        cd = ImageDraw.Draw(full); mid = out.width // 2; yy = 1 + bob // S
        cd.polygon([(mid - 4, yy), (mid + 4, yy), (mid, yy + 5)], fill=col('ink')); cd.polygon([(mid - 2, yy + 1), (mid + 2, yy + 1), (mid, yy + 3)], fill=col('gold_l'))
        return up(trim(full))
    return finish(out)


_TOAST = {'block': ('red', 'red_d', 'block', 'ROAD BLOCKED'), 'oil': ('purple', 'purple_d', 'oil', 'OIL SPILL'),
          'speed': ('gold', 'gold_d', 'speed', 'SPEED LIMIT'), 'shortcut': ('teal', 'teal_d', 'shortcut', 'SHORTCUT'),
          'fuel': ('blue', 'blue_d', 'drop', 'FUEL STATION'), 'nitro': ('orange', 'orange_d', 'bolt', 'NITRO PICKUP')}


def toast(kind, detail='', title=None, w=132, h=19, style=None):
    """The race notification plate.  style = (colour, dark colour, icon, default title) overrides the hazard kinds."""
    c, cd, ic, default = style or _TOAST[kind]
    out, m, pts = _plate(w, h, 6, (26, 28, 70), (10, 11, 34), 'ink', pad=4)
    st = poly_mask(out.size, [(4 + 6, 4), (4 + 34, 4), (4 + 34 - 6, 4 + h - 1), (4, 4 + h - 1)])
    stripe = Image.new('RGBA', out.size, (0, 0, 0, 0)); stripe.paste(Image.new('RGBA', out.size, col(c) + (255,)), mask=ImageChops.multiply(st, m)); out.alpha_composite(stripe)
    lput(out, licon(ic, 11, 'cream', 'ink', 1), 4 + 14, 4 + h // 2, 'c')
    t = lt(title or default, 11, 'bitter_i', ('white', 'cream'), 'ink', 1, extrude=(cd, 1), hi=False)
    lput(out, t, 4 + 36, 4 + h // 2 - (3 if detail else 0), 'cl')
    if detail:
        lput(out, lt(detail.upper(), 1, 'pixel_b', (c, c), 'ink', 1, shadow=False, hi=False), 4 + 37, 4 + h // 2 + 6, 'cl')
    return finish(out)


_POP = {'gain': ('lime', 'teal', 'lime_d'), 'nitro': ('gold_l', 'orange', 'orange_d'), 'bad': ('pink_l', 'red', 'red_d'), 'info': ('white', 'gold_l', 'indigo')}


def pop_text(text, kind='gain', px=18, rotate=-6):
    top, bot, ext = _POP[kind]
    return ptext(text, px, 'bitter_i', (top, bot), 'ink', 2, extrude=(ext, 2), spacing=2, wave=1, rotate=rotate)


def banner(text, sub=None, color='gold', color_d='gold_d', w=None, rotate=0):
    t = lt(text, 16, 'bitter_i', ('white', 'cream'), 'ink', 1, extrude=(color_d, 2), spacing=1)
    lw = w or t.width + 50; lh = 28; pad = 5
    pts = [(pad, pad), (pad + lw - 1, pad), (pad + lw - 10, pad + lh // 2), (pad + lw - 1, pad + lh - 1), (pad, pad + lh - 1), (pad + 10, pad + lh // 2)]
    m = poly_mask((lw + 2 * pad, lh + 2 * pad), pts)
    out = Image.new('RGBA', m.size, (0, 0, 0, 0))
    out.alpha_composite(tint(ImageChops.offset(dilate(m, 2), 2, 2), (4, 4, 16), 170)); out.alpha_composite(tint(dilate(m, 2), 'ink'))
    band = Image.new('RGBA', m.size, col(color_d) + (255,)); ImageDraw.Draw(band).rectangle([0, 0, m.width, pad + int(lh * .55)], fill=col(color) + (255,))
    band.putalpha(m); out.alpha_composite(band); out.alpha_composite(tint(ImageChops.subtract(m, ImageChops.offset(m, 0, 1)), mix(color, 'white', .6)))
    lput(out, t, out.width // 2, out.height // 2 - (3 if sub else 0))
    if sub:
        lput(out, lt(sub, 1, 'pixel_b', ('cream', 'cream'), 'ink', 1, shadow=False, hi=False), out.width // 2, out.height // 2 + 9)
    return finish(out, rotate)


def countdown(text='GO!'):
    return ptext(text, 70, 'bitter', ('gold_l', 'orange'), 'ink', 4, extrude=('pink_d', 7), rotate=-8)


def hud_panel(lap, laps, seconds, fuel, nitro, nitro_max=3, w=118, h=50):
    out, m, pts = _plate(w, h, 7, (24, 26, 68), (9, 10, 32), 'gold', border_w=2, pad=5, split=0.5)
    inner = Image.new('RGBA', out.size, (0, 0, 0, 0)); id_ = ImageDraw.Draw(inner)
    lbl = lambda s, x, y: lput(out, lt(s, 1, 'pixel_b', ('gold', 'gold'), 'ink', 1, shadow=False, hi=False), x, y, 'cl')
    lbl('LAP', 16, 14); lbl('TIME', 66, 14)
    lput(out, lt(str(lap), 17, 'bitter', ('white', 'cream'), 'ink', 1), 28, 25, 'cl')
    lput(out, lt(f'/{laps}', 10, 'bitter', ('gold_l', 'gold'), 'ink', 1), 40, 28, 'cl')
    lput(out, lt(f'{seconds:.1f}', 15, 'bitter', ('white', 'cream'), 'ink', 1), 66, 25, 'cl')
    lput(out, licon('drop', 9, 'blue', 'ink', 1), 15, 38, 'c')
    segs = 12; c = ('lime', 'lime_d') if fuel > .5 else (('gold', 'gold_d') if fuel > .25 else ('red', 'red_d'))
    d = ImageDraw.Draw(out)
    for i in range(segs):
        on = (i + 0.5) / segs <= fuel; x = 23 + i * 7
        d.rectangle([x - 1, 33, x + 5, 41], fill=col('ink')); d.rectangle([x, 34, x + 4, 40], fill=col(c[1]) if on else (36, 38, 80))
        if on: d.rectangle([x, 34, x + 4, 36], fill=col(c[0]))
    for i in range(nitro_max):
        lput(out, licon('bolt', 9, 'orange' if i < nitro else (50, 52, 100), 'ink', 1), 17 + i * 12, 46, 'c')
    lput(out, lt('NITRO', 1, 'pixel_b', ('orange', 'orange'), 'ink', 1, shadow=False, hi=False), 54, 46, 'cl')
    return finish(out)


def sfx(text='ゴ', px=34, color=('pink_l', 'pink'), rotate=0):
    """Menacing katakana sound effect (ゴ), rendered 1-bit from Noto Sans CJK JP Black if it is installed."""
    for p in ('/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc', os.path.join(paths.FONTS, 'NotoSansCJK-Black.ttc'),
              'C:/Windows/Fonts/YuGothB.ttc', 'C:/Windows/Fonts/meiryob.ttc', '/System/Library/Fonts/ヒラギノ角ゴシック W8.ttc'):
        if os.path.exists(p):
            f = ImageFont.truetype(p, px)
            M = Image.new('L', (px * len(text) + 16, px + 16), 0); d = ImageDraw.Draw(M); d.fontmode = '1'; d.text((8, 6), text, font=f, fill=255)
            O = dilate(M, 2); out = Image.new('RGBA', M.size, (0, 0, 0, 0))
            out.alpha_composite(tint(ImageChops.offset(O, 2, 2), (4, 4, 16), 160)); out.alpha_composite(tint(O, 'ink'))
            g = banded(M.size, color[0], color[1]); gl = Image.new('RGBA', M.size, (0, 0, 0, 0)); gl.paste(g, (0, 0)); gl.putalpha(M); out.alpha_composite(gl)
            return finish(out, rotate)
    return Image.new('RGBA', (1, 1), (0, 0, 0, 0))
