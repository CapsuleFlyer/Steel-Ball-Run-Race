"""Art for the race sidebar and the full-screen pages: rider cards, header, event banners, progress strip, buttons.

Everything is drawn at LOGICAL resolution (one logical pixel = one art pixel, like ui_theme) and returned as an RGBA
image; the Tk side scales it up by a whole number (nearest neighbour) so every art pixel stays a hard block.
Only the game's own faces are used: Bitter Black Italic in 1-bit mode for big text, the 5x7 bitmap font for small text.
No Tkinter in this file.
"""
from __future__ import annotations
from functools import lru_cache
from PIL import Image, ImageChops, ImageDraw
from src.ui import portraits, ui_theme as ui

RIDER_COLOUR = ('gold', 'teal', 'green', 'pink')                  # rider id -> palette name (0 = you)
RIDER_DARK = ((138, 92, 8), ui.PAL['teal_d'], ui.PAL['green_d'], ui.PAL['pink_d'])   # card bodies
RIDER_MID = ((178, 122, 14), (14, 122, 130), (30, 130, 52), (190, 34, 106))           # top band of the body
NAMES = ('YOU', 'GYRO', 'DIEGO', 'HOT PANTS')


def col(c):
    return ui.col(c)


def pix(text, colour='cream', bold=False):
    """Small bitmap text with a 1px ink outline."""
    return ui.lt(str(text).upper(), 1, 'pixel_b' if bold else 'pixel', (colour, colour), 'ink', 1, shadow=False, hi=False)


def big(text, px=11, fill=('white', 'cream'), extrude=None, outline='ink', ow=1):
    """Bitter Black Italic text, 1-bit, outlined, logical size."""
    return ui.lt(str(text).upper(), px, 'bitter_i', fill, outline, ow, extrude=extrude, hi=False, shadow=bool(extrude) or False)


def put(base, img, x, y, anchor='tl'):
    ui.lput(base, img, int(x), int(y), anchor)


def alpha_text(text, colour):
    """Bitmap text in one flat colour with no outline (for dark-on-bright labels)."""
    t = ui.lt(str(text).upper(), 1, 'pixel_b', ('ink', 'ink'), 'ink', 0, shadow=False, hi=False)
    return ui.tint(t.getchannel('A'), colour)


def triangle(d, x, y, size, colour, up=True, outline=None):
    pts = [(x, y+size), (x+size*2, y+size), (x+size, y)] if up else [(x, y), (x+size*2, y), (x+size, y+size)]
    d.polygon(pts, fill=col(colour), outline=col(outline) if outline else None)


def slant(w, h, top, bottom, border='ink', bw=1, k=4, glow=None, pad=4, shadow=True):
    """Slanted plate of w x h (the whole image, shadow and glow included).  Returns (image, mask)."""
    out, m, pts = ui._plate(w-2*pad, h-2*pad, k, top, bottom, border, border_w=bw, glow=glow, pad=pad, shadow=shadow)
    return out, m


