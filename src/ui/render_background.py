"""Draws a race background (terrain + roads + props + landmarks) for a circuit.
Everything is procedural and original: no downloaded art, so nothing to credit.
Each picture is drawn on a 350x300 canvas, then scaled up with nearest-neighbour to 1050 x 900.

There are four map styles:
    coastal      Coastal Sprint    side-on scene: sky, sea, beach, meadow
    desert       Desert Run        side-on scene: golden sunset, buttes, wild horses
    mountain     Mountain Loop     side-on scene: alpine peaks, pine valley, stone village, snow
    palm_night   Palm Night        side-on scene: clawed spires, swirling dunes, glowing bone trail

    python -m src.ui.render_background 0 --out coastal_sprint.png
    python -m src.ui.render_background 1 --out desert_run.png
    python -m src.ui.render_background 2 --out mountain_loop.png
    python -m src.ui.render_background circuit.json --theme palm_night --out palm_night.png

(run these from the repository root)

The circuit is a JSON file, or 0 / 1 / 2 for the game's built-in circuits.

File layout:
    1. Setup
    2. Shared helpers      (geometry, noise, roads, sprites, saving)
    3. Coastal Sprint
    4. Desert Run
    5. Mountain Loop
    6. Palm Night
    7. Style list, render() and command line
"""

# ==============================================================================
# 1. SETUP
# ==============================================================================
import json, math, random, sys, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from src.core.track_generator import from_json
from src.core.algorithms import build_circuit

LOW = (350, 300)                        # every style is drawn on this canvas ...
W, H = LOW
SCALE = 3
SIZE = (W*SCALE, H*SCALE)               # ... and saved at exactly 1050 x 900

# Road widths in picture pixels (of the 350 x 300 canvas). A normal road is four lanes wide, one per rider.
ROAD_SURFACE = 9                        # driving surface, 4 lanes of 2.25
ROAD_EDGE = 12                          # surface plus kerb
SHORT_SURFACE = 6                       # shortcuts stay narrower, so they still read as shortcuts
SHORT_EDGE = 8
LANES = 4
ROAD_PAD = 4                            # extra gap kept between roads and scenery

def road_width(e):
    """Driving-surface width of road e in picture pixels (the game uses it to space the lanes)."""
    return SHORT_SURFACE if e.shortcut else ROAD_SURFACE


# ==============================================================================
# 2. SHARED HELPERS
# ==============================================================================

# ---- geometry and noise ------------------------------------------------------
def seg_dist(p, a, b):
    """Distance from point p to the line segment a-b."""
    ax, ay = a; bx, by = b; px, py = p; dx, dy = bx-ax, by-ay
    t = 0 if dx == dy == 0 else max(0, min(1, ((px-ax)*dx+(py-ay)*dy)/(dx*dx+dy*dy)))
    return math.hypot(px-(ax+t*dx), py-(ay+t*dy))

def value_noise(rng, shape, cell):
    """Smooth 0..1 noise; a bigger cell gives bigger blobs."""
    h, w = shape; gh, gw = h//cell+2, w//cell+2
    g = rng.random((gh, gw)); ys = np.linspace(0, gh-1.001, h); xs = np.linspace(0, gw-1.001, w)
    y0 = ys.astype(int); x0 = xs.astype(int); fy = (ys-y0)[:, None]; fx = (xs-x0)[None, :]
    fy = fy*fy*(3-2*fy); fx = fx*fx*(3-2*fx)
    a = g[y0][:, x0]; b = g[y0][:, x0+1]; c = g[y0+1][:, x0]; d = g[y0+1][:, x0+1]
    return a*(1-fx)*(1-fy)+b*fx*(1-fy)+c*(1-fx)*fy+d*fx*fy

def road_segments(g, place):
    """Every road as a pair of picture points; place(vertex) -> (x, y)."""
    return [(place(g.vertices[e.u]), place(g.vertices[e.v])) for e in g.edges.values()]

# ---- road details ------------------------------------------------------------
def draw_dots(d, a, b, start, step, colour):
    """Dotted line along the road a-b."""
    L = math.hypot(b[0]-a[0], b[1]-a[1])
    for k in range(start, int(L), step):
        d.point((a[0]+(b[0]-a[0])*k/L, a[1]+(b[1]-a[1])*k/L), fill=colour)

def lane_tint(surface):
    """Road colour pushed towards white: lane markings that stay visible on every road colour."""
    return tuple(int(c+(255-c)*0.7) for c in surface)

def draw_lane_dashes(d, a, b, off, colour, dash=4, gap=5, margin=9):
    """Dashed lane divider, `off` pixels to the side of the road a-b, stopping short of the junction pads."""
    L = math.hypot(b[0]-a[0], b[1]-a[1])
    if not L: return
    ux, uy = (b[0]-a[0])/L, (b[1]-a[1])/L; nx, ny = -uy*off, ux*off
    k = margin
    while k+dash <= L-margin:
        d.line([(a[0]+ux*k+nx, a[1]+uy*k+ny), (a[0]+ux*(k+dash)+nx, a[1]+uy*(k+dash)+ny)], fill=colour, width=1)
        k += dash+gap

def draw_chevrons(d, a, b, colour):
    """One-way arrows (generated circuits)."""
    L = math.hypot(b[0]-a[0], b[1]-a[1])
    if not L: return
    ux, uy = (b[0]-a[0])/L, (b[1]-a[1])/L
    for k in range(8, int(L)-4, 12):
        cx, cy = a[0]+ux*k, a[1]+uy*k
        d.line([(cx-ux*2-uy*2, cy-uy*2+ux*2), (cx, cy), (cx-ux*2+uy*2, cy-uy*2-ux*2)], fill=colour)

def draw_rockslide(d, a, b):
    """Obstacle in the middle of a road (generated circuits)."""
    mx, my = (a[0]+b[0])/2, (a[1]+b[1])/2
    for dx, dy in ((-2,0),(0,-1),(2,0),(-1,1),(1,1)):
        d.rectangle([mx+dx, my+dy, mx+dx+1, my+dy+1], fill=(96,92,86))

# ---- checkpoint numbers and saving -------------------------------------------
def draw_numbers(big, g, where, offset, size):
    dd = ImageDraw.Draw(big)
    try: f = ImageFont.load_default(size=size)
    except TypeError: f = ImageFont.load_default()
    for v in g.vertices.values():
        if v.checkpoint_order:
            x, y = where(v)
            dd.text((x+offset[0], y+offset[1]), str(v.checkpoint_order), fill=(255,255,255), font=f, anchor='mm', stroke_width=3, stroke_fill=(38,28,36))

def save_picture(img, g, out, numbers, where, offset, font_size):
    """Scale up, add checkpoint numbers if wanted, and save."""
    big = img.resize(SIZE, Image.NEAREST)
    if numbers: draw_numbers(big, g, where, offset, font_size)
    big.save(out); return out

# ---- shared by all four scenes --------
HORIZON = 62
TOP, BOTTOM = 112, 262                  # land band that holds the road graph
INK = (38, 34, 52)

def year_range(g):
    """(lowest, highest) vertex y of the circuit."""
    return (min(v.y for v in g.vertices.values()), max(v.y for v in g.vertices.values()))

def _low(x, y, yr=(60, 500)):
    """Game coordinates (700x520 canvas) -> low-res scene, with mild perspective."""
    t = (y-yr[0])/max(1, yr[1]-yr[0])
    return W/2 + (x/2-W/2)*(0.86+0.14*t), TOP + t*(BOTTOM-TOP)

def project(x, y, yr=(60, 500), scale=SCALE):
    """Where a game point lands on the Coastal or Desert picture. yr = (lowest, highest) vertex y of the circuit."""
    px, py = _low(x, y, yr); return px*scale, py*scale

def banded(field, colours):
    """Posterise a 0..1 field into flat colour bands with a light ordered dither."""
    bayer = np.array([[0, 2], [3, 1]])/4 - 0.375
    yy, xx = np.indices(field.shape)
    i = np.clip((field*len(colours) + bayer[yy % 2, xx % 2]*0.5).astype(int), 0, len(colours)-1)
    return np.array(colours, np.uint8)[i]

