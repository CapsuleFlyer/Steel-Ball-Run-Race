"""Slices the rider sprite sheets (80x64 cells, 11 columns, 18 rows)."""
import os
from PIL import Image
from src import paths

CELL = (80, 64)
FOLDER = paths.SPRITES
# (animation, facing): (sheet row, number of frames)
ROWS = {
    ('idle', 'right'): (0, 11), ('walk', 'right'): (2, 9), ('gallop', 'right'): (3, 8), ('sprint', 'right'): (4, 6),
    ('idle', 'left'): (5, 11),  ('walk', 'left'): (7, 9),  ('gallop', 'left'): (8, 8),  ('sprint', 'left'): (9, 6),
    ('idle', 'down'): (10, 4),  ('walk', 'down'): (11, 8), ('gallop', 'down'): (12, 8), ('sprint', 'down'): (13, 6),
    ('idle', 'up'): (14, 1),    ('walk', 'up'): (15, 8),   ('gallop', 'up'): (16, 8),   ('sprint', 'up'): (17, 6),
}
FPS = {'idle': 6, 'walk': 9, 'gallop': 12, 'sprint': 14}


def load(name):
    """{(animation, facing): [RGBA frames]} for one rider. Empty cells are skipped."""
    sheet = Image.open(os.path.join(FOLDER, name+'.png')).convert('RGBA')
    out = {}
    for key, (row, count) in ROWS.items():
        cells = [sheet.crop((c*CELL[0], row*CELL[1], (c+1)*CELL[0], (row+1)*CELL[1])) for c in range(count)]
        out[key] = [f for f in cells if f.getbbox()]
    return out


def facing(heading, previous='right'):
    dx, dy = heading
    if not dx and not dy: return previous
    if abs(dy) > abs(dx)*1.6: return 'down' if dy > 0 else 'up'
    return 'right' if dx > 0 else 'left'


def animation(racer):
    if racer.target is None or racer.done or racer.stop_left > 0: return 'idle'
    if racer.nitro_left > 0: return 'sprint'
    if racer.edge.speed_factor > 1: return 'walk'
    return 'gallop'


_CACHE = {}


def load_cached(name):
    """load() once per rider (the sheets are big), for the result and champion pages."""
    if name not in _CACHE:
        _CACHE[name] = load(name)
    return _CACHE[name]