def dots(img, mask, x0, strength=60):
    """Halftone dots on the right of a plate, like the main menu bars."""
    layer = Image.new('RGBA', img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    width = img.width-x0
    for y in range(0, img.height):
        for x in range(int(x0), img.width):
            gx = (x-x0)/max(1, width)
            if gx > 0.12 and x % 3 == 0 and y % 3 == 0:
                d.point((x, y), fill=(255, 255, 255, strength))
    layer.putalpha(ImageChops.multiply(layer.getchannel('A'), mask)); img.alpha_composite(layer)


# ---------------------------------------------------------------- race header (A6)
@lru_cache(maxsize=32)
def header(w, name, stage, stages, seed, note=''):
    """Track banner: name, stage markers (filled = this or finished, hollow = to come) and the seed."""
    h = 30
    img, m = slant(w, h, 'pink', 'pink_d', border='ink', bw=1, k=5, pad=3)
    dots(img, m, w*0.62, 46)
    put(img, big(name, 14, ('gold_l', 'gold'), extrude=('pink_d', 1)), 14, 12, 'cl')
    d = ImageDraw.Draw(img)
    if stage:
        put(img, pix(f'STAGE {stage}', 'cream'), 14, 24, 'cl')
        x = 14+6*8+4
        for i in range(stages):
            cx = x+i*9
            d.ellipse([cx-3, 21, cx+3, 27], fill=col('gold') if i < stage else None, outline=col('ink') if i < stage else col('cream'))
            if i < stage: d.ellipse([cx-2, 22, cx+2, 26], fill=col('gold'))
    elif note:
        put(img, pix(note, 'cream'), 14, 24, 'cl')
    put(img, pix(f'SEED {seed}', 'cream'), w-12, 24, 'cr')
    return img


# ---------------------------------------------------------------- rider card (A1, A2, A3)
STATUS_COLOUR = {'BOOSTING!': 'gold_l', 'REFUELLING': 'gold_l', 'LOW FUEL': 'red', 'SAVING NITRO': 'cream',
                 'FINISHED': 'lime', 'DNF': 'red', 'OUT OF FUEL': 'red', 'WAITING': 'cream'}


def fuel_bar(d, x, y, w, fuel, colour_state, blink):
    """Segmented fuel bar in the style of the in-race HUD: lime, then gold, then red."""
    segs = max(6, w//4)
    c = {'ok': ('lime', 'lime_d'), 'mid': ('gold', 'gold_d'), 'low': ('red', 'red_d'), 'stop': ('gold', 'gold_d')}[colour_state]
    for i in range(segs):
        on = (i+0.5)/segs <= fuel/100
        sx = x+i*4
        d.rectangle([sx-1, y-1, sx+3, y+5], fill=col('ink'))
        if on and not (colour_state == 'low' and blink):
            d.rectangle([sx, y, sx+2, y+4], fill=col(c[1])); d.rectangle([sx, y, sx+2, y+1], fill=col(c[0]))
        else:
            d.rectangle([sx, y, sx+2, y+4], fill=(36, 38, 80))
    return x+segs*4


CARD_H = 44


@lru_cache(maxsize=1024)
def rider_card(w, h, rid, rank, status, tag, gap, fuel, nitro, cooldown, cp, cps, you, boosting, flame, flash, blink, name=None):
    """One standings card (h = CARD_H).  Everything that changes is part of the cache key and the numbers are whole,
    so a card is only redrawn when something visible on it changes.
    Row 1: name, then the overtake tag, the status word or the gap (the first one that applies).
    Row 2: fuel bar.  Row 3: checkpoint progress, and nitro (squares), its cooldown, or SAVING NITRO."""
    name = (name or NAMES[rid]).upper()
    pad = 4; k = 4
    body_top = ui.mix(RIDER_MID[rid], 'white', 0.3 if flash else 0.0)
    body_bot = ui.mix(RIDER_DARK[rid], 'white', 0.2 if flash else 0.0)
    border, bw, glow = ('white', 2, None) if you else ('ink', 1, None)
    if boosting: border, bw, glow = 'orange', 2, 'orange'
    if flash: border, bw = 'white', 2
    img, m = slant(w, h, body_top, body_bot, border=border, bw=bw, k=k, glow=glow, pad=pad)
    iw, ih = w-2*pad, h-2*pad
    d = ImageDraw.Draw(img)
    dots(img, m, w*0.78, 30)
    put(img, big(rank, 22, ('white', 'cream'), extrude=(RIDER_DARK[rid], 1)), pad+k+8, h//2, 'cl')        # position number
    pw, ph = 28, ih-4
    px0, py0 = pad+k+22, pad+2                                                                            # portrait
    d.rectangle([px0-1, py0-1, px0+pw, py0+ph], fill=col('ink'))
    img.alpha_composite(portraits.face(portraits.SPRITES[rid], pw, ph, RIDER_DARK[rid]), (px0, py0))
    x0 = px0+pw+5; right = pad+iw-k-4
    r1, r2, r3 = pad+9, pad+20, pad+30
    nm = big(name, 11, ('white', 'cream'))
    put(img, nm, x0, r1, 'cl')
    tx = x0+nm.width+5
    if tag:
        triangle(d, tx, r1-3, 3, 'lime', up=True, outline='ink')
        put(img, pix(tag, 'lime', bold=True), tx+9, r1+1, 'cl')
    elif status in ('BOOSTING!', 'REFUELLING', 'LOW FUEL', 'FINISHED', 'DNF', 'OUT OF FUEL'):
        put(img, pix(status, STATUS_COLOUR[status], bold=True), tx, r1+1, 'cl')
    elif gap:
        put(img, pix(gap, 'gold_l', bold=True), tx, r1+1, 'cl')
    state = 'stop' if status == 'REFUELLING' else 'low' if fuel < 25 else 'mid' if fuel < 50 else 'ok'
    put(img, pix('FUEL', 'cream'), x0, r2, 'cl')
    bx = x0+27
    end = fuel_bar(d, bx, r2-3, max(16, right-bx-20), fuel, state, blink)
    put(img, pix(int(fuel), 'red' if state == 'low' else 'cream', bold=True), end+4, r2, 'cl')
    put(img, pix(f'CP {cp}/{cps}', 'cream'), x0, r3, 'cl')
    if status == 'SAVING NITRO':
        put(img, pix('SAVING NITRO', 'gold_l'), right, r3, 'cr')
    elif cooldown > 0:
        put(img, pix(f'COOLDOWN {cooldown}S', 'gold_l'), right, r3, 'cr')
    else:
        for i in range(3):
            sx = right-22+i*8
            d.rectangle([sx-1, r3-3, sx+4, r3+3], fill=col('ink'))
            d.rectangle([sx, r3-2, sx+3, r3+2], fill=col('orange') if i < nitro else (50, 52, 100))
        put(img, pix('NITRO', 'orange'), right-27, r3, 'cr')
    if boosting:                                                  # flames licking up from the top edge
        for i in range(pad+k+4, pad+iw-4, 6):
            hgt = 2+((i//6+flame) % 3)
            d.polygon([(i, pad), (i+3, pad-hgt-1), (i+6, pad)], fill=col('orange'))
            d.polygon([(i+1, pad), (i+3, pad-hgt+1), (i+5, pad)], fill=col('gold_l'))
    return img


# ---------------------------------------------------------------- event banners (A5)
EVENT_COLOURS = {'block': ('red', 'red_d'), 'oil': ('orange', 'orange_d'), 'speed': ('gold', 'gold_d'), 'shortcut': ('teal', 'teal_d'),
                 'fuel': ('blue', 'blue_d'), 'nitro': ('orange', 'orange_d')}
EVENT_ICON = {'block': 'block', 'oil': 'oil', 'speed': 'speed', 'shortcut': 'shortcut', 'fuel': 'drop', 'nitro': 'bolt'}


EVENT_H = 22


@lru_cache(maxsize=128)
def event_banner(w, kind, title, detail, ended):
    """Slanted banner for a road event: bright orange/red/etc. when it starts, lime when it is over."""
    h = EVENT_H
    c, cd = ('lime', 'lime_d') if ended else EVENT_COLOURS[kind]
    img, m = slant(w, h, c, cd, k=4, pad=3)
    dots(img, m, w*0.7, 50)
    ic = ui.licon('star' if ended else EVENT_ICON[kind], 9, 'cream', 'ink', 1)
    put(img, ic, 12, h//2, 'cl')
    t = big(title, 10, ('white', 'cream'), extrude=(cd, 1))
    put(img, t, 26, 9 if detail else h//2, 'cl')
    if detail:
        put(img, pix(detail, 'cream'), 27, 17, 'cl')
    return img


# ---------------------------------------------------------------- progress strip (A4)
STRIP_H = 42


@lru_cache(maxsize=256)
def progress_strip(w, marks):
    """START to FINISH line with the four riders on it.  marks = ((rider id, fraction 0..1, gap text), ...)."""
    h = STRIP_H
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w-1, h-1], fill=col('ink')); d.rectangle([1, 1, w-2, h-2], fill=col('gold'))
    d.rectangle([2, 2, w-3, h-3], fill=(10, 11, 34))
    x0, x1, ly = 12, w-14, 18
    d.rectangle([x0, ly-1, x1, ly+1], fill=(66, 60, 156))
    for i in range(0, x1-x0, 6):
        d.rectangle([x0+i, ly, x0+i+2, ly], fill=col('gold'))
    for xx, c in ((x0, 'cream'), (x1, 'cream')):                  # start and finish posts, the finish with a chequer top
        d.rectangle([xx-1, ly-5, xx, ly+5], fill=col(c))
    for i in range(3):
        for j in range(2):
            d.rectangle([x1+1+j*2, ly-5+i*2, x1+2+j*2, ly-4+i*2], fill=col('white' if (i+j) % 2 else 'ink'))
    put(img, pix('START', 'gold'), 5, h-6, 'cl'); put(img, pix('FINISH', 'gold'), w-5, h-6, 'cr')
    order = sorted(marks, key=lambda m: -m[1])
    placed = {True: [], False: []}
    used = {True: [], False: []}                                  # x ranges already holding a gap label, per row
    for rank, (rid, frac, gap) in enumerate(order):
        cx = x0+int((x1-x0)*max(0.0, min(1.0, frac)))
        above = rank % 2 == 0
        while any(abs(cx-px) < 12 for px in placed[above]) and cx < x1:    # icons in a bunch are nudged apart
            cx += 12
        placed[above].append(cx)
        fy = 3 if above else ly+4
        face = portraits.face(portraits.SPRITES[rid], 11, 11, RIDER_DARK[rid])
        d.rectangle([cx-6, fy-1, cx+6, fy+11], fill=col(RIDER_COLOUR[rid]))
        img.alpha_composite(face, (cx-5, fy))
        d.line([(cx, ly-1 if above else ly+1), (cx, fy+11 if above else fy-1)], fill=col(RIDER_COLOUR[rid]))
        if gap and rank:                                          # gap beside the icon, on whichever side is free
            gt = pix(gap, 'gold_l')
            for gx in (cx+8, cx-8-gt.width):
                if gx > 3 and gx+gt.width < w-3 and all(gx+gt.width+2 < lo or gx > hi+2 for lo, hi in used[above]):
                    used[above].append((gx, gx+gt.width)); put(img, gt, gx, fy+2, 'tl'); break
        used[above].append((cx-7, cx+7))
    return img


# ---------------------------------------------------------------- buttons (A8)
def button_widths(labels, total, gap=3, pad=14):
    """Widths for a row of buttons: each wide enough for its label, the spare room shared out, all adding to total.
    Squeezes the padding if the labels are too wide for the row."""
    need = [pix(t).width+pad for t in labels]
    while sum(need)+gap*(len(labels)-1) > total and pad > 4:
        pad -= 2; need = [pix(t).width+pad for t in labels]
    spare = max(0, total-gap*(len(labels)-1)-sum(need))
    widths = [n+spare//len(labels) for n in need]
    widths[-1] += total-gap*(len(labels)-1)-sum(widths)
    return widths


BUTTON_H = 24


@lru_cache(maxsize=256)
def button(label, colour, w, h=BUTTON_H, selected=False, hint=''):
    """Slanted menu-style button with a bitmap-font label (the same small face as the footer bar)."""
    c = colour; cd = colour+'_d'
    top = c if selected else ui.mix(c, 'ink', 0.25)
    img, m = slant(w, h, top, cd, border='white' if selected else 'ink', bw=2 if selected else 1, k=4, glow='pink_l' if selected else None, pad=4)
    dots(img, m, w*0.72, 80 if selected else 45)
    put(img, pix(label, 'white' if selected else 'cream'), w//2, h//2, 'c')
    if hint:
        put(img, pix(hint, 'gold_l', bold=True), w-10, h-7, 'cr')
    return img


# ---------------------------------------------------------------- algorithm drawer (A7)
def sanitise(text):
    ok = set(ui._G)|{' '}
    return ''.join(c if c in ok else ' ' for c in str(text).upper())


def wrap(text, chars):
    text = sanitise(text)
    out, line = [], ''
    for word in text.split(' '):
        if len(line)+len(word)+(1 if line else 0) > chars:
            out.append(line); line = word
        else:
            line = (line+' '+word) if line else word
    out.append(line)
    return out


TAB_NAMES = ('EVENTS', 'ROUTES', 'PLANS')


def drawer_tab_boxes(w):
    """[(x0, y0, x1, y1)] of the three tab chips, in the drawer's own pixels."""
    cw = (w-16-4)//3
    return [(8+i*(cw+2), 24, 8+i*(cw+2)+cw, 35) for i in range(3)]


@lru_cache(maxsize=64)
def drawer(w, h, lines, tab=None):
    """Panel for the algorithm data.  lines = ((text, colour), ...); long lines wrap.  tab = index of the open tab (None: no tabs)."""
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w-1, h-1], fill=col('ink')); d.rectangle([1, 1, w-2, h-2], fill=col('purple')); d.rectangle([3, 3, w-4, h-4], fill=(10, 11, 34))
    put(img, big('ALGORITHM DATA', 12, ('gold_l', 'gold'), extrude=('purple_d', 1)), w//2, 12, 'c')
    d.rectangle([8, 22, w-9, 22], fill=col('purple'))
    y = 28
    if tab is not None:
        for i, (x0, y0, x1, y1) in enumerate(drawer_tab_boxes(w)):
            on = i == tab
            d.rectangle([x0, y0+1, x1, y1], fill=col('purple') if on else (24, 26, 64))
            t = pix(f'{i+1} {TAB_NAMES[i]}', 'cream' if on else 'blue')
            put(img, t, (x0+x1-t.width)//2, y0+2, 'tl')
        y = 40
    chars = (w-16)//6
    for text, colour in lines:
        if text == '-':
            y += 3; continue
        for part in wrap(text, chars):
            if y > h-10: break
            put(img, pix(part, colour), 8, y, 'tl'); y += 10
    return img