def stamp(img, rows, pal, x, y, flip=False, outline=True):
    """Paste a character-map sprite with its base centre at (x, y)."""
    h, w = len(rows), len(rows[0]); px = {}
    for j, row in enumerate(rows):
        for i, ch in enumerate(row[::-1] if flip else row):
            if ch in pal: px[(int(x)-w//2+i, int(y)-h+1+j)] = pal[ch]
    def dot(p, c):
        if 0 <= p[0] < W and 0 <= p[1] < H: img.putpixel(p, c)
    if outline:
        for (i, j) in px:
            for q in ((i+1,j),(i-1,j),(i,j+1),(i,j-1)):
                if q not in px: dot(q, INK)
    for p, c in px.items(): dot(p, c)

# map markers
FLAG = ["wrrrrr", "wrrrrr", "wrrr..", "w.....", "w.....", "w.....", "w.....", "w....."]
PUMP = [".ddd.", "bbbbb", "bwwwb", "bwwwb", "bbbbb", "bbbbb", "ddddd"]
BOLT = ["...yy", "..yy.", ".yy..", "yyyyy", "..yy.", ".yy..", "yy..."]
CROSS = ["r...r", ".r.r.", "..r..", ".r.r.", "r...r"]

def bolt_icon(colour=(255, 232, 70)):
    """The nitro bolt on its own (outlined, transparent), so the game can show and hide pickups."""
    h, w = len(BOLT), len(BOLT[0]); img = Image.new('RGBA', (w+2, h+2), (0, 0, 0, 0))
    solid = {(i+1, j+1) for j, row in enumerate(BOLT) for i, ch in enumerate(row) if ch == 'y'}
    for i, j in solid:
        for q in ((i+1, j), (i-1, j), (i, j+1), (i, j-1)):
            if q not in solid: img.putpixel(q, INK+(255,))
    for p in solid: img.putpixel(p, colour+(255,))
    return img

def scenic_roads(d, g, segs, nodes, edge, surface, centre_dot):
    """Roads and junctions for the side-on scenes."""
    for (a, b), e in zip(segs, g.edges.values()): d.line([a, b], fill=edge, width=SHORT_EDGE if e.shortcut else ROAD_EDGE)
    for (a, b), e in zip(segs, g.edges.values()): d.line([a, b], fill=surface, width=SHORT_SURFACE if e.shortcut else ROAD_SURFACE)
    for (a, b), e in zip(segs, g.edges.values()):
        if e.shortcut: draw_dots(d, a, b, 3, 4, edge); continue
        tint = lane_tint(surface)
        for off in (-ROAD_SURFACE/LANES, 0, ROAD_SURFACE/LANES):          # three dashed dividers = four lanes
            draw_lane_dashes(d, a, b, off, tint)
    pad = ROAD_EDGE*0.55
    for x, y in nodes: d.ellipse([x-pad, y-pad*0.75, x+pad, y+pad*0.75], fill=surface, outline=edge)
    for (a, b), e in zip(segs, g.edges.values()):
        if e.directed: draw_chevrons(d, a, b, (38,28,36))
        if e.obstacle: draw_rockslide(d, a, b)

def scenic_landmarks(img, d, g, place, post, flag_red, bolt_yellow):
    """Start gate, checkpoint flags, fuel pumps, nitro bolts and dead ends."""
    for v in g.vertices.values():
        x, y = place(v)
        if v.id == 0:
            d.line([(x-9, y+2), (x-9, y-13)], fill=post, width=2); d.line([(x+9, y+2), (x+9, y-13)], fill=post, width=2)
            for i in range(19):
                for j in range(4): d.point((x-9+i, y-16+j), fill=(255,255,255) if (i//2+j//2) % 2 else post)
        elif v.type == 'Checkpoint': stamp(img, FLAG, {'w':(250,244,230),'r':flag_red}, x+2, y)
        elif v.type == 'FuelStation': stamp(img, PUMP, {'b':(36,128,214),'d':(22,66,130),'w':(206,238,255)}, x, y+1)
        elif v.type == 'NitroPickup' and getattr(g, 'paint_bolts', True): stamp(img, BOLT, {'y':bolt_yellow}, x, y+1)
        elif v.type == 'DeadEnd': stamp(img, CROSS, {'r':(206,46,52)}, x, y+2)


# ==============================================================================
# 3. COASTAL SPRINT  (sky, sea, beach, meadow)
# ==============================================================================
SHORE = 96

# ---- background --------------------------------------------------------------
def coast_y(rng_np):
    x = np.arange(W)
    wob = value_noise(rng_np, (2, W), 24)[0]
    return SHORE + 5*np.sin(x/47+1.1) + 8*(wob-0.5)

def coastal_backdrop(seed):
    r = np.random.default_rng(seed)
    a = np.zeros((H, W, 3), np.uint8); yy, xx = np.mgrid[0:H, 0:W]
    a[:HORIZON] = banded(yy[:HORIZON]/HORIZON, [(18,52,138),(24,76,168),(34,108,196),(62,146,218),(112,188,234),(170,220,242)])
    sea = (yy-HORIZON)/(SHORE+8-HORIZON) + 0.10*(value_noise(r, (H, W), 9)-0.5)
    a[HORIZON:] = banded(np.clip(sea, 0, 1)[HORIZON:], [(20,70,146),(22,98,172),(24,132,192),(36,170,204),(74,204,208),(142,228,214)])
    shore = coast_y(r)
    depth = (yy-shore[None, :])/(H-SHORE)
    n = 0.6*value_noise(r, (H, W), 30)+0.4*value_noise(r, (H, W), 9)
    land = np.clip(depth*1.15 + (n-0.5)*0.75, 0, 0.999)
    cols = banded(land, [(250,228,170),(240,212,150),(226,202,128),(188,196,96),(138,184,78),(108,166,70),(88,146,62)])
    a[depth >= 0] = cols[depth >= 0]
    wet = (depth >= 0) & (depth < 0.022); a[wet] = (214,190,140)
    img = Image.fromarray(a); d = ImageDraw.Draw(img)
    for x in range(W):                                           # surf
        y = int(shore[x]); d.point((x, y-1), (255,255,255))
        if (x//7) % 3: d.point((x, y-2), (214,246,240))
        if (x//11) % 2: d.point((x, y-6-(x//23) % 2), (190,236,232))
    rr = random.Random(seed)
    for _ in range(150):                                         # glints on the water
        y = rr.randint(HORIZON+2, SHORE-9); x = rr.randrange(W)
        d.line([(x, y), (x+rr.randint(1, 4), y)], fill=rr.choice([(120,200,228),(196,236,244),(80,168,212)]))
    d.line([(0, HORIZON), (W, HORIZON)], fill=(190,230,244))
    return img, shore

# ---- scenery -----------------------------------------------------------------
def cloud(img, cx, base, width, height, rng):
    yy, xx = np.mgrid[0:H, 0:W]
    puffs = []
    for i in range(int(width/6)+3):
        u = rng.uniform(-1, 1); rad = height*(0.25+0.5*(1-abs(u))*rng.uniform(0.6, 1.15))
        puffs.append((cx+u*width/2, base-rad*0.55, rad))
    def mask(dx, dy, k):
        m = np.zeros((H, W), bool)
        for x, y, rad in puffs: m |= (xx-x-dx)**2+(yy-y-dy)**2 <= (rad*k)**2
        return m & (yy <= base)
    a = np.array(img); whole = mask(0, 0, 1)
    a[whole] = (150,184,230)
    a[whole & mask(-1, -2, 0.88)] = (206,228,248)
    a[whole & mask(-2, -4, 0.68)] = (255,255,252)
    return Image.fromarray(a)

def mesas(d):
    """Hazy flat-topped cliffs on a far headland."""
    far = [(226,62),(232,52),(238,51),(242,43),(262,42),(266,50),(276,53),(281,46),(293,45),(298,38),(316,37),(321,48),(334,50),(339,44),(350,43),(350,62)]
    d.polygon(far, fill=(112,150,194))
    near = [(262,63),(272,56),(286,55),(290,49),(304,48),(309,57),(330,59),(338,53),(350,52),(350,63)]
    d.polygon(near, fill=(156,138,156))
    for x0, x1, y in ((243,261,43),(299,315,38),(291,303,49),(340,350,44)): d.line([(x0, y), (x1, y)], fill=(222,188,168))
    d.line([(226,63),(350,63)], fill=(98,112,140))

def lighthouse(d):
    d.polygon([(0,86),(10,77),(22,79),(31,87),(40,96),(30,103),(0,104)], fill=(132,104,92))
    d.polygon([(0,86),(10,77),(22,79),(31,87),(18,86),(8,90),(0,92)], fill=(112,168,76))
    for p, q in (((6,92),(10,102)), ((20,90),(24,101)), ((31,92),(33,99))): d.line([p, q], fill=(92,70,68))
    d.polygon([(11,80),(13,57),(19,57),(21,80)], fill=(246,240,228), outline=INK)
    for y in (63, 72): d.rectangle([13, y, 19, y+3], fill=(216,74,62))
    d.rectangle([12,52,20,56], fill=(255,226,120), outline=INK)
    d.polygon([(11,52),(16,46),(21,52)], fill=(216,74,62), outline=INK)

def ship(d, x, y):
    d.polygon([(x-13,y),(x+13,y),(x+9,y+4),(x-9,y+4)], fill=(78,48,44), outline=INK)
    for mx, h in ((-6,15), (3,19)):
        d.line([(x+mx, y), (x+mx, y-h)], fill=INK)
        for k, wd in ((h-2, 3), (h-8, 5)):
            d.polygon([(x+mx-wd,y-k),(x+mx+wd,y-k),(x+mx+wd+1,y-k+5),(x+mx-wd+1,y-k+5)], fill=(248,238,214), outline=(150,130,120))
    d.line([(x+13,y),(x+19,y-5)], fill=INK)
    d.line([(x-17,y+5),(x-9,y+5)], fill=(220,246,250)); d.line([(x+6,y+6),(x+20,y+6)], fill=(220,246,250))

def balloon(img, cx, cy, rx, c1, c2, band):
    ry = int(rx*1.12); yy, xx = np.mgrid[0:H, 0:W]; a = np.array(img)
    u = (xx-cx)/rx; v = (yy-cy)/ry
    v_adj = np.where(v > 0, v*0.85, v); width = np.where(v > 0, 1-0.38*np.clip(v, 0, 1.2)**2, 1.0)
    body = ((u/np.maximum(width, 0.05))**2 + v_adj**2 <= 1)
    lon = np.arcsin(np.clip(u/np.maximum(width, 0.05), -1, 1))
    stripe = (np.floor((lon+math.pi/2)/(math.pi/6)).astype(int) % 2) == 0
    a[body & stripe] = c1; a[body & ~stripe] = c2
    a[body & (np.abs(v-0.12) < 0.09)] = band
    shade = body & (u > 0.45); a[shade] = (a[shade]*0.78).astype(np.uint8)
    edge = body & ~(np.roll(body, 1, 0) & np.roll(body, -1, 0) & np.roll(body, 1, 1) & np.roll(body, -1, 1))
    a[edge] = INK
    img = Image.fromarray(a); d = ImageDraw.Draw(img)
    bottom = int(np.where(body.any(axis=1))[0].max()); by = bottom+int(rx*0.45)
    for s in (-1, 1): d.line([(cx+s*int(rx*0.45), bottom-1), (cx+s*max(2, rx//5), by)], fill=INK)
    bw = max(2, rx//4)
    d.rectangle([cx-bw, by, cx+bw, by+bw+1], fill=(170,112,62), outline=INK)
    return img

def gulls(d, pts):
    for x, y in pts:
        d.line([(x-3,y-1),(x-1,y-2),(x,y)], fill=(250,250,255)); d.line([(x,y),(x+1,y-2),(x+3,y-1)], fill=(250,250,255))
        d.point((x, y+1), (60,70,100))

TENT = ["....w....",
        "...awa...",
        "..aawaa..",
        ".aawdwaa.",
        "aawdddwaa"]
ROCK = ["..ll..", ".lrrr.", "rrrrdd"]

def palm_tree(d, x, y, h, lean):
    tx, ty = x+lean, y-h
    d.ellipse([x-5, y-1, x+7, y+2], fill=(96,128,70))
    d.line([(x, y), (x+lean//3, y-h//2), (tx, ty)], fill=(122,78,48), width=2)
    for dx, dy in ((-9,3),(-7,-3),(0,-6),(7,-3),(9,3),(-3,5),(4,5)):
        mid = (tx+dx*0.55, ty+dy*0.55-2)
        d.line([(tx, ty), mid, (tx+dx, ty+dy)], fill=(30,100,62), width=2)
        d.line([(tx, ty-1), (mid[0], mid[1]-1)], fill=(104,190,78))
    d.rectangle([tx-1, ty, tx+1, ty+1], fill=(150,98,50))

def railway(img, seed):
    d = ImageDraw.Draw(img); rail = lambda x: int(286 - 7*math.sin(x/95+0.4))
    d.line([(x, rail(x)) for x in range(-2, W+3)], fill=(150,128,100), width=5)
    for x in range(0, W, 4): d.line([(x, rail(x)-3), (x, rail(x)+3)], fill=(92,62,46))
    for o in (-2, 2): d.line([(x, rail(x)+o) for x in range(-2, W+3)], fill=(62,62,74))
    for k in range(4):                                           # carriages
        x = 42+k*21; y = rail(x+9)
        d.rectangle([x, y-9, x+17, y-1], fill=(178,70,52), outline=INK)
        d.rectangle([x, y-11, x+17, y-9], fill=(112,52,48), outline=INK)
        for wx in range(x+3, x+16, 5): d.rectangle([wx, y-7, wx+2, y-5], fill=(255,226,140))
        for wx in (x+3, x+13): d.ellipse([wx-2, y-2, wx+2, y+2], fill=INK)
    x = 127; y = rail(x+10)                                      # locomotive
    d.rectangle([x, y-13, x+8, y-1], fill=(42,76,100), outline=INK); d.rectangle([x+2, y-11, x+6, y-8], fill=(255,226,140))
    d.rectangle([x+9, y-8, x+22, y-2], fill=(48,52,66), outline=INK); d.rectangle([x+17, y-14, x+19, y-9], fill=INK)
    d.polygon([(x+23,y-4),(x+28,y+1),(x+23,y+1)], fill=(206,76,56), outline=INK)
    for wx in (x+3, x+12, x+19): d.ellipse([wx-3, y-3, wx+3, y+3], fill=INK, outline=(150,150,162))
    for dx, dy, rad in ((17,-18,3),(10,-22,4),(0,-25,5),(-13,-27,6),(-28,-27,5),(-40,-28,3)):
        d.ellipse([x+dx-rad, y+dy-rad, x+dx+rad, y+dy+rad], fill=(214,226,240))
        d.ellipse([x+dx-rad, y+dy-rad, x+dx+rad-2, y+dy+rad-2], fill=(255,255,255))

# ---- the full picture --------------------------------------------------------
def render_coastal(g, seed=4, out='coastal.png', numbers=True):
    rng = random.Random(seed)
    yr = year_range(g)
    # sky and far scenery
    img, shore = coastal_backdrop(seed)
    for c in ((52,60,96,30),(148,61,70,17),(212,40,74,25),(318,27,66,19),(262,60,48,10),(110,16,34,9),(6,30,40,13)):
        img = cloud(img, *c, rng)
    d = ImageDraw.Draw(img)
    mesas(d); lighthouse(d); ship(d, 132, 76)
    # soft shadows cast on the land by the balloons
    shade = Image.new('L', (W, H), 0); sd = ImageDraw.Draw(shade)
    sd.ellipse([296,132,336,142], fill=70)
    img = Image.composite(Image.new('RGB', (W, H), (60,80,90)), img, shade); d = ImageDraw.Draw(img)
    # roads
    P = placer(g, 'coastal')
    segs = road_segments(g, P)
    nodes = [P(v) for v in g.vertices.values()]
    scenic_roads(d, g, segs, nodes, edge=(132,88,56), surface=(232,184,116), centre_dot=(250,214,150))
    # scenery, kept clear of roads and nodes, drawn back to front
    taken = []
    def free(x, y, road_gap, own_gap):
        road_gap += ROAD_PAD
        return (y > shore[int(x)]+5 and y < 268 and all(seg_dist((x, y), a, b) > road_gap for a, b in segs)
                and all(math.hypot(x-nx, y-ny) > road_gap+5 for nx, ny in nodes)
                and all(math.hypot(x-px, y-py) > own_gap for px, py in taken))
    items = []
    for kind, count, road_gap, own_gap in (('palm',14,12,18),('tent',4,11,14),('rock',16,7,10),('tuft',150,5,4),('bloom',60,5,4)):
        made = tries = 0
        while made < count and tries < 6000:
            tries += 1; x, y = rng.uniform(8, W-8), rng.uniform(98, 268)
            if kind == 'palm' and (y < 118 or (y > 190 and 20 < x < 330)): continue
            if free(x, y, road_gap, own_gap): taken.append((x, y)); items.append((y, x, kind)); made += 1
    for y, x, kind in sorted(items):
        if kind == 'palm': palm_tree(d, int(x), int(y), rng.randint(15, 21), rng.choice((-6,-4,4,6)))
        elif kind == 'tent': stamp(img, TENT, {'a':rng.choice([(214,84,70),(70,130,190),(236,176,60)]),'w':(246,238,216),'d':INK}, x, y)
        elif kind == 'rock': stamp(img, ROCK, {'l':(214,200,182),'r':(160,140,128),'d':(112,96,96)}, x, y, outline=False)
        elif y > shore[int(x)]+14:
            if kind == 'tuft':
                c = (74,128,52) if y > 150 else (150,160,80)
                for dx, dy in ((-2,-1),(-1,0),(0,-2),(0,-1),(1,0),(2,-1)): img.putpixel((int(x)+dx, int(y)+dy), c)
            elif y > 160:
                img.putpixel((int(x), int(y)), rng.choice([(255,255,255),(255,216,70),(244,112,150)]))
    for _ in range(420):                                         # distant crowd along the beach
        x = rng.randrange(44, W-3); y = int(shore[x])+rng.randint(4, 9)
        if all(seg_dist((x, y), a, b) > 4 for a, b in segs):
            img.putpixel((x, y), rng.choice([(110,78,66),(150,90,60),(80,70,90),(190,80,70)])); img.putpixel((x, y-1), (96,66,60))
    # landmarks, outlined so they read against any ground
    scenic_landmarks(img, d, g, P, post=INK, flag_red=(232,50,84), bolt_yellow=(255,232,70))
    # foreground
    railway(img, seed)
    img = balloon(img, 316, 92, 17, (250,190,52), (28,150,150), (248,240,214))
    img = balloon(img, 86, 27, 10, (118,84,176), (246,236,214), (244,128,60))
    d = ImageDraw.Draw(img)
    gulls(d, [(180,46),(189,51),(198,47),(171,53),(207,55),(60,74),(69,70)])
    return save_picture(img, g, out, numbers, lambda v: tuple(c*SCALE for c in P(v)), (20, -30), 16)


# ==============================================================================
# 4. DESERT RUN  (golden sunset: sun, buttes, dust, wild horses)
# ==============================================================================
SIL = (44, 18, 20)                      # silhouette colour against the evening light
CACTUS = (62, 30, 30)

# ---- background --------------------------------------------------------------
def sunset_backdrop(seed):
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:H, 0:W]
    a = np.zeros((H, W, 3), np.uint8); sx, sy = 236, 56
    glow = np.exp(-(((xx-sx)/120.0)**2+((yy-sy)/42.0)**2))
    sky = np.clip(0.66*yy/HORIZON + 0.42*glow, 0, 0.999)
    a[:HORIZON] = banded(sky, [(104,38,38),(144,52,36),(184,76,34),(220,108,38),(244,146,48),(255,184,68),(255,214,100),(255,234,150)])[:HORIZON]
    n = 0.55*value_noise(r, (H, W), 34)+0.30*value_noise(r, (H, W), 11)+0.15*value_noise(r, (H, W), 4)
    ridges = np.sin(yy*0.17 + xx*0.022 + 6*value_noise(r, (H, W), 46))
    depth = (yy-HORIZON)/(H-HORIZON)
    light = np.clip(0.80-0.62*depth + 0.12*ridges + 0.42*(n-0.5), 0, 0.999)
    a[HORIZON:] = banded(light, [(74,30,30),(96,40,30),(122,50,32),(150,64,34),(178,82,38),(206,104,44),(232,134,54),(250,170,74)])[HORIZON:]
    img = Image.fromarray(a); d = ImageDraw.Draw(img)
    d.ellipse([sx-22, sy-22, sx+22, sy+22], fill=(255,222,120))
    d.ellipse([sx-17, sy-17, sx+17, sy+17], fill=(255,242,180))
    d.ellipse([sx-13, sy-13, sx+13, sy+13], fill=(255,253,232))
    rr = random.Random(seed+11)
    for cx, cy, wd in ((58,12,92),(150,25,66),(298,9,84),(318,33,58),(30,36,50),(205,42,56),(262,50,40),(110,48,34)):
        for k in range(4):                                       # streaked evening clouds, lit from below
            w2 = wd*rr.uniform(0.45, 1.0); x0 = cx-w2/2+rr.uniform(-14, 14); y0 = cy+k*2-3
            d.line([(x0, y0), (x0+w2, y0)], fill=(132,48,40) if k < 2 else (164,66,38), width=2)
        d.line([(cx-wd*0.28, cy+5), (cx+wd*0.30, cy+5)], fill=(255,190,86))
    return img

def buttes(d):
    far = (170,76,50)
    for poly in ([(150,63),(158,56),(164,56),(167,48),(174,48),(176,57),(184,63)],
                 [(186,63),(190,60),(193,52),(196,52),(198,61),(204,63)],
                 [(262,63),(272,55),(292,54),(300,60),(314,63)]):
        d.polygon(poly, fill=far); d.line(poly[1:-2], fill=(244,150,70))
    left = [(0,22),(9,20),(12,25),(27,24),(30,17),(46,18),(49,31),(58,34),(62,47),(76,50),(90,59),(112,64),(0,68)]
    d.polygon(left, fill=(104,40,34))
    d.line([(46,18),(49,31),(58,34),(62,47),(76,50),(90,59),(112,64)], fill=(250,146,60))
    for x, top in ((8,26),(19,28),(35,22),(42,34),(54,40),(68,52)): d.line([(x, top), (x+1, 62)], fill=(78,28,30), width=2)
    right = [(316,63),(321,49),(327,46),(329,37),(350,35),(350,66)]
    d.polygon(right, fill=(98,38,32)); d.line(right[:-1], fill=(250,146,60))
    for x in (332, 341): d.line([(x, 41), (x, 62)], fill=(74,26,28), width=2)

# ---- scenery -----------------------------------------------------------------
def saguaro(d, x, y, h, rim=(238,132,52)):
    w = max(2, h//9); x, y, h = int(x), int(y), int(h)
    def limb(x0, y0, x1, y1, wd):
        d.line([(x0, y0), (x1, y1)], fill=CACTUS, width=wd)
        d.ellipse([x1-wd//2, y1-wd//2, x1+wd//2, y1+wd//2], fill=CACTUS)
    d.ellipse([x-h//3, y-2, x+h//6, y+2], fill=(104,46,32))
    limb(x, y, x, y-h, w+1)
    for side, up, reach, top in ((-1, 0.42, 0.24, 0.76), (1, 0.58, 0.22, 0.90)):
        ax = x+side*max(3, int(h*reach)); ay = y-int(h*up)
        limb(x, ay, ax, ay, w); limb(ax, ay, ax, y-int(h*top), w)
        d.line([(ax+w//2, ay-1), (ax+w//2, y-int(h*top))], fill=rim)       # sun-lit edge
    d.line([(x+(w+1)//2, y-1), (x+(w+1)//2, y-h)], fill=rim)

def barrel(d, x, y, r):
    d.ellipse([x-r-2, y-2, x+r, y+2], fill=(104,46,32))
    d.ellipse([x-r, y-int(r*1.7), x+r, y], fill=(88,74,34), outline=SIL)
    for k in (-0.5, 0, 0.5): d.arc([x-r+int(r*(1-abs(k))*0.2)+int(k*r), y-int(r*1.7), x+int(k*r)+int(r*abs(k))+1, y], 250, 110, fill=(150,76,40))
    d.arc([x-r, y-int(r*1.7), x+r, y], 300, 40, fill=(246,150,60))
    d.rectangle([x-1, y-int(r*1.7)-2, x+1, y-int(r*1.7)], fill=(255,112,100))

def drybush(d, x, y, r, rng):
    for _ in range(r+5):
        a = rng.uniform(math.pi*1.08, math.pi*1.92); L = r*rng.uniform(0.5, 1.2)
        d.line([(x, y), (x+L*math.cos(a), y+L*math.sin(a))], fill=rng.choice([SIL,(84,38,28),(108,50,30)]))

def boulder(d, x, y, s):
    d.polygon([(x-s,y),(x-s*0.7,y-s*0.7),(x-s*0.1,y-s),(x+s*0.6,y-s*0.75),(x+s,y)], fill=(96,40,30), outline=SIL)
    d.polygon([(x-s*0.1,y-s),(x+s*0.6,y-s*0.75),(x+s*0.75,y-s*0.35),(x+s*0.15,y-s*0.55)], fill=(222,112,48))

def wild_horse(d, x, y, s, phase, col=SIL):
    """Galloping horse silhouette facing right; (x, y) = ground under its belly."""
    Q = lambda pts: [(x+px*s, y+py*s) for px, py in pts]
    legs = ([[(-6,-8),(-9,-4),(-13,-3)], [(-4,-8),(-4,-4),(-8,-1)], [(5,-8),(9,-5),(9,-1)], [(6,-9),(11,-8),(14,-4)]],
            [[(-6,-8),(-4,-4),(-6,0)], [(-4,-8),(-1,-5),(-1,-1)], [(5,-8),(4,-4),(6,0)], [(6,-9),(9,-5),(7,-2)]])[phase]
    for leg in legs: d.line(Q(leg), fill=col, width=max(2, round(1.8*s)))
    d.ellipse(Q([(-9,-13),(8,-6)]), fill=col)
    d.polygon(Q([(3,-11),(9,-18),(12,-17),(9,-9),(6,-7)]), fill=col)             # neck
    d.polygon(Q([(9,-18),(12,-19),(16,-14),(14,-13),(11,-15)]), fill=col)        # head
    d.polygon(Q([(9,-18),(10,-21),(11,-18)]), fill=col)                          # ear
    d.polygon(Q([(9,-18),(4,-17),(5,-15),(1,-13),(5,-11)]), fill=col)            # mane
    d.polygon(Q([(-8,-12),(-13,-13),(-18,-9),(-14,-10),(-16,-6),(-8,-9)]), fill=col)

def dust_puffs(img, blobs, tones):
    """Billowing dust: shaded circles, (x, y, radius) each, three tones from shadow to light."""
    yy, xx = np.mgrid[0:H, 0:W]; a = np.array(img)
    for x, y, r in blobs:
        for tone, dx, dy, k in zip(tones, (0, 1, 2), (0, -1, -2), (1, 0.78, 0.48)):
            a[(xx-x-dx*r/5)**2+(yy-y-dy*r/5)**2 <= (r*k)**2] = tone
    return Image.fromarray(a)

# ---- the full picture --------------------------------------------------------
def render_desert(g, seed=2, out='desert.png', numbers=True):
    rng = random.Random(seed)
    yr = year_range(g)
    # sky and far scenery
    img = sunset_backdrop(seed); d = ImageDraw.Draw(img)
    buttes(d)
    # roads
    P = placer(g, 'desert')
    segs = road_segments(g, P)
    nodes = [P(v) for v in g.vertices.values()]
    scenic_roads(d, g, segs, nodes, edge=(72,28,26), surface=(255,192,104), centre_dot=(255,226,150))
    # scenery kept clear of the roads, drawn back to front
    taken = []; items = []
    for kind, count, road_gap, own_gap in (('saguaro',16,11,17),('barrel',9,10,12),('boulder',16,9,11),('bush',70,7,6)):
        road_gap += ROAD_PAD
        made = tries = 0
        while made < count and tries < 6000:
            tries += 1; x, y = rng.uniform(8, W-8), rng.uniform(70, 270)
            if kind == 'saguaro' and 118 < y < 244 and 40 < x < 310 and rng.random() < 0.5: continue
            far = max(0.35, min(1.0, (y-58)/150))
            spots = [(x, y-(8+20*far)*q) for q in (0, 0.35, 0.7, 1.0)] if kind == 'saguaro' else [(x, y)]
            if (all(seg_dist(p, a, b) > road_gap for p in spots for a, b in segs) and all(math.hypot(p[0]-nx, p[1]-ny) > road_gap+4 for p in spots for nx, ny in nodes)
                    and all(math.hypot(x-px, y-py) > own_gap for px, py in taken)):
                taken.append((x, y)); items.append((y, x, kind)); made += 1
    for y, x, kind in sorted(items):
        far = max(0.35, min(1.0, (y-58)/150))
        if kind == 'saguaro': saguaro(d, x, y, int(8+20*far))
        elif kind == 'barrel': barrel(d, int(x), int(y), max(2, int(5*far)))
        elif kind == 'boulder': boulder(d, x, y, max(2, int(7*far*rng.uniform(0.7, 1.2))))
        else: drybush(d, x, y, max(3, int(8*far)), rng)
    # landmarks
    scenic_landmarks(img, d, g, P, post=SIL, flag_red=(214,28,56), bolt_yellow=(255,244,96))
    # foreground: wild herd tearing along the bottom, trailing a dust cloud
    dust = [(rng.uniform(-8, 292), 0, 0) for _ in range(105)]
    dust = [(x, 285 - rng.uniform(0, 7) - 6*max(0, 1-x/150), rng.uniform(5, 9)+4*max(0, 1-x/130)) for x, _, _ in dust]
    img = dust_puffs(img, sorted(dust, key=lambda b: b[1]), [(196,100,54),(240,152,76),(255,202,122)])
    d = ImageDraw.Draw(img)
    for i, (x, y, s) in enumerate(((108,289,1.0),(144,283,0.9),(178,293,1.15),(214,284,0.95),(248,294,1.2),(286,286,1.0))):
        wild_horse(d, x, y, s, i % 2)
    img = dust_puffs(img, [(x, 305+rng.uniform(-2, 2), rng.uniform(4, 8)) for x in range(20, 290, 9)], [(120,52,36),(166,78,42),(204,108,52)])
    d = ImageDraw.Draw(img)
    for x, y, h in ((2,290,62),(339,290,78)): saguaro(d, x, y, h)
    for x, y, s in ((32,296,15),(325,298,18),(345,300,12)): boulder(d, x, y, s)
    for x, y, rad in ((52,298,15),(305,299,14),(8,299,18)): drybush(d, x, y, rad, rng)
    for x, y in ((128,30),(139,35),(152,28),(92,22)):            # vultures
        d.line([(x-5,y-1),(x-2,y-2),(x,y),(x+2,y-2),(x+5,y-1)], fill=SIL)
    return save_picture(img, g, out, numbers, lambda v: tuple(c*SCALE for c in P(v)), (20, -30), 16)


# ==============================================================================
# 5. MOUNTAIN LOOP  (clear alpine day: peaks, pine valley, domed stone village, snow)
# ==============================================================================
MINK = (36, 36, 54)                     # blue-black pen line
STONE_LIT, STONE_MID, STONE_DARK = (218,213,214), (166,160,174), (106,102,128)
SNOW, SNOW_SHADE = (246,247,250), (186,194,222)

# ---- background --------------------------------------------------------------
def jagged(rng, pts, rough=3.0, step=5):
    """Break a smooth ridge line into craggy points."""
    out = [pts[0]]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(1, int(abs(x1-x0)//step))
        for i in range(1, n+1):
            t = i/n; j = rng.uniform(-rough, rough) if i < n else 0
            out.append((x0+(x1-x0)*t, y0+(y1-y0)*t+j))
    return out

def peak(d, rng, cx, top, half, base, lit, dark, snow=True):
    """One craggy summit: sunlit left face, shadowed right face, snow cap with streaks."""
    left = jagged(rng, [(cx-half, base), (cx-half*0.45, top+(base-top)*0.48), (cx, top)], 3)
    right = jagged(rng, [(cx, top), (cx+half*0.4, top+(base-top)*0.42), (cx+half, base)], 3)
    d.polygon(left+right[1:], fill=lit)
    spine = jagged(rng, [(cx, top), (cx-half*0.05, top+(base-top)*0.45), (cx+half*0.22, base)], 3, 3)
    d.polygon(right+spine[::-1], fill=dark)
    if snow:
        h = (base-top)*0.40
        cap = [p for p in left if p[1] <= top+h] + [p for p in right[1:] if p[1] <= top+h]
        x0, x1 = cap[0][0], cap[-1][0]
        teeth = [(x1-(x1-x0)*i/8, top+h+(rng.uniform(2, 9) if i % 2 else -rng.uniform(2, 7))) for i in range(1, 8)]
        d.polygon(cap+teeth, fill=SNOW)
        d.polygon([(cx, top+1)] + [p for p in right[1:] if p[1] <= top+h] + [(cx+half*0.1, top+h*0.85), (cx-half*0.02, top+h*0.45)], fill=SNOW_SHADE)
    for _ in range(int(half/3)):                                 # pen strokes down the faces
        t = rng.uniform(0.25, 0.9); y = top+(base-top)*t; x = cx+rng.uniform(-0.7, 0.75)*half*t
        L = rng.uniform(3, 9); s = -0.5 if x < cx else 0.5
        d.line([(x, y), (x+s*L, min(base, y+L))], fill=dark if x < cx else MINK)
    d.line(left+right[1:], fill=(72,82,122))

def alpine_backdrop(seed):
    rng = random.Random(seed+21); r = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:W]
    a = np.zeros((H, W, 3), np.uint8)
    a[:] = banded(np.clip(yy/88, 0, 0.999), [(48,100,176),(66,124,196),(90,150,212),(122,176,224),(160,200,234),(200,224,240)])
    img = Image.fromarray(a)
    for c in ((178,42,66,20),(250,24,54,15),(128,20,40,10),(338,56,46,16),(28,18,46,11)):
        img = cloud(img, *c, rng)
    d = ImageDraw.Draw(img)
    for cx, top, half in ((122,48,40),(170,56,34),(214,40,44),(338,34,48)):       # hazy far range
        peak(d, rng, cx, top-5, half, 95, (146,164,204), (112,128,176))
    for cx, top, half in ((256,24,46),(292,38,38),(150,66,30)):                    # nearer summits
        peak(d, rng, cx, top-5, half, 96, (174,172,188), (108,110,146))
    return img

def valley(img, seed):
    """Green valley floor with forested slopes and a winding river."""
    rng = random.Random(seed+31); d = ImageDraw.Draw(img)
    for pts, col in (([(96,83),(132,76),(168,86),(205,80),(245,90),(290,73),(350,79)], (82,116,104)),
                     ([(96,94),(150,88),(196,98),(238,93),(262,94),(300,91),(350,84)], (126,154,88))):
        ridge = jagged(rng, pts, 1.5, 6)
        d.polygon(ridge+[(350,135),(96,135)], fill=col)
    for y, col in ((104,(150,172,92)), (109,(168,180,104))):
        d.polygon(jagged(rng, [(110,y+3),(190,y),(270,y+4),(350,y)], 1.5, 8)+[(350,135),(110,135)], fill=col)
    river = [(238,93),(231,95),(226,97),(230,99),(240,101),(243,103),(235,105),(220,107),(213,109),(217,112),(228,115),(214,119),(196,125)]
    for i, (p, q) in enumerate(zip(river, river[1:])):
        d.line([p, q], fill=(70,120,170), width=2+i//2)
        d.line([p, q], fill=(158,212,232), width=1+i//4)
    for _ in range(430):                                         # distant pine forest in clumps
        cx = rng.choice((126,146,172,198,262,284,306,330)); y = rng.uniform(83, 114)
        x = cx+rng.gauss(0, 7)
        if any(seg_dist((x, y), p, q) < 5 for p, q in zip(river, river[1:])): continue
        h = 2+int((y-83)/9)
        d.polygon([(x-h*0.6, y), (x, y-h-1), (x+h*0.6, y)], fill=rng.choice([(40,76,66),(54,92,72),(32,62,62)]))

def snowfield(img, seed):
    """Foreground ground: wind-blown snow over grey rock. Returns the picture and the ground edge."""
    r = np.random.default_rng(seed+41); yy, xx = np.mgrid[0:H, 0:W]
    edge = 112 + 4*np.sin(np.arange(W)/31+0.7) + 7*(value_noise(r, (2, W), 18)[0]-0.5)
    n = 0.55*value_noise(r, (H, W), 38)+0.30*value_noise(r, (H, W), 13)+0.15*value_noise(r, (H, W), 5)
    drift = np.sin(yy*0.21 - xx*0.055 + 5*value_noise(r, (H, W), 44))
    light = np.clip((n-0.5)*1.5 + 0.10*drift + 0.60, 0, 0.999)
    cols = banded(light, [(108,106,128),(136,134,154),(168,168,188),(194,200,222),(214,220,236),(232,236,244),(247,248,250)])
    a = np.array(img); ground = yy >= edge[None, :]; a[ground] = cols[ground]
    img = Image.fromarray(a); d = ImageDraw.Draw(img)
    for x in range(W):
        d.point((x, int(edge[x])), (92,92,120)); d.point((x, int(edge[x])+1), SNOW)
    rng = random.Random(seed+43)
    for _ in range(170):                                         # hatching where the rock shows through
        x, y = rng.randrange(W), rng.randint(120, 270)
        if light[y, x] < 0.40:
            for k in range(rng.randint(2, 4)):
                d.line([(x+k*3, y), (x+k*3-3, y+rng.randint(2, 5))], fill=(74,72,98))
    return img, edge

# ---- scenery -----------------------------------------------------------------
def dome_house(d, x, y, w, h, door=False):
    """Round-roofed stone house; (x, y) = bottom centre."""
    x, y = int(x), int(y); half = w//2; roof = max(4, w*2//5); wall = y-h
    d.rectangle([x-half, wall, x+half, y], fill=STONE_LIT, outline=MINK)
    d.rectangle([x+half//2, wall+1, x+half-1, y-1], fill=STONE_MID)
    d.pieslice([x-half-1, wall-roof, x+half+1, wall+roof], 180, 360, fill=(180,174,186), outline=MINK)
    d.arc([x-half+1, wall-roof+2, x+half-3, wall+roof-2], 190, 262, fill=SNOW, width=2)
    d.arc([x-half//3, wall-roof+1, x+half-1, wall+roof-1], 285, 355, fill=STONE_DARK, width=2)
    d.line([(x-half-1, wall), (x+half+1, wall)], fill=MINK)
    for wx in ([x-half//2] if w < 18 else [x-half//2-1, x+1]):  # arched windows
        d.rectangle([wx, wall+4, wx+2, min(y-2, wall+8)], fill=(58,54,80))
        d.point((wx+1, wall+3), (58,54,80))
    if door:
        d.rectangle([x+half//2-2, y-7, x+half//2+1, y-1], fill=(104,70,56), outline=MINK)

def vault_house(d, x, y, w, h):
    """Long barrel-vaulted hall seen at an angle; (x, y) = bottom left of the arched gable."""
    gw, run, rise = w*2//5, w*3//5, 0                           # gable width, roof length, level base
    wall = y-h; r = gw//2; cx = x+r
    d.polygon([(x+gw,y),(x+gw+run,y-rise),(x+gw+run,wall-rise),(x+gw,wall)], fill=STONE_MID, outline=MINK)
    d.polygon([(cx,wall-r),(cx+run,wall-r-rise),(x+gw+run,wall-rise),(x+gw,wall)], fill=(180,174,186), outline=MINK)
    d.line([(cx+1,wall-r+1),(cx+run-1,wall-r-rise+1)], fill=SNOW, width=2)
    d.rectangle([x, wall, x+gw, y], fill=STONE_LIT, outline=MINK)
    d.pieslice([x, wall-r, x+gw, wall+r], 180, 360, fill=STONE_LIT, outline=MINK)
    d.line([(x+1, wall), (x+gw-1, wall)], fill=STONE_LIT)
    d.rectangle([cx-1, wall-1, cx+1, wall+3], fill=(58,54,80)); d.point((cx, wall-2), (58,54,80))
    for wx in range(x+gw+4, x+gw+run-3, 7):
        d.rectangle([wx, wall+3, wx+2, wall+6], fill=(58,54,80))

def terrace(d, rng, top, right):
    """Solid rock shelf: flat on top (houses stand at y = top), reaching down to the ground."""
    shelf = [(-2,top),(right,top),(right+6,top+7),(right+9,top+13),(right+15,121),(-2,121)]
    d.polygon(shelf, fill=STONE_MID, outline=MINK)
    d.line([(0,top+1),(right-1,top+1)], fill=SNOW, width=2)
    for x in range(4, right+4, 6):                              # cracks in the rock face
        y = top+rng.randint(4, 9)
        d.line([(x, y), (x-rng.randint(0, 3), y+rng.randint(4, 8))], fill=STONE_DARK)

def stone_village(d, seed):
    """Terraced village on a rocky hill at the upper left."""
    rng = random.Random(seed+51)
    # back row
    terrace(d, rng, 62, 104)
    for x, w, h in ((13,18,12),(52,22,13)):
        dome_house(d, x, 62, w, h)
    vault_house(d, 68, 62, 34, 10)
    d.rectangle([28,36,36,62], fill=STONE_LIT, outline=MINK); d.rectangle([33,37,35,61], fill=STONE_MID)   # bell tower
    d.pieslice([27,30,37,42], 180, 360, fill=(180,174,186), outline=MINK)
    d.rectangle([30,40,33,45], fill=(58,54,80)); d.point((31,43), (240,196,88))
    d.line([(32,30),(32,24)], fill=MINK); d.polygon([(33,24),(40,26),(33,28)], fill=(196,70,66))
    # middle row
    terrace(d, rng, 82, 118)
    vault_house(d, 3, 82, 34, 10)
    for x, w, h in ((50,20,11),(70,14,9)):
        dome_house(d, x, 82, w, h)
    vault_house(d, 82, 82, 32, 10)
    # front row
    terrace(d, rng, 101, 134)
    for x, w, h, door in ((13,20,12,False),(36,22,13,True),(106,18,10,True),(126,13,8,False)):
        dome_house(d, x, 101, w, h, door)
    vault_house(d, 54, 101, 38, 11)
    # retaining wall under the front row, sitting on the snow
    d.polygon([(-2,103),(132,103),(139,119),(104,121),(60,119),(26,122),(-2,120)], fill=(140,134,152), outline=MINK)
    for y in (108, 113):
        d.line([(0,y),(134,y)], fill=(96,92,118))
    for i, x in enumerate(range(5, 132, 9)):
        y = 104+(i % 2)*5
        d.line([(x, y), (x, y+3)], fill=(96,92,118))
    d.line([(0,102),(131,102)], fill=SNOW, width=2)
    for x, y, r in ((12,122,6),(48,122,5),(92,122,7),(142,120,8)):
        alpine_rock(d, x, y, r)

def crag(d, seed):
    """Tall rock face framing the right side."""
    rng = random.Random(seed+61)
    face = jagged(rng, [(352,16),(338,22),(332,42),(318,52),(322,70),(308,82),(312,98),(298,112),(305,124),(352,134)], 2.5, 4)
    d.polygon(face+[(352,134)], fill=(150,146,158), outline=MINK)
    d.polygon([(352,26),(340,34),(338,58),(330,74),(333,96),(322,112),(330,126),(352,130)], fill=(98,96,120))
    d.line([(338,23),(333,42),(320,52),(323,70),(310,82),(313,97),(300,112)], fill=STONE_LIT, width=3)
    for _ in range(70):
        y = rng.randint(34, 124); x = rng.randint(int(np.interp(y, [34,82,112,124], [338,314,302,310])), 348)
        d.line([(x, y), (x-rng.randint(0, 3), y+rng.randint(4, 10))], fill=MINK)
    for x, y, w in ((332,43,12),(318,53,9),(309,83,10),(299,113,12),(342,22,10)):
        d.line([(x, y), (x+w, y+1)], fill=SNOW, width=2)

def pine(d, x, y, h, snowy=True):
    x, y, h = int(x), int(y), int(h)
    d.ellipse([x-h//4, y-1, x+h//3+2, y+2], fill=(150,156,190))
    d.line([(x, y), (x, y-3)], fill=(86,58,48), width=2)
    for k in range(3):
        base = y-2-k*h//4; half = max(2, int(h*(0.36-0.08*k))); tip = base-max(4, int(h*0.46))
        d.polygon([(x-half, base), (x, tip), (x+half, base)], fill=(48,86,74), outline=MINK)
        d.polygon([(x, tip+1), (x+half-1, base-1), (x, base-1)], fill=(30,60,62))
        if snowy: d.line([(x-half+1, base-1), (x, tip+1)], fill=SNOW)

def alpine_rock(d, x, y, s):
    d.polygon([(x-s,y),(x-s*0.75,y-s*0.65),(x-s*0.15,y-s),(x+s*0.55,y-s*0.8),(x+s,y)], fill=STONE_MID, outline=MINK)
    d.polygon([(x+s*0.1,y-s*0.85),(x+s*0.55,y-s*0.75),(x+s*0.9,y-1),(x+s*0.2,y-1)], fill=STONE_DARK)
    d.line([(x-s*0.7,y-s*0.65),(x-s*0.15,y-s+1),(x+s*0.45,y-s*0.8)], fill=SNOW, width=2 if s >= 5 else 1)

GOAT = [".......h.h",
        "........hh",
        ".......www",
        ".wwwwwwwdw",
        "wwwwwwwww.",
        ".wwssssw..",
        ".s.s..s.s.",
        ".d.d..d.d."]

def foreground_ledge(img, seed):
    """Dark rock lip along the bottom with snow, pines and mountain goats."""
    rng = random.Random(seed+71); d = ImageDraw.Draw(img)
    lip = jagged(rng, [(-2,276),(28,272),(62,283),(112,279),(158,288),(206,280),(256,285),(300,272),(352,277)], 2.5, 7)
    d.polygon(lip+[(352,302),(-2,302)], fill=(78,74,98), outline=MINK)
    for x, y in lip:
        for k in range(3):
            sx = x+k*2+rng.uniform(-2, 2); sy = y+5+rng.uniform(0, 8)
            d.line([(sx, sy), (sx-rng.uniform(2, 6), sy+rng.uniform(6, 14))], fill=rng.choice([MINK,MINK,(122,118,144)]))
    d.line([(x, y+1) for x, y in lip], fill=SNOW, width=4)
    d.line([(x, y+4) for x, y in lip], fill=SNOW_SHADE)
    for x, y, h in ((12,298,52),(33,302,34),(318,300,38),(338,296,60)):
        pine(d, x, y, h)
    for x, y, flip in ((126,280,False),(143,282,False),(232,282,True)):
        stamp(img, GOAT, {'w':(236,230,216),'s':(184,172,160),'d':(66,54,56),'h':(150,116,78)}, x, y, flip=flip)
    d = ImageDraw.Draw(img)
    for x, y, s in ((70,298,13),(196,303,15),(280,297,10)):
        alpine_rock(d, x, y, s)

def eagles(d, pts):
    for x, y, s in pts:
        d.line([(x-s,y-2),(x-s//2,y-1),(x,y+1),(x+s//2,y-1),(x+s,y-2)], fill=MINK, width=1)
        d.line([(x-1,y+1),(x+1,y+1)], fill=MINK, width=2)

# ---- track placement ---------------------------------------------------------
SNOW_TOP = 134                          # highest track point: below the forest and village

def mountain_point(x, y, yr):
    """Like _low(), but squeezed into the snowfield (SNOW_TOP .. BOTTOM)."""
    px, py = _low(x, y, yr)
    return px, SNOW_TOP + (py-TOP)*(BOTTOM-SNOW_TOP)/(BOTTOM-TOP)

# ---- the full picture --------------------------------------------------------
def render_mountain(g, seed=3, out='mountain.png', numbers=True):
    rng = random.Random(seed)
    yr = year_range(g)
    # sky, peaks, valley, ground, village and rock face
    img = alpine_backdrop(seed)
    valley(img, seed)
    img, edge = snowfield(img, seed)
    d = ImageDraw.Draw(img)
    stone_village(d, seed); crag(d, seed)
    # roads
    P = placer(g, 'mountain')
    segs = road_segments(g, P)
    nodes = [P(v) for v in g.vertices.values()]
    scenic_roads(d, g, segs, nodes, edge=(70,52,54), surface=(190,156,118), centre_dot=(232,208,170))
    # scenery kept clear of the roads, drawn back to front
    taken = []; items = []
    for kind, count, road_gap, own_gap in (('pine',26,10,13),('rock',24,9,11),('grass',90,6,5),('pebble',70,5,4)):
        road_gap += ROAD_PAD
        made = tries = 0
        while made < count and tries < 6000:
            tries += 1; x, y = rng.uniform(8, W-8), rng.uniform(122, 268)
            if kind == 'pine' and 135 < y < 240 and 55 < x < 295 and rng.random() < 0.6: continue
            size = 0.55+0.45*(y-120)/150
            spots = [(x, y-24*size*q) for q in (0, 0.4, 0.8)] if kind == 'pine' else [(x, y)]
            if (y > edge[int(x)]+6 and all(seg_dist(p, a, b) > road_gap for p in spots for a, b in segs)
                    and all(math.hypot(p[0]-nx, p[1]-ny) > road_gap+4 for p in spots for nx, ny in nodes)
                    and all(math.hypot(x-px, y-py) > own_gap for px, py in taken)):
                taken.append((x, y)); items.append((y, x, kind)); made += 1
    for y, x, kind in sorted(items):
        size = 0.55+0.45*(y-120)/150
        if kind == 'pine': pine(d, x, y, 24*size*rng.uniform(0.8, 1.15))
        elif kind == 'rock': alpine_rock(d, x, y, max(3, 8*size*rng.uniform(0.65, 1.2)))
        elif kind == 'grass':
            c = rng.choice([(124,120,74),(150,132,82),(92,106,76)])
            for dx in (-2, 0, 2): d.line([(x, y), (x+dx, y-rng.randint(2, 4))], fill=c)
        else:
            d.line([(x, y), (x+rng.randint(1, 2), y)], fill=(104,100,124))
    # landmarks
    scenic_landmarks(img, d, g, P, post=MINK, flag_red=(212,40,58), bolt_yellow=(255,206,40))
    # foreground
    foreground_ledge(img, seed)
    d = ImageDraw.Draw(img)
    eagles(d, [(104,36,6),(120,45,4),(196,22,5)])
    where = lambda v: tuple(c*SCALE for c in P(v))
    return save_picture(img, g, out, numbers, where, (20, -30), 16)


# ==============================================================================
# 6. PALM NIGHT  (dream-lit haunted desert: clawed spires, swirling dunes, a glowing bone trail)
# ==============================================================================
ABYSS = (10, 22, 52)                    # darkest line colour of the night
PALM_TOP = 128                          # highest track point
BONE, BONE_SHADE = (214,238,222), (116,174,184)

def palm_point(x, y, yr):
    """Like _low(), but squeezed into the dune field (PALM_TOP .. BOTTOM)."""
    px, py = _low(x, y, yr)
    return px, PALM_TOP + (py-TOP)*(BOTTOM-PALM_TOP)/(BOTTOM-TOP)

# ---- sky and ground ----------------------------------------------------------
def tint_glow(img, cx, cy, rx, ry, colour, strength):
    """Soft coloured haze."""
    yy, xx = np.mgrid[0:H, 0:W]; a = np.asarray(img).astype(np.float32)
    g = np.exp(-(((xx-cx)/rx)**2+((yy-cy)/ry)**2))[..., None]*strength
    return Image.fromarray(np.clip(a*(1-g)+np.array(colour)*g, 0, 255).astype(np.uint8))

def dream_sky(seed):
    yy, xx = np.mgrid[0:H, 0:W]
    warp = value_noise(np.random.default_rng(seed+3), (H, W), 46)
    field = np.clip(yy/108 + 0.20*(warp-0.5), 0, 0.999)
    img = Image.fromarray(banded(field, [(18,44,98),(18,66,118),(18,92,132),(22,118,138),(34,146,142),(58,172,148),(96,196,158),(146,218,176)]))
    img = tint_glow(img, 52, 38, 66, 44, (150,112,214), 0.70)    # violet bloom round the moon
    img = tint_glow(img, 210, 18, 74, 30, (70,210,130), 0.45)    # sickly green aurora
    img = tint_glow(img, 346, 70, 64, 46, (66,92,200), 0.55)
    img = tint_glow(img, 58, 30, 17, 15, (255,196,150), 0.75)    # warm moon halo
    d = ImageDraw.Draw(img); rng = random.Random(seed+13)
    for _ in range(190):
        x, y = rng.randrange(W), int(rng.random()**1.4*92)
        d.point((x, y), rng.choice([(236,255,246),(176,232,226),(130,190,214)]))
    for _ in range(13):                                          # bright twinkling stars
        x, y = rng.randint(4, W-5), rng.randint(3, 66)
        d.line([(x-2, y), (x+2, y)], fill=(160,224,222)); d.line([(x, y-2), (x, y+2)], fill=(160,224,222))
        d.point((x, y), (255,255,255))
    # thin crooked crescent moon
    yy, xx = np.mgrid[0:H, 0:W]; a = np.array(img)
    moon = ((xx-58)**2+(yy-30)**2 <= 100) & ~((xx-52)**2+(yy-26)**2 <= 92)
    a[moon] = (255,226,138)
    a[moon & ((xx-60)**2+(yy-32)**2 > 56)] = (255,248,200)
    return Image.fromarray(a)

def horizon_rocks(d, seed):
    """Two hazy layers of broken, jagged badlands."""
    rng = random.Random(seed+23)
    for base, colour, rim, tall in ((100,(44,124,146),(104,196,176),20), (108,(28,86,128),(66,158,168),14)):
        x = -4; top = [(-4, base)]
        while x < W+4:
            w = rng.randint(7, 20); h = rng.randint(3, tall)
            top += [(x+w*0.25, base-h*0.45), (x+w*0.45+rng.randint(-2, 4), base-h), (x+w*0.62, base-h*0.55), (x+w, base-rng.randint(0, 4))]
            x += w
        d.polygon(top+[(W+4, 130), (-4, 130)], fill=colour)
        d.line(top, fill=rim)

def dune_field(img, seed):
    """Foreground: sand frozen in swirling, rippling folds."""
    r = np.random.default_rng(seed+33); yy, xx = np.mgrid[0:H, 0:W]
    edge = 108 + 5*np.sin(np.arange(W)/27+2.1) + 7*(value_noise(r, (2, W), 22)[0]-0.5)
    warp = value_noise(r, (H, W), 52); fine = value_noise(r, (H, W), 17)
    depth = (yy-108)/(H-108)
    phase = (yy*0.115 + 1.5*np.sin(xx*0.026 + 4.2*warp) + 2.6*fine) % 1.0
    fold = np.where(phase < 0.72, phase/0.72, (1-phase)/0.28)    # long slope up, sharp drop
    light = np.clip(0.56*fold + 0.34*(1-depth) + 0.30*(warp-0.5) + 0.05, 0, 0.999)
    cols = banded(light, [(14,32,72),(17,43,87),(20,55,101),(24,68,113),(29,83,123),(36,100,131),(46,118,139),(62,138,148)])
    a = np.array(img); ground = yy >= edge[None, :]; a[ground] = cols[ground]
    crest = ground & (phase > 0.70) & (np.roll(phase, 1, 0) <= 0.70) & (warp > 0.38)
    a[crest] = (80,160,162)
    img = Image.fromarray(a)
    img = tint_glow(img, 292, 176, 90, 52, (96,84,176), 0.34)     # violet and green pools on the sand
    img = tint_glow(img, 92, 232, 96, 46, (44,150,134), 0.28)
    d = ImageDraw.Draw(img)
    for x in range(W): d.point((x, int(edge[x])), (132,210,188))
    return img, edge

# ---- the spires --------------------------------------------------------------
def claw_spire(d, rng, x, y, h, width, lean, hook=1, colours=None, barbs=True):
    """A crooked, hooked rock claw bursting from the sand. (x, y) = base centre.
    lean = sideways drift of the shaft; hook = which way the tip curls (-1 or 1)."""
    body, shade, rim = colours or ((24,60,100), (12,30,66), (112,214,190))
    p0, p1 = (x, y), (x+lean*0.15, y-h*0.62)
    p2, p3 = (x+lean*1.05, y-h*1.10), (x+lean+hook*h*0.26, y-h*0.90)
    N = 22; left = []; right = []; mid = []
    for i in range(N+1):
        t = i/N; u = 1-t
        px = u**3*p0[0]+3*u*u*t*p1[0]+3*u*t*t*p2[0]+t**3*p3[0]
        py = u**3*p0[1]+3*u*u*t*p1[1]+3*u*t*t*p2[1]+t**3*p3[1]
        qx = 3*u*u*(p1[0]-p0[0])+6*u*t*(p2[0]-p1[0])+3*t*t*(p3[0]-p2[0])
        qy = 3*u*u*(p1[1]-p0[1])+6*u*t*(p2[1]-p1[1])+3*t*t*(p3[1]-p2[1])
        L = math.hypot(qx, qy) or 1; nx, ny = -qy/L, qx/L         # normal to the shaft
        knuckle = 1 + (0.22 if i % 5 == 2 else 0) + rng.uniform(-0.10, 0.10)
        wd = (width/2)*((1-t)**0.75)*knuckle*(1.0 + 0.9*max(0, 0.16-t)/0.16)
        left.append((px+nx*wd, py+ny*wd)); right.append((px-nx*wd, py-ny*wd)); mid.append((px, py))
    outline = left + right[::-1]
    if barbs:                                                    # thorns jutting off both sides
        for side, idxs in ((left, (5, 10, 15)), (right, (7, 13))):
            for i in idxs:
                ax, ay = side[i]; bx, by = side[i+2]; cx, cy = mid[i]
                ox, oy = ax-cx, ay-cy; L = math.hypot(ox, oy) or 1
                reach = width*0.55*(1-i/N)+2
                tip = (ax+ox/L*reach, ay+oy/L*reach-reach*0.75)
                d.polygon([(ax, ay), tip, (bx, by)], fill=shade, outline=ABYSS)
                d.line([(ax, ay), tip], fill=rim)
    d.polygon(outline, fill=body, outline=ABYSS)
    d.polygon(mid + right[::-1], fill=shade)
    lit = left if sum(p[0] for p in left) < sum(p[0] for p in right) else right      # moonlight from the left
    d.line(lit[1:-1], fill=rim, width=2 if width > 12 else 1)
    if width > 7:
        for i in range(2, N-3, 3):                               # twisted strata
            a_, b_ = left[i], mid[i+2]
            d.line([a_, ((a_[0]+b_[0])/2+1, (a_[1]+b_[1])/2), b_], fill=ABYSS)
    d.ellipse([x-width*0.9, y-2, x+width*0.9, y+3], fill=shade)  # sand piled at the root
    d.line([(x-width*0.9, y), (x-width*0.3, y-2), (x+width*0.2, y)], fill=(86,168,164))

def devils_hand(d, seed):
    """Five colossal claws curling up from the horizon, like a hand closing on the desert."""
    rng = random.Random(seed+43)
    hazy = ((26,84,124), (16,60,104), (104,200,180))
    for x, y, h, wd, lean, hook in ((168,112,30,10,-22,-1),(192,110,58,12,-14,-1),(214,111,76,14,2,1),(238,110,62,12,15,1),(258,112,42,10,20,1)):
        claw_spire(d, rng, x, y, h, wd, lean, hook, hazy)
    d.polygon([(150,114),(172,104),(196,108),(214,101),(236,107),(258,104),(280,115)], fill=(22,70,112))
    d.line([(150,114),(172,104),(196,108),(214,101),(236,107),(258,104),(280,115)], fill=(78,168,170))

def rock_arch(d, rng, x, y, r, colours=((26,66,104),(14,36,74),(104,204,184))):
    """Bent, broken stone arch like a buried rib."""
    body, shade, rim = colours
    outer = []; inner = []
    for i in range(13):
        a = math.pi + math.pi*i/12; j = rng.uniform(0.88, 1.18)
        outer.append((x+math.cos(a)*r*j, y+math.sin(a)*r*1.05*j))
        inner.append((x+math.cos(a)*r*0.52+1, y+math.sin(a)*r*0.60))
    d.polygon(outer+inner[::-1], fill=body, outline=ABYSS)
    d.polygon(outer[7:]+inner[7:][::-1], fill=shade)
    d.line(outer[1:8], fill=rim)
    for i in (2, 4, 8, 10): d.line([outer[i], inner[i]], fill=ABYSS)

def skull(img, x, y, flip=False):
    stamp(img, SKULL, {'b':BONE, 's':BONE_SHADE, 'e':ABYSS, 'h':(150,196,190)}, x, y, flip=flip)

SKULL = ["h.........h",
         "hh.......hh",
         ".hhbbbbbhh.",
         "...bbbbb...",
         "..bebbbeb..",
         "..bbbbbbs..",
         "...sbbbs...",
         "....bsb...."]

def ribcage(d, x, y, s):
    """Half-buried ribs of something large."""
    d.line([(x-s*5, y), (x+s*5, y-2)], fill=ABYSS, width=3)
    for k in range(5):
        bx = x-s*4+k*s*2; hgt = s*(5-abs(k-2))
        pts = [(bx-1, y), (bx-3, y-hgt*0.6), (bx-1, y-hgt), (bx+3, y-hgt-1)]
        d.line([(px+1, py+1) for px, py in pts], fill=ABYSS, width=2)
        d.line(pts, fill=BONE, width=1)
    d.line([(x-s*5, y-1), (x+s*5, y-3)], fill=BONE_SHADE)

def watching_eyes(img, x, y, colour):
    d = ImageDraw.Draw(img)
    d.ellipse([x-5, y-3, x+8, y+3], fill=ABYSS)
    d.line([(x-3, y-1), (x-1, y)], fill=colour); d.line([(x+4, y), (x+6, y-1)], fill=colour)
    d.point((x-1, y+1), colour); d.point((x+4, y+1), colour)

# ---- the track ---------------------------------------------------------------
def snake_path(a, b, twist):
    """Gently S-shaped line from a to b. It still passes through both ends and the midpoint."""
    L = math.hypot(b[0]-a[0], b[1]-a[1]) or 1
    nx, ny = -(b[1]-a[1])/L, (b[0]-a[0])/L
    amp = twist*min(3.2, L/18)
    n = max(8, int(L/2))
    return [(a[0]+(b[0]-a[0])*i/n + nx*amp*math.sin(2*math.pi*i/n),
             a[1]+(b[1]-a[1])*i/n + ny*amp*math.sin(2*math.pi*i/n)) for i in range(n+1)]

def spirit_trail(img, g, segs, nodes, seed):
    """Winding pale trail: violet aura, dark trench, bony teeth on the verges, glowing centre."""
    paths = [snake_path(a, b, 1 if e.id % 2 else -1) for (a, b), e in zip(segs, g.edges.values())]
    # soft aura under the whole network
    mask = Image.new('L', (W, H), 0); md = ImageDraw.Draw(mask)
    for p in paths: md.line(p, fill=255, width=ROAD_EDGE+4, joint='curve')
    soft = np.asarray(mask.filter(ImageFilter.GaussianBlur(3))).astype(np.float32)[..., None]/255
    a = np.asarray(img).astype(np.float32)
    img = Image.fromarray(np.clip(a*(1-0.45*soft)+np.array([112,96,214])*0.45*soft, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    for p, e in zip(paths, g.edges.values()):                    # trench
        d.line(p, fill=ABYSS, width=SHORT_EDGE if e.shortcut else ROAD_EDGE, joint='curve')
    rng = random.Random(seed+53)
    for p, e in zip(paths, g.edges.values()):                    # teeth along both verges
        side = 1
        for i in range(3, len(p)-3, 4):
            (x0, y0), (x1, y1) = p[i-1], p[i+1]; L = math.hypot(x1-x0, y1-y0) or 1
            nx, ny = -(y1-y0)/L*side, (x1-x0)/L*side; side = -side
            x, y = p[i]; r0 = (SHORT_EDGE if e.shortcut else ROAD_EDGE)/2; r1 = r0+rng.uniform(2.6, 4.4)
            if any(math.hypot(x-nx_, y-ny_) < ROAD_EDGE*0.8 for nx_, ny_ in nodes): continue
            tx, ty = (x1-x0)/L, (y1-y0)/L
            tip = (x+nx*r1+tx*2, y+ny*r1+ty*2-1)                  # hooked along the road
            fang = [(x+nx*r0-tx*1.5, y+ny*r0-ty*1.5), tip, (x+nx*r0+tx*1.5, y+ny*r0+ty*1.5)]
            d.polygon(fang, fill=(168,140,214) if e.shortcut else BONE, outline=ABYSS)
    for p, e in zip(paths, g.edges.values()):                    # surface
        d.line(p, fill=(104,78,166) if e.shortcut else (156,214,196), width=SHORT_SURFACE if e.shortcut else ROAD_SURFACE, joint='curve')
    for p, e in zip(paths, g.edges.values()):
        if e.shortcut:                                           # cursed shortcut: broken violet embers
            for i in range(2, len(p)-1, 3): d.point(p[i], (244,176,255))
            continue
        d.line(p, fill=(220,250,226), width=1)                   # the spine ...
        for i in range(3, len(p)-3, 3):                          # ... and its vertebrae
            (x0, y0), (x1, y1) = p[i-1], p[i+1]; L = math.hypot(x1-x0, y1-y0) or 1
            nx, ny = -(y1-y0)/L*2, (x1-x0)/L*2; x, y = p[i]
            d.line([(x-nx, y-ny), (x+nx, y+ny)], fill=(68,122,142))
            d.point((x, y), (240,255,236))
        for i in range(ROAD_EDGE//2, len(p)-ROAD_EDGE//2, 3):    # lane dividers: dotted, one either side of the spine
            (x0, y0), (x1, y1) = p[i-1], p[i+1]; L = math.hypot(x1-x0, y1-y0) or 1
            nx, ny = -(y1-y0)/L*ROAD_SURFACE/LANES, (x1-x0)/L*ROAD_SURFACE/LANES; x, y = p[i]
            d.point((x+nx, y+ny), (236,255,244)); d.point((x-nx, y-ny), (236,255,244))
    for x, y in nodes:                                           # junctions: ringed stone pads
        pad = ROAD_EDGE*0.55
        d.ellipse([x-pad, y-pad*0.75, x+pad, y+pad*0.75], fill=(156,214,196), outline=ABYSS)
        d.arc([x-pad+1, y-pad*0.75+1, x+pad-1, y+pad*0.75-1], 190, 350, fill=(240,255,236))
    for (a_, b_), e in zip(segs, g.edges.values()):
        if e.directed: draw_chevrons(d, a_, b_, ABYSS)
        if e.obstacle: draw_rockslide(d, a_, b_)
    return img

# ---- the full picture --------------------------------------------------------
def render_palm_night(g, seed=1, out='palm_night.png', numbers=True):
    rng = random.Random(seed)
    yr = year_range(g)
    # sky, horizon and dunes
    img = dream_sky(seed); d = ImageDraw.Draw(img)
    horizon_rocks(d, seed); devils_hand(d, seed)
    img, edge = dune_field(img, seed)
    img = tint_glow(img, 175, 111, 230, 9, (130,214,196), 0.42)   # mist along the horizon
    d = ImageDraw.Draw(img)
    # the great claws that loom over the left and right of the desert
    art = random.Random(seed+63)
    claw_spire(d, art, 6, 134, 62, 17, -4, 1)
    claw_spire(d, art, 112, 124, 98, 27, 14, 1)
    claw_spire(d, art, 93, 124, 38, 12, -14, -1)
    claw_spire(d, art, 134, 123, 30, 10, 11, 1)
    claw_spire(d, art, 318, 128, 88, 22, -12, -1)
    claw_spire(d, art, 342, 132, 52, 14, 3, -1)
    rock_arch(d, art, 285, 118, 14)
    rock_arch(d, art, 47, 116, 10)
    # trail
    P = placer(g, 'palm_night')
    segs = road_segments(g, P)
    nodes = [P(v) for v in g.vertices.values()]
    img = spirit_trail(img, g, segs, nodes, seed); d = ImageDraw.Draw(img)
    # scenery kept clear of the trail, drawn back to front
    taken = []; items = []
    for kind, count, road_gap, own_gap in (('claw',20,10,16),('arch',4,14,22),('ribs',3,15,24),('skull',6,10,18),('shard',34,8,9),('pebble',80,6,4)):
        road_gap += ROAD_PAD
        made = tries = 0
        while made < count and tries < 6000:
            tries += 1; x, y = rng.uniform(8, W-8), rng.uniform(126, 270)
            size = 0.55+0.45*(y-120)/150
            if kind == 'claw':   spots = [(x, y-34*size*q) for q in (0, 0.35, 0.7, 1.0)]
            elif kind == 'arch': spots = [(x-9, y), (x+9, y), (x, y-11)]
            else:                spots = [(x, y), (x, y-4)]
            if (y > edge[int(x)]+8 and all(seg_dist(p, a, b) > road_gap for p in spots for a, b in segs)
                    and all(math.hypot(p[0]-nx, p[1]-ny) > road_gap+4 for p in spots for nx, ny in nodes)
                    and all(math.hypot(x-px, y-py) > own_gap for px, py in taken)):
                taken.append((x, y)); items.append((y, x, kind)); made += 1
    for y, x, kind in sorted(items):
        size = 0.55+0.45*(y-120)/150
        if kind == 'claw':
            lean = rng.choice((-1, 1))
            claw_spire(d, rng, x, y, 34*size*rng.uniform(0.75, 1.15), 11*size, lean*rng.uniform(3, 9)*size, lean)
        elif kind == 'arch': rock_arch(d, rng, x, y, 10*size)
        elif kind == 'ribs': ribcage(d, x, y, max(1.4, 2*size))
        elif kind == 'skull': skull(img, x, y, flip=rng.random() < 0.5)
        elif kind == 'shard':
            h = rng.uniform(4, 10)*size; k = rng.uniform(-3, 3)
            d.polygon([(x-3, y), (x+k, y-h), (x+2, y)], fill=(16,42,80), outline=ABYSS)
            d.line([(x-3, y), (x+k, y-h)], fill=(94,188,176))
        else:
            d.line([(x, y), (x+rng.randint(1, 2), y)], fill=ABYSS); d.point((x, y-1), (82,162,164))
    # landmarks
    scenic_landmarks(img, d, g, P, post=ABYSS, flag_red=(255,72,116), bolt_yellow=(255,232,110))
    # foreground: giant claws framing the view, bones in the sand
    claw_spire(d, art, 4, 312, 98, 30, -2, 1, ((14,34,72),(7,18,46),(86,184,174)))
    claw_spire(d, art, 33, 308, 40, 15, 10, 1, ((14,34,72),(7,18,46),(86,184,174)))
    claw_spire(d, art, 346, 314, 112, 32, -8, -1, ((14,34,72),(7,18,46),(86,184,174)))
    claw_spire(d, art, 314, 309, 38, 14, -9, -1, ((14,34,72),(7,18,46),(86,184,174)))
    lip = [(-2,288),(46,279),(92,290),(140,283),(188,292),(236,282),(286,291),(352,278)]
    d.polygon(lip+[(352,302),(-2,302)], fill=(8,20,50))
    d.line(lip, fill=(74,164,168))
    ribcage(d, 98, 298, 3.2); skull(img, 196, 297); skull(img, 262, 298, flip=True)
    # something is watching from the dark
    for x, y, c in ((57,293,(232,255,110)),(230,296,(255,92,120)),(150,296,(232,255,110)),(307,271,(232,255,110)),(16,248,(255,92,120))):
        watching_eyes(img, x, y, c)
    img = tint_glow(img, 0, 190, 40, 80, (120,100,210), 0.22)     # dreamy drifting colour
    img = tint_glow(img, 350, 205, 46, 74, (80,200,170), 0.20)
    where = lambda v: tuple(c*SCALE for c in P(v))
    return save_picture(img, g, out, numbers, where, (20, -30), 16)


# ==============================================================================
# 7. STYLE LIST, render() AND COMMAND LINE
# ==============================================================================
STYLES = {                              # name: (draw function, default seed)
    'coastal':    (render_coastal, 4),
    'desert':     (render_desert, 2),
    'mountain':   (render_mountain, 3),
    'palm_night': (render_palm_night, 1),
}
BUILTIN_STYLES = ('coastal', 'desert', 'mountain')      # for built-in circuits 0, 1, 2

# Where the bigger generated tracks sit: (top, bottom) of each scene's open ground.
BIG_BANDS = {'coastal': (106, 245), 'desert': (92, 262), 'mountain': (130, 264), 'palm_night': (118, 268)}
# (left, right) edges; kept clear of each scene's tall foreground pieces
BIG_SIDES = {'coastal': (15, W-15), 'desert': (18, W-30), 'mountain': (20, W-18), 'palm_night': (15, W-15)}

def placer(g, theme):
    """vertex -> low-res (x, y) for this circuit in this style. Generated 'big' circuits are
    stretched to fill the ground; other circuits keep their original placement."""
    yr = year_range(g)
    if not getattr(g, 'meta', {}).get('big'):
        base = {'coastal': _low, 'desert': _low, 'mountain': mountain_point, 'palm_night': palm_point}[theme]
        return lambda v: base(v.x, v.y, yr)
    xs = [v.x for v in g.vertices.values()]
    x0, x1 = min(xs), max(xs); left, right = BIG_SIDES[theme]; top, bottom = BIG_BANDS[theme]
    def place(v):
        t = (v.y-yr[0])/max(1, yr[1]-yr[0])
        x = left + (v.x-x0)/max(1, x1-x0)*(right-left)
        return W/2 + (x-W/2)*(0.93+0.07*t), top + t*(bottom-top)
    return place

def road_points(g, theme):
    """For the game: {edge id: [(x, y), ...]} in saved-picture pixels, from edge.u to edge.v,
    following exactly the roads drawn by that style."""
    flat = placer(g, theme)
    paths = {}
    for e in g.edges.values():
        p, q = flat(g.vertices[e.u]), flat(g.vertices[e.v])
        pts = snake_path(p, q, 1 if e.id % 2 else -1) if theme == 'palm_night' else [p, q]
        paths[e.id] = [(x*SCALE, y*SCALE) for x, y in pts]
    return paths

def render(g, theme='mountain', seed=None, out='background.png', numbers=True, bolts=True):
    """Draw circuit g in one of the four styles. Returns the output path.
    bolts=False leaves the nitro pickups off the picture (the game draws them live)."""
    if theme not in STYLES:
        raise ValueError(f"unknown theme '{theme}'; choose from {', '.join(STYLES)}")
    draw, default_seed = STYLES[theme]
    if seed is None: seed = getattr(g, 'meta', {}).get('seed', default_seed)
    had = getattr(g, 'paint_bolts', True); g.paint_bolts = bolts
    try: return draw(g, seed, out, numbers)
    finally: g.paint_bolts = had

if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('circuit', help='0, 1, 2 or a circuit JSON file')
    ap.add_argument('--theme', choices=list(STYLES), help='default: the style that matches the circuit')
    ap.add_argument('--out', default='background.png')
    a = ap.parse_args()
    if a.circuit in ('0', '1', '2'):
        g = build_circuit(int(a.circuit)); matching = BUILTIN_STYLES[int(a.circuit)]
    else:
        with open(a.circuit) as fh: g = from_json(json.load(fh))
        matching = 'palm_night' if g.meta.get('layout') == 'palm' else 'mountain'
    render(g, a.theme or matching, out=a.out); print('wrote', a.out)
