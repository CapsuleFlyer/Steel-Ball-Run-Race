"""Championship points, title stakes, saving, hall of fame, merge-sort trace, difficulty and the new race statistics."""
import random
from src import championship as C
from src.core.algorithms import merge_sort, merge_sort_trace
from src.core.tracks import make_track
from src.engine import stats
from src.engine.race import Race
from tests.test_game import rider


def finished_race(index=0, seed=11, **kw):
    race = Race(make_track(index, seed), **kw); race.update(500, rider); race.run_out()
    return race


def entries(**pts):
    ids = {'you': 0, 'gyro': 1, 'diego': 2, 'hp': 3}
    return {ids[k]: dict(id=ids[k], name=k.title(), points=v) for k, v in pts.items()}


def test_award_points_and_history():
    race = finished_race(); c = C.Championship(11)
    rows = c.award(race.standings(), 0, 'Coastal')
    assert [r['pts'] for r in rows[:4]] == [25, 18, 15, 12]
    assert sum(e['points'] for e in c.entries.values()) == 70
    assert c.race_no == 1 and len(c.results) == 4 and c.stage_winner(0) == rows[0]['id']


def test_a_new_championship_starts_empty():
    c = C.Championship(1); c.award(finished_race().standings(), 0, 'x')
    fresh = C.Championship(2)
    assert fresh.entries == {} and fresh.results == [] and fresh.stages == [] and fresh.race_no == 0


def test_bonus_point_is_off_by_default_and_works_when_on():
    race = finished_race()
    off = C.Championship(1); off.award(race.standings(), 0, 'x')
    on = C.Championship(1, bonus=True); on.award(race.standings(), 0, 'x')
    assert C.BONUS_FASTEST_LAP is False
    assert sum(e['points'] for e in on.entries.values()) == sum(e['points'] for e in off.entries.values())+1


def test_stakes_only_claim_what_the_points_prove():
    assert C.stakes(entries(diego=50, hp=33, gyro=33, you=24), 0, 1) == ('DIEGO CLINCHES BY FINISHING', 'RACE FOR SECOND: YOU TRAIL BY 9')
    head, _ = C.stakes(entries(you=50, hp=40, gyro=33, diego=24), 0, 1)
    assert head == 'WIN TO TAKE THE TITLE'                       # a 10 point lead is not safe if you finish last
    head, _ = C.stakes(entries(diego=30, hp=28, gyro=27, you=25), 0, 2)
    assert 'CLINCH' not in head and 'OPEN' in head
    assert C.stakes({}, 0, 3)[1] == ''


def test_save_and_load_round_trip(tmp_path):
    c = C.Championship(7, 'Fuel', 'Hard'); c.award(finished_race().standings(), 0, 'Coastal')
    C.save_championship(c, str(tmp_path))
    back = C.load_championship(str(tmp_path))
    assert back.seed == 7 and back.difficulty == 'Hard' and back.race_no == 1 and back.entries == c.entries
    assert back.stages == c.stages
    C.clear_save(str(tmp_path)); assert C.load_championship(str(tmp_path)) is None


def test_bad_or_complete_saves_are_ignored(tmp_path):
    (tmp_path / 'championship.json').write_text('{not json')
    assert C.load_championship(str(tmp_path)) is None
    c = C.Championship(1)
    for i in range(3): c.award(finished_race(i % 3).standings(), i, 'x')
    C.save_championship(c, str(tmp_path)); assert C.load_championship(str(tmp_path)) is None   # finished: nothing to continue


def test_hall_of_fame(tmp_path):
    race = finished_race(); c = C.Championship(5); rows = c.award(race.standings(), 0, 'Coastal')
    hall = C.load_hall(str(tmp_path))
    C.record_stage(hall, 'Coastal', rows); C.record_champion(hall, c); C.save_hall(hall, str(tmp_path))
    again = C.load_hall(str(tmp_path))
    assert again['champions'][0]['seed'] == 5 and again['best_times']['Coastal']['time'] > 0 and again['best_finish'] in (1, 2, 3, 4)


def test_merge_sort_trace_matches_merge_sort():
    rng = random.Random(3)
    for n in range(0, 10):
        recs = [dict(id=i, points=rng.randint(0, 4), wins=rng.randint(0, 2), position_sum=rng.randint(1, 9), best_lap=rng.random()) for i in range(n)]
        out, steps = merge_sort_trace(recs)
        assert out == merge_sort(recs)
        assert all(s[0] in ('split', 'merge') for s in steps)


def test_difficulty_normal_is_the_documented_rules():
    track = lambda: make_track(0, 3)
    a = Race(track()); b = Race(track(), opp_pace=1.0)
    for r in (a, b): r.update(500, rider); r.run_out()
    assert [(x.name, round(x.time, 3)) for x in a.standings()] == [(x.name, round(x.time, 3)) for x in b.standings()]
    slow = Race(track(), opp_pace=C.DIFFICULTY['Easy']); slow.update(500, rider); slow.run_out()
    opp = lambda race: sum(r.time for r in race.racers if not r.human)
    assert opp(slow) > opp(a)


def test_ride_statistics():
    race = finished_race(); me = race.racers[0]
    rep = stats.ride_report(race, 0, 1)
    assert me.distance > 0 and abs(sum(me.leg_distance)-me.distance) < 1e-6 or me.finished
    assert rep['distance'] == me.distance and rep['shortest_total'] > 0 and rep['extra'] > -0.01
    aw = stats.awards(race)
    assert aw['fastest'][0].best_lap == min(r.best_lap for r in race.racers)
    assert stats.ordinal(1) == '1ST' and stats.ordinal(3) == '3RD' and stats.ordinal(4) == '4TH'
