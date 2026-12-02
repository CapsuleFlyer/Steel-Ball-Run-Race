"""Rider faces for the cards and result screens, rebuilt from the portrait files by cutin.recover_art, so every
art pixel is one sharp block.  Pure Pillow + numpy, no Tkinter."""
from __future__ import annotations
from functools import lru_cache
import numpy as np
from PIL import Image
from src.ui import cutin, ui_theme as ui

SPRITES = ('johnny', 'gyro', 'diego', 'hotpants')     # rider id order (0 = the player)


@lru_cache(maxsize=8)
def art(sprite):
    """The portrait at one pixel per art pixel, backdrop removed.  A blank image if the portrait file is missing."""
    path = cutin.find_portrait(sprite)
    if not path:
        return Image.new('RGBA', (46, 46), (0, 0, 0, 0))
    with Image.open(path) as im:
        a = cutin.recover_art(im, cutin.RIDERS[sprite]['grid'])
    return Image.fromarray(np.dstack([a.round().astype(np.uint8), cutin.cut_backdrop(a)]), 'RGBA')


@lru_cache(maxsize=64)
def face(sprite, w, h, back='ink'):
    """w x h logical pixels of the face (1 art pixel = 1 pixel), centred between the eyes, on a flat colour."""
    img = art(sprite)
    eyes = cutin.RIDERS[sprite]['eyes']
    cx = (eyes[0][0]+eyes[1][0])/2*img.width
    cy = eyes[0][1]*img.height
    x0 = max(-4, min(int(round(cx-w/2)), img.width-w+4))
    y0 = max(-2, min(int(round(cy-h*0.42)), img.height-h+2))
    out = Image.new('RGBA', (w, h), ui.col(back)+(255,))
    layer = Image.new('RGBA', (w, h), (0, 0, 0, 0)); layer.paste(img, (-x0, -y0))
    out.alpha_composite(layer)
    return out


@lru_cache(maxsize=16)
def whole(sprite, scale=1):
    """The whole portrait, hard-edged, backdrop removed."""
    img = art(sprite)
    return img if scale == 1 else img.resize((img.width*scale, img.height*scale), Image.NEAREST)
