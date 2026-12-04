"""Nitro rules, pickups, cut-in, voice lines and the in-race refuelling advice."""
import os, sys, tempfile, unittest
from types import SimpleNamespace
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from PIL import Image
from src import audio
from src.core.tracks import make_track
from src.engine import advisor
from src.engine.race import Race, NITRO_TIME, NITRO_COOLDOWN, NPC_OPENING, STEP
from src.game import App, CUTIN_TIME
from src.ui import cutin, render_background
from tests.test_audio import make
from tests.test_game import rider

STAND = lambda *a: None


class NitroRuleTests(unittest.TestCase):
    def race(self):
        race = Race(make_track(0, 1), events=False)
        for r in race.racers: r.nitro = 3
        return race

    def test_only_one_rider_at_a_time(self):
        race = self.race(); you, gyro = race.racers[:2]
        self.assertTrue(race.use_nitro(you))
        self.assertFalse(race.use_nitro(gyro)); self.assertEqual(race.nitro_block(gyro), 'busy'); self.assertEqual(gyro.nitro, 3)

    def test_cooldown_starts_when_the_boost_ends(self):
        race = self.race(); you = race.racers[0]; race.racers = [you]
        race.use_nitro(you); race.update(NITRO_TIME+0.1, STAND)
        self.assertEqual(race.nitro_block(you), 'cooldown')
        race.update(NITRO_COOLDOWN-0.5, STAND); self.assertFalse(race.use_nitro(you))
        race.update(0.6, STAND); self.assertTrue(race.use_nitro(you))

    def test_never_two_boosts_and_cooldown_is_respected_in_full_races(self):
        for seed in range(1, 13):
            race = Race(make_track(seed % 4, seed)); last_end = {}; before = {r.id: 0.0 for r in race.racers}
            counts = {r.id: 0 for r in race.racers}
            while not race.over:
                race.update(STEP, rider)
                self.assertLessEqual(sum(r.nitro_left > 0 and not r.done for r in race.racers), 1)
                for r in race.racers:
                    if r.boosts > counts[r.id]:
                        counts[r.id] = r.boosts
                        if r.id in last_end: self.assertGreaterEqual(race.clock-last_end[r.id], NITRO_COOLDOWN-2*STEP)
                        if not r.human: self.assertGreaterEqual(race.clock, NPC_OPENING)
                    if before[r.id] > 0 and r.nitro_left == 0: last_end[r.id] = race.clock
                    before[r.id] = r.nitro_left

    def test_finishing_while_boosting_frees_the_lane(self):
        race = self.race(); you, gyro = race.racers[:2]
        race.use_nitro(you); you.finished = True
        self.assertIsNone(race.nitro_user()); self.assertTrue(race.use_nitro(gyro))


class PickupAndCutInTests(unittest.TestCase):
    def test_bolts_can_be_left_off_the_background(self):
        g = make_track(0, 1)
        with tempfile.TemporaryDirectory() as folder:
            a, b = os.path.join(folder, 'a.png'), os.path.join(folder, 'b.png')
            render_background.render(g, 'coastal', out=a); render_background.render(g, 'coastal', out=b, bolts=False)
            with Image.open(a) as x, Image.open(b) as y: self.assertNotEqual(x.tobytes(), y.tobytes())
        self.assertTrue(g.paint_bolts)

    def test_every_rider_has_a_portrait_and_a_banner(self):
        for name in cutin.RIDERS:
            self.assertIsNotNone(cutin.find_portrait(name), name)
            self.assertEqual(cutin.banner(name, 600).width, 600)

    def test_a_large_portrait_is_accepted_too(self):
        out = cutin.closeup(Image.new('RGB', (900, 880), (200, 120, 90)), 'gyro', (800, 222))
        self.assertEqual(out.size, (800, 222))

    def test_voice_line_plays_ducks_the_music_and_restores_it(self):
        old = audio.VOICE
        with tempfile.TemporaryDirectory() as folder:
            audio.VOICE = folder; open(os.path.join(folder, 'Hot Pants.wav'), 'wb').close()
            try:
                a, m = make(); channel = m.channels[audio.VOICE_CHANNEL]
                channel.play = lambda sound: setattr(channel, 'busy', True)
                a.play_music('desert'); full = m.music.volume
                a.voice('hotpants'); self.assertAlmostEqual(m.music.volume, full*audio.DUCK)
                channel.busy = False; a.update(); self.assertAlmostEqual(m.music.volume, full)
                a.voice('gyro'); self.assertFalse(a.ducked); self.assertIsNone(a.last_error)
            finally:
                audio.VOICE = old


