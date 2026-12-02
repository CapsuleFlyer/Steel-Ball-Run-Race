"""Where things live in the repository, so no module has to guess relative paths."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, 'assets')
FONTS = os.path.join(ASSETS, 'fonts')
SPRITES = os.path.join(ASSETS, 'sprites')
MUSIC = os.path.join(ASSETS, 'music')
SOUNDS = os.path.join(ASSETS, 'sounds')
VOICE = os.path.join(ASSETS, 'voice')
PORTRAIT_FOLDERS = (os.path.join(ASSETS, 'potraits'), os.path.join(ASSETS, 'portraits'))
DATA = os.path.join(ROOT, 'data')
SAVES = os.path.join(ROOT, 'saves')            # saved championship and hall of fame (git-ignored)
RESULTS = os.path.join(ROOT, 'experiments', 'results')
