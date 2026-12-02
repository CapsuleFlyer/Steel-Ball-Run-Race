"""Turns held WASD / arrow keys into a road choice. No GUI code, so it can be tested."""
import math

KEYS = {'w': (0, -1), 'up': (0, -1), 's': (0, 1), 'down': (0, 1),
        'a': (-1, 0), 'left': (-1, 0), 'd': (1, 0), 'right': (1, 0)}
MAX_ANGLE = 80          # a road more than this far from the held direction is ignored
BACK_ANGLE = 45         # turning back needs a clearer press than choosing a new road


def direction(held):
    """Unit vector for the set of held key names, or None."""
    x = sum({KEYS[k][0] for k in held if k in KEYS})
    y = sum({KEYS[k][1] for k in held if k in KEYS})
    L = math.hypot(x, y)
    return (x/L, y/L) if L else None


def point_along(points, t):
    """Position and heading at fraction t (0..1) of a polyline."""
    lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
    want = max(0.0, min(1.0, t))*sum(lengths)
    for (a, b), L in zip(zip(points, points[1:]), lengths):
        if want <= L or (a, b) == (points[-2], points[-1]):
            f = min(1.0, want/L) if L else 0.0
            return (a[0]+(b[0]-a[0])*f, a[1]+(b[1]-a[1])*f), (b[0]-a[0], b[1]-a[1])
        want -= L


# Lane slot of each rider (Johnny, Gyro, Diego, Hot Pants) across the road, in lane widths from the centre line.
# A road has four lanes, so each rider gets one and riders on the same road never share a line.
LANES = (-0.5, 0.5, -1.5, 1.5)


STAGGER = 2.5          # a rider sits this many lane widths ahead (or behind) per lane slot, so a pack is not a wall


def lane_shift(heading, lane, spacing, progress):
    """(dx, dy) that moves a rider from the road's centre line into its lane.
    heading: direction of travel; lane: slot from LANES; spacing: one lane width in pixels; progress: 0..1 along
    the road. Besides the sideways move into the lane, each rider is placed a little ahead of or behind the
    rider in the next lane (STAGGER), so riders side by side stay readable even on roads drawn top-to-bottom,
    where a horse is wider than a lane. Both fade to nothing at the ends, where roads share a junction pad.
    Riders going opposite ways swap sides, like traffic."""
    hx, hy = heading; n = math.hypot(hx, hy)
    if not n: return 0.0, 0.0
    fan = min(1.0, 5*min(progress, 1-progress))
    side, along = lane*spacing*fan, lane*spacing*STAGGER*fan
    return (-hy*side+hx*along)/n, (hx*side+hy*along)/n


def angle_between(v, w):
    L = math.hypot(*v)*math.hypot(*w)
    if not L: return 180.0
    return math.degrees(math.acos(max(-1.0, min(1.0, (v[0]*w[0]+v[1]*w[1])/L))))


def road_from(roads, e, start):
    """Polyline of edge e, ordered so that it begins at vertex `start`."""
    return roads[e.id] if e.u == start else roads[e.id][::-1]


def road_angle(roads, e, start, want):
    # aim at a point a short way down the road, so a curve at the junction does not mislead
    points = road_from(roads, e, start)
    here, _ = point_along(points, 0.0)
    there, _ = point_along(points, 0.3)
    return angle_between(want, (there[0]-here[0], there[1]-here[1]))


def pick_road(race, racer, roads, want, came_from=None):
    """Neighbour vertex whose road best matches `want`, or None."""
    if want is None: return None
    best = None
    for v, e in race.usable(racer):
        a = road_angle(roads, e, racer.vertex, want)
        if a > (BACK_ANGLE if v == came_from else MAX_ANGLE): continue
        if best is None or (a, v) < best: best = (a, v)
    return best[1] if best else None


def wants_turn_back(racer, roads, want):
    """True when the held direction points back the way the racer is riding from."""
    if want is None or racer.target is None: return False
    _, heading = point_along(road_from(roads, racer.edge, racer.vertex), racer.progress)
    return angle_between(want, (-heading[0], -heading[1])) < BACK_ANGLE


def cycle_road(race, racer, roads, at, current, step):
    """Q / E: step through the usable roads at vertex `at`, in clockwise order."""
    keep = racer.vertex
    racer.vertex = at
    def bearing(item):
        v, e = item
        pts = road_from(roads, e, at)
        here, _ = point_along(pts, 0.0); there, _ = point_along(pts, 0.3)
        return (math.atan2(there[1]-here[1], there[0]-here[0]) % (2*math.pi), v)
    options = [v for v, _ in sorted(race.usable(racer), key=bearing)]
    racer.vertex = keep
    if not options: return None
    if current not in options: return options[0 if step > 0 else -1]
    return options[(options.index(current)+step) % len(options)]
