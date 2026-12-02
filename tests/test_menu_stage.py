"""The riders' menu stage: layout, spotlight, intro and drawing. Pure PIL, no window or sound card needed."""
import ast, os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))   # repo root, so `src` imports
from PIL import Image
from src.ui import menu_stage as ms
from src.ui import layout, ui_theme
from src.ui.ui_theme import S

SIZES = ((1920, 1080), (1366, 768), (1280, 720), (2560, 1440), (1600, 900), (1280, 1024), (3840, 2160))


def ui_scale(W, H):                    # same as screens.snap(min(W/1380, H/990), 2)
    return max(2, round(min(W / 1380, H / 990) * S)) / S


BG = (30, 30, 70)


def stage(W=1920, H=1080, intro=False):
    st = ms.MenuStage(W, H, ui_scale(W, H), intro=intro, background=Image.new('RGB', (W, H), BG)); st.update(('menu', 0), None, 0.0); return st


class LayoutTests(unittest.TestCase):
    def test_the_whole_group_fits_the_stage_on_every_common_screen(self):
        for W, H in SIZES:
            st = stage(W, H); st.render(1.0)
            self.assertEqual(sorted(st.boxes), [0, 1, 2, 3], (W, H))
            for i, (x0, y0, x1, y1) in st.boxes.items():
                a = 5 * st.place[i][2]                                      # room for the thickest aura
                self.assertGreaterEqual(x0 - a, 0, (W, H, i)); self.assertLessEqual(x1 + a, st.w, (W, H, i))
                self.assertGreaterEqual(y0 - a, 0, (W, H, i)); self.assertLessEqual(y1 + a, st.h, (W, H, i))

    def test_stage_stays_left_of_the_menu_bars_and_below_the_title(self):
        for W, H in SIZES:
            x0, y0, w, h = ms.region(W, H)
            self.assertLessEqual(x0 + w, 0.53 * W); self.assertGreaterEqual(y0, 0.29 * H); self.assertLessEqual(y0 + h, 0.89 * H)

    def test_johnny_is_in_front_and_the_biggest(self):
        st = stage(); st.render(1.0)
        sizes = {i: st.boxes[i][2] - st.boxes[i][0] for i in st.boxes}
        self.assertEqual(max(sizes, key=sizes.get), 0)
        self.assertGreater(st.place[0][1], max(st.place[i][1] for i in (1, 2, 3)))        # his feet are lowest on the stage

    def test_every_menu_entry_and_setup_row_points_at_a_rider_or_everybody(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'game.py'), encoding='utf-8') as f: tree = ast.parse(f.read())
        menu = [n for n in ast.walk(tree) if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'MENU'][0]
        self.assertEqual(len(ms.MENU_FOCUS), len(menu.value.elts))
        for v in list(ms.MENU_FOCUS) + list(ms.SETUP_FOCUS.values()): self.assertIn(v, (None, 0, 1, 2, 3))


