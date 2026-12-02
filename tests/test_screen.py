"""Fullscreen layout, wider roads and lanes. No window needed."""
import math, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))   # repo root, so `src` imports
from PIL import Image
from src.ui import layout, render_background as RB
from src.engine import controls
from src.core.tracks import make_track, THEMES


class LayoutTests(unittest.TestCase):
    def test_1080p_map_fills_the_screen_height_in_its_original_shape(self):
        f = layout.map_layout(1920, 1080)
        self.assertEqual(f['mh'], 1080)                                 # as tall as the screen
        self.assertAlmostEqual(f['mw']/f['mh'], 1050/900, places=2)     # aspect ratio kept (7:6)
        self.assertGreaterEqual(f['side'], layout.SIDE_MIN)             # standings panel still fits
        self.assertEqual(f['mw']+f['side'], 1920)                       # nothing is left over or cut off
        self.assertGreater(f['zoom'], 1.1)                              # bigger than the old 1.0 map

    def test_every_common_screen_fits_and_keeps_the_shape(self):
        for sw, sh in ((1920, 1080), (1366, 768), (1280, 720), (2560, 1440), (1600, 900), (1280, 1024), (3840, 2160)):
            f = layout.map_layout(sw, sh)
            self.assertLessEqual(f['mh'], sh, (sw, sh)); self.assertLessEqual(f['mw'], sw, (sw, sh))
            self.assertAlmostEqual(f['mw']/f['mh'], 1050/900, delta=0.02, msg=(sw, sh))
            if sw >= 1280: self.assertGreaterEqual(f['side'], layout.SIDE_MIN-1, (sw, sh))

    def test_riders_are_bigger_than_before(self):
        f = layout.map_layout(1920, 1080)
        self.assertGreaterEqual(80*f['zoom']*layout.RIDER_SCALE, 105)   # was 64 px wide at 1080p, 96 in the first version


class SpriteScaleTests(unittest.TestCase):
    def test_scaled_sprite_has_the_exact_size_and_keeps_its_alpha(self):
        img = Image.new('RGBA', (80, 64), (0, 0, 0, 0))
        for x in range(30, 50):
            for y in range(20, 44): img.putpixel((x, y), (200, 30, 30, 255))
        out = layout.scale_sprite(img, (110, 88))
        self.assertEqual(out.size, (110, 88)); self.assertEqual(out.mode, 'RGBA')
        self.assertEqual(out.getpixel((55, 55)), (200, 30, 30, 255))                  # solid inside stays exactly the same colour
        self.assertEqual(out.getpixel((2, 2))[3], 0)                                  # empty corner stays empty
        edge = [out.getpixel((x, 55)) for x in range(35, 50) if 0 < out.getpixel((x, 55))[3] < 255]
        for r, g, b, a in edge: self.assertGreater(r, 100, 'dark fringe on the sprite edge')

    def test_real_sprites_scale_without_losing_detail_pixels(self):
        from src.ui import sprites
        for name in ('johnny', 'gyro', 'diego', 'hotpants'):
            frame = sprites.load(name)[('gallop', 'right')][0]
            out = layout.scale_sprite(frame, (110, 88))
            self.assertEqual(out.size, (110, 88)); self.assertIsNotNone(out.getbbox())
            self.assertGreater(len({p for p in out.getdata() if p[3] == 255}), 12, name)   # many distinct colours survive


class LaneTests(unittest.TestCase):
    def test_four_riders_get_four_different_lanes_inside_the_road(self):
        z = layout.map_layout(1920, 1080)['zoom']
        lane = RB.ROAD_SURFACE*RB.SCALE*z/RB.LANES
        for heading in ((1, 0), (0, 1), (1, 1), (-3, 2)):
            shifts = [controls.lane_shift(heading, controls.LANES[i], lane, 0.5) for i in range(4)]
            self.assertEqual(len({(round(a, 3), round(b, 3)) for a, b in shifts}), 4, heading)
            n = math.hypot(*heading)
            across = sorted((-heading[1]*dx+heading[0]*dy)/n for dx, dy in shifts)   # sideways part only
            gaps = [b-a for a, b in zip(across, across[1:])]
            self.assertTrue(all(abs(g-lane) < 1e-6 for g in gaps), (heading, gaps))  # exactly one lane apart
            self.assertLessEqual(max(abs(a) for a in across), RB.ROAD_SURFACE*RB.SCALE*z/2)   # on the road

    def test_lanes_close_up_at_junctions(self):
        for i in range(4):
            self.assertEqual(controls.lane_shift((1, 0), controls.LANES[i], 10, 0.0), (0.0, 0.0))
            self.assertEqual(controls.lane_shift((1, 0), controls.LANES[i], 10, 1.0), (0.0, 0.0))

    def test_riders_going_opposite_ways_use_opposite_sides(self):
        a = controls.lane_shift((1, 0), controls.LANES[0], 10, 0.5); b = controls.lane_shift((-1, 0), controls.LANES[0], 10, 0.5)
        self.assertAlmostEqual(a[1], -b[1])

    def test_no_heading_no_shift(self):
        self.assertEqual(controls.lane_shift((0, 0), -0.5, 10, 0.5), (0.0, 0.0))


class RoadArtTests(unittest.TestCase):
    def test_roads_are_wider_and_shortcuts_stay_narrower(self):
        self.assertGreater(RB.ROAD_SURFACE, 5)                          # was 5
        self.assertLessEqual(RB.ROAD_SURFACE, 9)                        # 20% slimmer than the first wide version (11)
        self.assertLess(RB.SHORT_SURFACE, RB.ROAD_SURFACE)
        self.assertEqual(RB.ROAD_SURFACE % 1, 0)

    def test_road_surface_really_is_drawn_that_wide_on_every_map(self):
        """Walk across a plain road at its midpoint: all four lane centres must be the same road surface."""
        for index in range(4):
            g = make_track(index, 7); path = os.path.join(tempfile.gettempdir(), f'screen_test_{index}.png')
            RB.render(g, THEMES[index], out=path)
            im = Image.open(path).convert('RGB'); pts = RB.road_points(g, THEMES[index])
            ok = total = 0
            for e in g.edges.values():
                if e.shortcut: continue
                if math.dist(pts[e.id][0], pts[e.id][-1]) < 90: continue        # skip very short roads: the junction pads cover them
                lane = RB.ROAD_SURFACE/RB.LANES*RB.SCALE                        # one lane, in picture pixels
                def clear_at(t):                                                # all four lane centres the same road colour?
                    (x, y), (dx, dy) = controls.point_along(pts[e.id], t); n = math.hypot(dx, dy)
                    at = lambda o: im.getpixel((int(x-dy/n*o), int(y+dx/n*o)))
                    ref = at(0.5*lane)                                          # an inner lane centre: never on a divider
                    return all(sum(abs(a-b) for a, b in zip(at(o*lane), ref)) < 90 for o in (-1.5, -0.5, 1.5))
                total += 1; ok += any(clear_at(t) for t in (0.3, 0.5, 0.7))     # a rockslide or crossing road may sit on one of them
            self.assertGreater(total, 10); self.assertGreater(ok/total, 0.8, f'{THEMES[index]}: lane centres are not road surface ({ok}/{total})')


if __name__ == '__main__':
    unittest.main()
