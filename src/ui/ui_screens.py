"""Glue between ui_theme (artwork, returns PIL images) and the Tk game: caching,
scaling, screen layouts and the text for each piece.  No Tk windows are made here.

ui_theme draws on a grid of ui.S (3) screen pixels per art pixel.  Everything here
builds its own pieces on the same grid, and only rescales in steps that keep each
art pixel a whole number of screen pixels."""
from functools import lru_cache
from PIL import Image, ImageDraw, ImageTk
from src.ui import ui_theme as ui
from src.ui import sprites

S = ui.S


def hexc(name):
    return '#%02x%02x%02x' % ui.col(name)


def snap(scale, least=1):
    """Nearest usable scale: art pixels become 1, 2, 3 ... screen pixels."""
    return max(least, round(scale * S)) / S


# ------------------------------------------------------------------ cached artwork
@lru_cache(maxsize=4)
def background(w, h):
    return ui.make_background(-(-w // S), -(-h // S)).crop((0, 0, w, h))


@lru_cache(maxsize=128)
def bar(label, colour, selected, sub=None):
    return ui.menu_bar(label, colour, colour + '_d', selected, sub=sub)


@lru_cache(maxsize=8)
def countdown(text):
    return ui.countdown(text)


@lru_cache(maxsize=64)
def banner(text, sub=None, colour='gold'):
    return ui.banner(text, sub, colour, colour + '_d')


@lru_cache(maxsize=128)
def toast(kind, detail, title):
    return ui.toast(kind, detail, title)


@lru_cache(maxsize=32)
def pop(text, kind):
    return ui.pop_text(text, kind)


@lru_cache(maxsize=256)
def nameplate(name, colour, you, rank, bob):
    return ui.nameplate(name, colour, colour + '_d', you=you, rank=rank, bob=bob)


@lru_cache(maxsize=64)
def title(text, px, rotate=0):
    """Big heading.  px is in art pixels (screen size = px * 3)."""
    return ui.ptext(text, px, 'bitter_i', ('white', 'gold_l'), 'ink', 1 if px < 18 else 2,
                    extrude=('pink_d', 1 if px < 18 else 2), spacing=1, rotate=rotate)


def _small(text, colour='cream'):
    """Small bitmap-font text, at art resolution."""
    return ui.lt(text, 1, 'pixel', (colour, colour), 'ink', 1, shadow=False, hi=False)


@lru_cache(maxsize=64)
def label(text, colour='cream'):
    return ui.up(_small(text, colour))


@lru_cache(maxsize=32)
def footer(w, scale, hints):
    return ui.footer_bar(-(-int(w / scale) // S), 17, hints)


@lru_cache(maxsize=32)
def strip(w, scale, head, text):
    return ui.description_strip(-(-int(w / scale) // S), 17, head, text)


@lru_cache(maxsize=64)
def hero(name, frame, scale):
    """One idle frame of a rider.  Cropped from the full cell so the animation does not jitter."""
    cell = sprites.load(name)[('idle', 'right')]
    img = cell[frame % len(cell)]
    boxes = [f.getbbox() for f in cell]
    box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    img = img.crop(box)
    pad = Image.new('RGBA', (img.width + 6, img.height + 6), (0, 0, 0, 0)); pad.paste(img, (3, 3))
    alpha = pad.getchannel('A').point(lambda v: 255 if v > 20 else 0)
    out = Image.new('RGBA', pad.size, (0, 0, 0, 0))
    out.alpha_composite(ui.tint(ui.dilate(alpha, 1), 'navy')); out.alpha_composite(pad)
    return out.resize((out.width * scale, out.height * scale), Image.NEAREST)


class Photos:
    """Keeps one Tk image per (piece, scale).  Tk drops images that are not referenced.
    Only give it cached pieces; changing ones (the HUD) go through Latest."""
    def __init__(self):
        self.store = {}

    def __call__(self, img, scale=1.0):
        key = (id(img), round(scale, 3))
        if key not in self.store:
            self.store[key] = (img, to_tk(img, scale))                # keeping img keeps id() unique
        return self.store[key][1]


class Latest:
    """One Tk image that is redrawn only when its key changes, so old ones are freed."""
    def __init__(self):
        self.key = self.photo = None

    def __call__(self, key, make, scale):
        if key != self.key:
            self.key, self.photo = key, to_tk(make(), scale)
        return self.photo


def to_tk(img, scale):
    if abs(scale - 1) > .001:
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.NEAREST)
    return ImageTk.PhotoImage(img)


# ------------------------------------------------------------------ composed pieces
def _panel(w, h):
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, h - 1], fill=ui.col('ink') + (255,))
    d.rectangle([1, 1, w - 2, h - 2], fill=ui.col('gold') + (255,))
    d.rectangle([3, 3, w - 4, h - 4], fill=ui.col('ink') + (236,))
    return img


@lru_cache(maxsize=16)
def info_board(rows, w=200):
    """Poster panel, w in art pixels.  rows = ((left text, right text, colour name), ...)"""
    row_h = 13
    img = _panel(w, 12 + row_h * len(rows))
    for i, (left, right, colour) in enumerate(rows):
        y = 6 + row_h * i + row_h // 2
        if left:
            ui.lput(img, _small(left, colour), 9, y, 'cl')
        if right:
            ui.lput(img, _small(right), w - 9, y, 'cr')
    return ui.up(img)


@lru_cache(maxsize=1)
def controls_board(w=200):
    """The 'get ready' panel: key caps and what they do."""
    rows = [('WASD / ARROWS', 'HOLD TO RIDE'), ('Q / E', 'PICK A ROAD'), ('SPACE', 'NITRO'),
            ('R', 'REFUEL / PIT'), ('ESC', 'PAUSE')]
    img = _panel(w, 16 * len(rows) + 10)
    for i, (key, what) in enumerate(rows):
        y = 5 + 16 * i + 8
        ui.lput(img, ui.keycap(key), 103, y, 'cr')
        ui.lput(img, _small(what), 110, y, 'cl')
    return ui.up(img)


# ------------------------------------------------------------------ event messages
_EVENTS = {   # engine label: (toast kind, title when it starts, title when it ends)
    'Road blocked': ('block', 'ROAD BLOCKED', 'ROAD REOPENED'),
    'Shortcut closed': ('shortcut', 'SHORTCUT CLOSED', 'SHORTCUT OPEN'),
    'Oil spill': ('oil', 'OIL SPILL', 'OIL CLEARED'),
    'Speed limit': ('speed', 'SPEED LIMIT', 'LIMIT LIFTED'),
    'Fuel station closed': ('fuel', 'STATION CLOSED', 'STATION OPEN'),
    'Nitro booster': ('nitro', 'NITRO BOOSTER', 'BOOSTER GONE'),
}


def parse_event(message):
    """(kind, title, detail) for a race-event message, or None for other messages."""
    for name, (kind, start, end) in _EVENTS.items():
        if message.startswith(name + ': '):
            where = message.split(': ', 1)[1].replace('station/pickup', 'stop')
            return kind, start, where
        if message.startswith(name + ' over ('):
            target = message[message.index('(') + 1:-1]
            where = ('stop ' if kind in ('fuel', 'nitro') else 'road ') + target
            return kind, end, where
    return None


POPS = {'nitro': ('NITRO!', 'nitro'), 'pickup': ('+1 NITRO', 'gain'), 'fuel': ('REFUELLED!', 'gain'),
        'low': ('LOW FUEL!', 'bad'), 'lap': ('FINAL LAP!', 'info')}