class FrameTests(unittest.TestCase):
    def test_frame_is_opaque_rgb_of_the_stage_size_with_something_drawn(self):
        st = stage(); img = st.render(1.0)                                  # opaque: Tk draws it far faster than an alpha image
        self.assertEqual(img.size, (st.w, st.h)); self.assertEqual(img.mode, 'RGB')
        self.assertGreater(len(img.resize((60, 40)).getcolors(2400)), 1)

    def test_edges_dissolve_so_there_is_no_hard_rectangle(self):
        st = stage(); img = st.render(1.0)
        top = sum(1 for y in range(0, 6) for x in range(0, st.w, 2) if img.getpixel((x, y)) != BG) / (6 * st.w / 2)
        self.assertLess(top, 0.25)                                                                     # top edge nearly empty
        self.assertLess(sum(1 for x in range(st.w - 6, st.w) for y in range(st.h) if img.getpixel((x, y)) != BG) / (6 * st.h), 0.25)   # right edge nearly empty

    def test_the_riders_animate(self):
        st = stage(); a, b = st.render(1.0).tobytes(), st.render(1.3).tobytes(); self.assertNotEqual(a, b)

    def test_unchanged_frames_are_skipped_and_steady_state_is_twelve_updates_a_second(self):
        st = stage(); self.assertIsNotNone(st.render(1.0)); self.assertIsNone(st.render(1.01)); self.assertIsNone(st.render(1.05))
        self.assertIsNotNone(st.render(1.09)); self.assertIsNotNone(st.render(1.0, force=True))
        n = sum(1 for k in range(0, 300) if st.render(10 + k * 0.01) is not None)        # 3 s of 100 Hz polling
        self.assertLessEqual(n, 40); self.assertGreaterEqual(n, 30)                      # 12 a second

    def test_a_cut_updates_fast_then_settles_back(self):
        st = stage(); st.render(1.0); st.update(('menu', 2), 1, 5.0)
        fast = sum(1 for k in range(0, 40) if st.render(5.0 + k * 0.01) is not None)         # the first 0.4 s of the cut
        slow = sum(1 for k in range(0, 100) if st.render(6.0 + k * 0.01) is not None)        # one settled second
        self.assertGreaterEqual(fast, 6); self.assertLessEqual(slow, 13)

    def test_tiles_cover_the_stage_exactly(self):
        for W, H in SIZES:
            st = stage(W, H); self.assertEqual(sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in st.tiles), st.w * st.h, (W, H))
            self.assertTrue(all(0 <= x0 < x1 <= st.w and 0 <= y0 < y1 <= st.h for x0, y0, x1, y1 in st.tiles))

    def test_only_changed_tiles_are_sent_and_they_rebuild_the_exact_picture(self):
        st = stage(); a = st.render(1.0); first = st.changed(a)
        self.assertEqual(len(first), len(st.tiles)); self.assertEqual(st.changed(a), [])                  # same frame: nothing to send
        screen = Image.new('RGB', a.size)
        for _, box, piece in first: screen.paste(piece, box[:2])
        b = st.render(1.5); sent = st.changed(b)
        self.assertTrue(0 < len(sent) < len(st.tiles))
        for _, box, piece in sent: screen.paste(piece, box[:2])
        self.assertEqual(screen.tobytes(), b.tobytes())                                                  # what Tk shows is exactly frame b
        st.reset_diff(); self.assertEqual(len(st.changed(b)), len(st.tiles))                             # a rebuilt canvas gets everything again

    def test_a_steady_update_sends_well_under_the_whole_picture(self):
        for focus in (None, 1):
            st = stage(); st.update(('menu', 2), focus, 5.0) if focus is not None else None
            st.changed(st.render(6.0, force=True)); sent = n = 0
            for k in range(1, 120):
                img = st.render(6.0 + k / 60)
                if img is None: continue
                sent += sum((x1 - x0) * (y1 - y0) for _, (x0, y0, x1, y1), _ in st.changed(img)); n += 1
            self.assertLess(sent / n / (st.w * st.h), 0.35, focus)

    def test_cached_art_is_reused(self):
        ms.rider_art(0, 3, False, 0); h = ms.rider_art.cache_info().hits; ms.rider_art(0, 3, False, 0); self.assertEqual(ms.rider_art.cache_info().hits, h + 1)

    def test_a_frame_is_cheap_enough_for_twenty_per_second(self):
        st = stage(); st.render(0.5); t = time.perf_counter()
        for i in range(20): st.render(1.0 + i * 0.05)
        self.assertLess((time.perf_counter() - t) / 20, 0.040)

    def test_every_rider_aura_colour_and_dim_variant_builds(self):
        for i in range(4):
            for dim, r in ((False, 0), (False, 3), (True, 0)): self.assertGreater(ms.rider_art(i, 0, dim, r).getbbox()[2], 0)

    def test_glyphs_and_plates_build(self):
        for kind in ('go', 'do'): self.assertIsNotNone(ms.glyph(kind, 'pink', 5).getbbox())
        for i in range(4): self.assertGreater(ms.plate_art(i).width, 20)

    def test_name_plate_is_the_race_notification_plate_at_the_race_size(self):
        toast = ui_theme.toast('block', '', 'ROAD BLOCKED')
        for i in range(4): self.assertEqual(ms.plate_art(i).size, toast.size)                 # same plate, same size
        for W, H in SIZES:                                                                      # scaled like game.draw_news: screens.snap(zoom, 2)
            expect = max(2, round(layout.map_layout(W, H)['zoom'] * S)) / S
            self.assertEqual(stage(W, H).plate_scale, expect)


