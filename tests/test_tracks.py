"""Random, seeded, bigger race tracks."""
import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))   # repo root, so `src` imports
from src.core.tracks import make_track
from src.core.track_generator import to_json, validate, checkpoint_spread, MAX_CP_OFFSET
from src.core.algorithms import shortest_path
from src.engine.race import Race


def rider(race, r):
    if race.station_here(r) and r.fuel < 45:
        race.refuel(r); return None
    p = shortest_path(race.g, r.vertex, race.goal(r), 'Distance')['path']
    return p[1] if len(p) > 1 else None


class TrackTests(unittest.TestCase):
    def test_same_seed_same_track_different_seed_different_track(self):
        dump = lambda g: json.dumps(to_json(g), sort_keys=True)
        for i in range(4):
            self.assertEqual(dump(make_track(i, 42)), dump(make_track(i, 42)))
            self.assertNotEqual(dump(make_track(i, 42)), dump(make_track(i, 43)))

    def test_tracks_are_valid_and_bigger(self):
        for i in range(4):
            for seed in (1, 500, 99999):
                g = make_track(i, seed)
                self.assertEqual(validate(g), [])
                self.assertGreaterEqual(len(g.vertices), 30)
                self.assertGreaterEqual(len(g.edges), 38)
                self.assertGreaterEqual(sum(1 for e in g.edges.values() if e.obstacle), 5)

    def test_hurdle_slows_its_road(self):
        race = Race(make_track(0, 7), events=False)
        e = next(e for e in race.g.edges.values() if e.obstacle)
        self.assertGreater(race.travel_time(e), e.base_time*e.speed_factor/6)

    def test_race_can_be_completed(self):
        for i in range(4):
            race = Race(make_track(i, 42)); race.update(400, rider); race.run_out()
            self.assertTrue(race.racers[0].finished, race.racers[0].status)


class CheckpointSpreadTests(unittest.TestCase):
    """Regression: checkpoints used to pack into one side of the map (an empty quadrant on every track)."""
    def test_checkpoints_cover_the_whole_map(self):
        for i in range(4):
            for seed in range(1, 11):
                g = make_track(i, seed); off, empty = checkpoint_spread(g)
                self.assertEqual(empty, 0, f'map {i} seed {seed}: a populated quadrant has no checkpoint')
                self.assertLessEqual(off, MAX_CP_OFFSET, f'map {i} seed {seed}: checkpoints off-centre by {off:.0%}')

    def test_checkpoints_still_vary_between_seeds(self):
        layouts = {tuple(sorted(v.id for v in make_track(0, seed).vertices.values() if v.checkpoint_order)) for seed in range(1, 9)}
        self.assertGreater(len(layouts), 4)

    def test_validator_rejects_one_sided_checkpoints(self):
        import copy
        g = copy.deepcopy(make_track(0, 3))
        for v in g.vertices.values(): v.checkpoint_order = None
        left = sorted((v for v in g.vertices.values() if v.id != 0), key=lambda v: v.x)[:12]
        for n, v in enumerate(left, 1): v.type = 'Checkpoint'; v.checkpoint_order = n
        self.assertTrue(any('bunched' in why or 'quadrant' in why for why in validate(g)))


if __name__ == '__main__':
    unittest.main()
