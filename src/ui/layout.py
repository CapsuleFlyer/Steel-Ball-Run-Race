"""Screen layout maths, kept free of Tkinter so it can be tested without a window.

The map picture is 1050 x 900 at zoom 1.0 (shape 7:6). The race screen makes it as big as the screen height
allows and keeps that shape; the standings panel takes the width that is left over.
"""
MAP_W, MAP_H = 1050, 900
SIDE_MIN = 360          # narrowest standings panel (pixels)
RIDER_SCALE = 1.15      # rider sprites are 80 x 64 at zoom 1.0, times this


def scale_sprite(img, size):
    """Resize a pixel-art sprite without the jagged, broken outlines plain nearest-neighbour makes at a
    non-whole scale: blow it up by a whole number first (every art pixel stays a clean block), then shrink
    that to the exact size with a smooth filter. Pillow premultiplies alpha, so edges get no dark fringe."""
    from PIL import Image
    k = max(1, -(-size[0]//img.width))
    if k > 1: img = img.resize((img.width*k, img.height*k), Image.NEAREST)
    return img.resize(size, Image.LANCZOS)


def map_layout(screen_w, screen_h, side_min=SIDE_MIN):
    """Biggest map that fits the screen height and still leaves side_min pixels for the panel.
    Returns zoom, map width/height (same 7:6 shape at any zoom) and the panel width."""
    zoom = max(0.5, min(screen_h/MAP_H, (screen_w-side_min)/MAP_W))
    mw, mh = int(MAP_W*zoom), int(MAP_H*zoom)
    return {'zoom': zoom, 'mw': mw, 'mh': mh, 'side': screen_w-mw}