class FuelAdviceTests(unittest.TestCase):
    def test_following_the_advice_finishes_without_running_dry(self):
        def follow(race, r):
            plan = advisor.advise(race, r)
            if race.station_here(r) and plan['stops'][:1] == [r.vertex] and race.refuel(r): return None
            goal = race.goal(r)
            if plan['stops']:
                from src.core.algorithms import shortest_path
                first = plan['stops'][0]
                direct = advisor._line(race.g, r.vertex, race.checkpoints[r.next_cp-1:]+[0]+(race.checkpoints+[0])*(race.laps-r.lap-1))
                if direct and first not in direct: goal = first
            from src.core.algorithms import shortest_path
            path = shortest_path(race.g, r.vertex, goal, 'Distance')['path']
            return path[1] if len(path) > 1 else None
        for seed in range(1, 13):
            race = Race(make_track(seed % 4, seed), events=False); you = race.racers[0]; race.racers = [you]
            while not race.over: race.update(STEP, follow)
            self.assertTrue(you.finished, f'seed {seed}: {you.status}, fuel {you.fuel:.1f}')

    def test_advice_does_not_change_the_race(self):
        race = Race(make_track(1, 3)); you = race.racers[0]
        before = (you.fuel, you.vertex, [(e.status, e.difficulty) for e in race.g.edges.values()])
        advisor.advise(race, you)
        self.assertEqual(before, (you.fuel, you.vertex, [(e.status, e.difficulty) for e in race.g.edges.values()]))


class CutinPlacementTests(unittest.TestCase):
    """The face banner is a race notification: same size, same top-right column, nothing over the map."""
    def test_banner_can_be_built_at_an_exact_size(self):
        for name in cutin.RIDERS:
            self.assertEqual(cutin.banner(name, 552, 100).size, (552, 100))
            self.assertEqual(cutin.banner(name, 600).width, 600)                          # the old call still works

    def test_banner_is_exactly_as_big_as_a_toast_at_every_race_zoom(self):
        from src.ui import ui_theme
        tw, th = ui_theme.toast('block', '', 'X').size
        for size in (1, 4 / 3, 5 / 3, 2, 8 / 3):
            self.assertEqual(cutin.banner('gyro', round(tw * size), round(th * size)).size, (round(tw * size), round(th * size)))

    def test_game_places_the_cutin_in_the_top_right_notification_column(self):
        class FakeImage:
            def width(self):
                return 552

        class FakeCanvas:
            def __init__(self):
                self.calls = []

            def create_image(self, *args, **kwargs):
                self.calls.append((args, kwargs))

        app = App.__new__(App)
        app.mw = 1000
        app.state = 'racing'
        app.cutin = (0.0, 1)
        app.race = SimpleNamespace(clock=0.0, racers=[None, object()])
        app.canvas = FakeCanvas()
        image = FakeImage()
        app.cutin_image = lambda rider: image

        app.draw_cutin()

        self.assertEqual(len(app.canvas.calls), 1)
        args, kwargs = app.canvas.calls[0]
        self.assertEqual(args, (app.mw + image.width(), 2))
        self.assertEqual(kwargs, {'image': image, 'anchor': 'ne', 'tags': 'live'})

    def test_game_does_not_draw_an_expired_cutin(self):
        class FakeCanvas:
            def __init__(self):
                self.calls = []

            def create_image(self, *args, **kwargs):
                self.calls.append((args, kwargs))

        app = App.__new__(App)
        app.state = 'racing'
        app.cutin = (0.0, 1)
        app.race = SimpleNamespace(clock=CUTIN_TIME, racers=[None, object()])
        app.canvas = FakeCanvas()
        app.cutin_image = lambda rider: self.fail('expired cut-in should not be rendered')

        app.draw_cutin()

        self.assertEqual(app.canvas.calls, [])


if __name__ == '__main__':
    unittest.main()
