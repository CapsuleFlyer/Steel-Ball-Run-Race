"""The nitro cut-in: a slanted banner with a sharp, vivid close-up of the boosting rider's eyes.
Pure Pillow + numpy, no Tkinter. To check all four without playing a race:

    python -m src.ui.cutin            (writes cutin_<rider>.png into the current folder)

The portraits are pixel art saved as small JPEGs (one art pixel = 4 x 4 image pixels), so enlarging them
directly looks blurry and blocky with compression noise. Instead:
    1. read one clean colour per art pixel, recovering the original artwork;
    2. enlarge that with hard edges, so every art pixel is a razor-sharp block;
    3. boost the colours and add a bloom, a speed-line backdrop and a rim light.
Only effects are added: the face itself is the artwork in the portrait file.
A large portrait (600 px wide or more) is treated as normal high-resolution art and only cropped and graded.
"""
from __future__ import annotations
import math, os, random
from functools import lru_cache
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter
from src import paths

PITCH = 4                     # image pixels per art pixel in the portrait files
VIEW = 0.80                   # fraction of the portrait width across the banner: smaller = more zoom
ASPECT = 3.6                  # banner width / height
SKEW = 0.55                   # slant: horizontal shift as a fraction of the banner height
SUPER = 2                     # drawn at 2x, then shrunk, for smooth edges
KEY_TOLERANCE = 56            # how close to the corner colour counts as portrait backdrop

# grid: where the art-pixel grid starts in the file. eyes: the two eye centres, as fractions of the portrait.
RIDERS = {
    'johnny':   dict(grid=(3.35, 2.58), eyes=((0.427, 0.567), (0.635, 0.567)), back=(255, 196, 0)),
    'gyro':     dict(grid=(2, 3),       eyes=((0.490, 0.480), (0.698, 0.480)), back=(0, 214, 170)),
    'diego':    dict(grid=(2, 3),       eyes=((0.330, 0.531), (0.543, 0.531)), back=(96, 220, 20)),
    'hotpants': dict(grid=(3, 2),       eyes=((0.509, 0.522), (0.711, 0.522)), back=(255, 54, 150)),
}
HD_WIDTH = 600                # portraits at least this wide are not treated as pixel art
INK = (16, 8, 18)


def find_portrait(rider, folders=None):
    """Path of the rider's portrait, or None. Accepts names like 'diego_potrait.jpg' or 'Hot Pants.png'."""
    for folder in folders or paths.PORTRAIT_FOLDERS:
        if not os.path.isdir(folder): continue
        for name in sorted(os.listdir(folder)):
            stem, ext = os.path.splitext(name)
            plain = ''.join(c for c in stem.lower() if c.isalnum())
            if ext.lower() in ('.png', '.jpg', '.jpeg', '.webp') and plain.startswith(rider):
                return os.path.join(folder, name)
    return None


# ---------------------------------------------------------------- 1. recover the pixel art
def recover_art(img, grid):
    """(height, width, 3) array with one colour per art pixel: the median of the middle of each block,
    which ignores the JPEG blur along block edges."""
    a = np.asarray(img.convert('RGB'), float)

    def spans(length, start):
        s = start % PITCH - PITCH
        while s + PITCH/2 < length:
            if s + PITCH/2 >= 0:
                lo = min(length-1, max(0, int(s+1.5)))
                yield slice(lo, max(lo+1, min(length, int(s+PITCH-0.5))))
            s += PITCH
    xs, ys = list(spans(a.shape[1], grid[0])), list(spans(a.shape[0], grid[1]))
    return np.array([[np.median(a[y, x].reshape(-1, 3), axis=0) for x in xs] for y in ys])


def cut_backdrop(art):
    """Alpha array: 0 for the flat backdrop connected to the border, 255 for the rider."""
    h, w = art.shape[:2]
    near = np.sum((art-art[0, 0])**2, axis=2) <= KEY_TOLERANCE**2
    alpha = np.full((h, w), 255, np.uint8)
    todo = [(y, x) for y in range(h) for x in range(w) if y in (0, h-1) or x in (0, w-1)]
    while todo:
        y, x = todo.pop()
        if 0 <= y < h and 0 <= x < w and alpha[y, x] and near[y, x]:
            alpha[y, x] = 0
            todo += [(y+1, x), (y-1, x), (y, x+1), (y, x-1)]
    return alpha


# ---------------------------------------------------------------- 2. enlarge with hard edges
def enlarge(pixels, box, size):
    """The rectangle `box` of an RGBA image (in its own pixels) at `size`, keeping pixel edges hard:
    a whole-number nearest-neighbour blow-up at least as big as needed, then an area-average shrink."""
    unit = size[0]/(box[2]-box[0])
    k = max(1, math.ceil(unit))
    x0, y0 = math.floor(box[0])-1, math.floor(box[1])-1
    part = pixels.crop((x0, y0, math.ceil(box[2])+1, math.ceil(box[3])+1))
    big = part.resize((part.width*k, part.height*k), Image.NEAREST)
    return big.resize(size, Image.BOX, box=tuple((v-o)*k for v, o in zip(box, (x0, y0, x0, y0))))


# ---------------------------------------------------------------- 4. backdrop, grade and frame
def _mix(a, b, t):
    return tuple(int(x+(y-x)*t) for x, y in zip(a, b))


