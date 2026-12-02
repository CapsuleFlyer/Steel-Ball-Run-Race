"""The tracks the game races on: every map is generated from a seed.

Same circuit + same seed = same track, same events and same opponent behaviour.
algorithms.build_circuit() keeps the old fixed layouts for tests and experiments.
"""
import random
from src.core.track_generator import generate, lap_route

CIRCUITS = ['Coastal Sprint', 'Desert Run', 'Mountain Loop', 'Palm Night']
THEMES = ['coastal', 'desert', 'mountain', 'palm_night']
MAX_SEED = 99999


def random_seed():
    return random.SystemRandom().randint(1, MAX_SEED)


def make_track(index, seed):
    """A big validated circuit. Each map gets its own layout, even for the same seed."""
    layout = 'palm' if CIRCUITS[index] == 'Palm Night' else 'free'
    for retry in range(20):             # deterministic fallback if a seed has no valid track
        try:
            return generate(seed*4+index+retry*1000003, layout, n=36, K=12,
                            name=CIRCUITS[index], big=True)
        except RuntimeError:
            continue
    raise RuntimeError(f'no valid track for seed {seed}')