class SpotlightTests(unittest.TestCase):
    def test_moving_the_selection_spotlights_that_rider(self):
        st = stage(); st.update(('menu', 2), 1, 5.0); self.assertEqual(st._spot(5.1), (1, 5.0))
        st.update(('menu', 0), None, 6.0); self.assertEqual(st._spot(6.1)[0], None)

    def test_same_rider_again_is_not_a_new_cut(self):
        st = stage(); st.update(('menu', 2), 1, 5.0); st.update(('menu', 3), 1, 5.5); self.assertEqual(st._spot(5.6), (1, 5.0))

    def test_the_spotlight_actually_changes_the_picture_and_adds_a_plate(self):
        st = stage(); plain = st.render(2.0).tobytes(); st.update(('menu', 2), 1, 5.0)
        self.assertNotEqual(st.render(5.6).tobytes(), plain)

    def test_idle_player_gets_a_tour_of_the_whole_cast_that_input_interrupts(self):
        st = stage(); seen = []
        for k in range(0, 200):
            now = 1.0 + k * 0.1; st.update(('menu', 0), None, now); seen.append(st._spot(now)[0])
        self.assertTrue({0, 1, 2, 3} <= set(seen))
        st.update(('menu', 1), 0, 30.0); self.assertEqual(st._spot(30.1)[0], 0)
        st.update(('menu', 1), 0, 30.0 + ms.IDLE - 0.5); self.assertEqual(st._spot(30.0 + ms.IDLE - 0.4)[0], 0)      # not yet touring


class IntroTests(unittest.TestCase):
    def test_riders_arrive_one_by_one_then_everybody_is_there(self):
        st = stage(intro=True); st.render(0.1); self.assertEqual(st.boxes, {})
        order = []
        for k in range(0, 36):
            st.render(k * 0.1)
            for i in st.boxes:
                if i not in order: order.append(i)
        self.assertEqual(order, [1, 2, 3, 0]); self.assertEqual(sorted(st.boxes), [0, 1, 2, 3])

    def test_a_riders_arrival_is_a_spotlight_cut_and_the_intro_ends_on_the_group_shot(self):
        st = stage(intro=True); self.assertEqual(st._spot(ms.ENTRY[2] + 0.1)[0], 2); self.assertIsNone(st._spot(ms.INTRO + 0.5)[0]); self.assertFalse(st.intro)

    def test_any_input_skips_the_intro(self):
        st = stage(intro=True); st.update(('menu', 1), 0, 0.5); self.assertFalse(st.intro); st.render(0.6); self.assertEqual(sorted(st.boxes), [0, 1, 2, 3])

    def test_intro_off_means_all_riders_from_the_first_frame(self):
        st = stage(); st.render(0.0); self.assertEqual(sorted(st.boxes), [0, 1, 2, 3])


class GameWiringTests(unittest.TestCase):
    def test_game_py_compiles(self):                    # game.py cannot be imported without Tk, so at least check its syntax
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'game.py'), encoding='utf-8') as f: compile(f.read(), 'game.py', 'exec')

    def test_game_uses_the_stage(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'game.py'), encoding='utf-8') as f: code = f.read()
        for needle in ('menu_stage.MenuStage(', 'menu_stage.MENU_FOCUS', 'menu_stage.SETUP_FOCUS', 'self.stage.tag_raise(self.stage_items[i],self.bg_item)', 'st.changed(img)', 'SBR_PERF'):
            self.assertIn(needle, code)


if __name__ == '__main__':
    unittest.main()