def speed_lines(size, colour, seed):
    """Burst of speed lines on a vivid gradient."""
    w, h = size
    y = np.linspace(0, 1, h)[:, None, None]
    light = np.array(_mix(colour, (255, 255, 255), 0.35), float); dark = np.array(_mix(colour, (50, 0, 80), 0.45), float)
    img = Image.fromarray(np.broadcast_to(light+(dark-light)*y, (h, w, 3)).astype(np.uint8), 'RGB')
    d = ImageDraw.Draw(img); rng = random.Random(seed)
    for i in range(150):
        a = rng.uniform(0, 2*math.pi); spread = rng.uniform(0.004, 0.018)
        point = lambda ang, k: (w/2+math.cos(ang)*w*k, h/2+math.sin(ang)*w*k*0.45)
        d.polygon([point(a, rng.uniform(0.2, 0.42)), point(a-spread, 0.9), point(a+spread, 0.9)],
                  fill=(255, 255, 255) if i % 3 else _mix(colour, INK, 0.5))
    return img


def closeup(img, rider, size):
    """The finished eye close-up of `size`, with the point between the eyes in the middle."""
    info = RIDERS[rider]
    (lx, ly), (rx, ry) = info['eyes']
    pixel_art = img.width < HD_WIDTH
    if pixel_art:
        art = recover_art(img, info['grid'])
        rgba = np.dstack([art.round().astype(np.uint8), cut_backdrop(art)])
        source = Image.fromarray(rgba, 'RGBA')
    else:
        source = img.convert('RGBA')
    cx, cy = (lx+rx)/2*source.width, (ly+ry)/2*source.height
    # zoom by VIEW, but never so wide that the portrait's own side edge would show inside the banner
    reach = min(cx, source.width-cx)
    view_w = min(VIEW*source.width, 2*reach)
    view_h = view_w*size[1]/size[0]
    box = (cx-view_w/2, cy-view_h/2, cx+view_w/2, cy+view_h/2)
    if pixel_art:
        layer = enlarge(source, box, size)
    else:
        layer = source.resize(size, Image.LANCZOS, box=box)
    solid = layer.getchannel('A')
    unit = size[1]/10                                    # effect size, about one art pixel
    face = layer.convert('RGB')
    face = ImageEnhance.Color(face).enhance(1.6)
    face = ImageEnhance.Contrast(face).enhance(1.12)
    bright = face.point(lambda v: max(0, v-196)*3)       # bloom: eye whites and highlights glow
    face = ImageChops.screen(face, bright.filter(ImageFilter.GaussianBlur(unit*0.35)).point(lambda v: v//3))
    out = speed_lines(size, info['back'], len(rider))
    halo = solid.filter(ImageFilter.GaussianBlur(unit*0.4)).point(lambda v: min(255, v*2))
    out.paste((255, 255, 255), (0, 0), halo)             # glow round the rider
    out.paste(face, (0, 0), solid)
    rim = ImageChops.subtract(solid, ImageChops.offset(solid, round(unit*0.2), round(unit*0.2)))
    out.paste(_mix(info['back'], (255, 255, 255), 0.6), (0, 0), rim.point(lambda v: v*3//4))
    x = np.abs(np.linspace(-1, 1, size[0]))[None, :]     # colour wash at both ends pulls the eye to the middle
    wash = np.clip((x-0.66)/0.34, 0, 1)*185*np.ones((size[1], 1))
    tint = Image.new('RGB', size, info['back'])
    out.paste(ImageChops.screen(out, tint), (0, 0), Image.fromarray(wash.astype(np.uint8)))
    streak = Image.new('L', size, 0); d = ImageDraw.Draw(streak); rng = random.Random(len(rider)*7)
    for _ in range(26):                                  # a few fast streaks over the two ends
        y = rng.uniform(0, size[1]); length = rng.uniform(0.07, 0.2)*size[0]; thick = rng.uniform(0.04, 0.12)*unit
        start = 0 if rng.random() < 0.5 else size[0]
        d.polygon([(start, y-thick), (start+(length if start == 0 else -length), y), (start, y+thick)], fill=220)
    out.paste((255, 255, 255), (0, 0), streak)
    return out


def _slant(w, h, skew, inset=0):
    return [(skew+inset, inset), (w-1-inset, inset), (w-1-skew-inset, h-1-inset), (inset, h-1-inset)]


@lru_cache(maxsize=16)
def banner(rider, width, height=None):
    """RGBA banner `width` pixels wide (and `height` tall, or ASPECT-shaped when not given).
    Without a portrait it shows only the speed lines."""
    info = RIDERS[rider]
    w = width*SUPER; h = height*SUPER if height else round(w/ASPECT); skew = round(h*SKEW)
    ink, white = INK+(255,), (255, 255, 255, 255)
    edge, line = max(2, h//22), max(2, h//40)
    path = find_portrait(rider)
    if path:
        with Image.open(path) as im: face = closeup(im, rider, (w, h))
    else:
        face = speed_lines((w, h), info['back'], len(rider))
    out = Image.new('RGBA', (w, h), (0, 0, 0, 0)); od = ImageDraw.Draw(out)
    od.polygon(_slant(w, h, skew), fill=ink)
    od.polygon(_slant(w, h, skew, line), fill=white)
    inner = Image.new('L', (w, h), 0)
    ImageDraw.Draw(inner).polygon(_slant(w, h, skew, line+edge), fill=255)
    out.paste(face, (0, 0), inner)
    od.line(_slant(w, h, skew, line+edge)+[_slant(w, h, skew, line+edge)[0]], fill=ink, width=line)
    return out.resize((width, height or round(h/SUPER)), Image.LANCZOS)


if __name__ == '__main__':
    for name in RIDERS:
        banner(name, 1260).save(f'cutin_{name}.png'); print('wrote', f'cutin_{name}.png', find_portrait(name) or '(no portrait found)')
