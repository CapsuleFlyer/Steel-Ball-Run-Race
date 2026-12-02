"""The sidebar's data and every full-screen page, rendered without a window."""
import pytest
from PIL import Image
from src import championship as C
from src.core.tracks import make_track
from src.engine import stats
from src.engine.race import Race
from src.ui import hud_art as H, scenes as S, sidebar as sb
from tests.test_game import rider

LW, LH = 640, 360


@pytest.fixture(scope='module')
def played():
    champ = C.Championship(21); races = []
    for i in range(3):
        race = Race(make_track(i, 21)); race.update(500, rider); race.run_out()
        champ.award(race.standings(), i, race.g.name); races.append(race)
    return champ, races


def test_sidebar_tracker_rows_and_gaps():
    race = Race(make_track(0, 4)); tr = sb.RaceTracker(race)
    for _ in range(400):
        race.update(0.1, rider); tr.update(race)
    rows = sb.card_rows(race, tr, 1.0, race.clock)
    assert [r['rank'] for r in rows] == [1, 2, 3, 4] and sorted(r['rid'] for r in rows) == [0, 1, 2, 3]
    assert rows[0]['gap'] == '' and all(0 <= r['fuel'] <= 100 and 0 <= r['cp'] <= 12 for r in rows)
    for r in rows[1:]:
        g = tr.gap(race, r['rid']); assert g is None or g >= 0
    marks = sb.progress_marks(race, tr)
    assert len(marks) == 4 and all(0 <= m[1] <= 1 for m in marks)


def test_overtake_needs_a_settled_order():
    race = Race(make_track(0, 4)); tr = sb.RaceTracker(race); race.clock = 10.0
    flipped = list(reversed(tr.shown))
    race.standings = lambda: [race.racers[i] for i in flipped]
    tr.update(race); assert tr.shown != flipped                      # one frame is not enough
    race.clock = 10.6; tr.update(race); assert tr.shown == flipped and tr.changed
    assert tr.tag_for(flipped[0], race.clock) in ('OVERTAKE', 'YOU OVERTAKE')


def test_drawer_and_event_text_are_font_safe():
    race = Race(make_track(0, 4)); race.update(30, rider)
    lines = sb.drawer_lines(race, race.fuel_advice if hasattr(race, 'fuel_advice') else {'status': 'ok', 'stops': []}, race.racers[0])
    assert len(lines) > 8
    assert H.sanitise('road blocked {3} ok') == 'ROAD BLOCKED  3  OK'      # characters the bitmap font lacks become spaces
    assert sb.event_where(race.g, 'block', 'road 99999') == ''


def test_pieces_draw():
    assert H.rider_card(210, H.CARD_H, 0, 1, 'BOOSTING!', '', '', 50, 2, 0, 3, 12, True, True, 1, False, False).size == (210, H.CARD_H)
    assert H.header(210, 'COASTAL SPRINT', 1, 3, 123).height == 30
    assert H.event_banner(210, 'oil', 'OIL SPILL', 'NEAR CP 4', False).height == H.EVENT_H
    assert H.progress_strip(210, ((0, .5, ''), (1, .5, '+0.4S'), (2, .6, '+0.1S'), (3, .1, '+9.9S'))).height == H.STRIP_H
    assert sum(H.button_widths(['ALGORITHM DATA', 'ROUTE PLAN', 'MENU'], 212, 3))+6 == 212


def test_every_scene_renders(played):
    champ, races = played
    rows = champ.stages[2]['rows']; mp = Image.new('RGB', (350, 300), (40, 60, 90))
    res = S.ResultsScene(LW, LH, rows, 'STAGE 3 X', mp, ('next', 'CROWN THE CHAMPION', 'pink'))
    for t in (0.0, 0.5, 1.2, 2.5, res.done_at()+1):
        assert res.render(t, 2).size == (LW, LH)
    assert res.button_at(res.buttons[2]['x']+2, res.buttons[2]['y']+2) == 2
    race = races[2]; aw = {k: (v[0].id, v[0].name, v[1]) for k, v in stats.awards(race).items() if v}
    bd = S.BreakdownScene(LW, LH, [(r.id, r.sprite) for r in race.standings()[:3]], aw, stats.ride_report(race, 0, 1), race.g)
    assert bd.render(0.5).size == (LW, LH)
    ranked, steps = champ.ranking_trace()
    st = S.StandingsScene(LW, LH, 3, rows, list(champ.entries.values()), ranked, steps)
    for t in (0, 1, 3, st.done_at()+1): assert st.render(t).size == (LW, LH)
    for stage, locked in ((1, False), (3, True)):
        head, detail = C.stakes(champ.entries, 0, 1)
        si = S.StageIntroScene(LW, LH, stage, 3, 'Mountain Loop', mp, champ.entries, [1, 2][:stage-1], head, detail, 'Normal', locked)
        assert si.render(0).size == (LW, LH)
        assert any(b['key'] == 'ride' for b in si.buttons) and (not locked) == any(b['key'] == 'diff:Hard' for b in si.buttons)
    ch = S.ChampionScene(LW, LH, champ.ranking(), 3)
    for t in (0, 1, 4): assert ch.render(t).size == (LW, LH)
    hall = C.load_hall('/nonexistent')
    rc = S.RecordsScene(LW, LH, champ, hall, champ, ['A B', 'C D', 'E F']); assert rc.render(0).size == (LW, LH) and rc.buttons
    assert S.RecordsScene(LW, LH, None, hall, None, ['A', 'B', 'C']).render(0).size == (LW, LH)


def test_tie_note_names_the_real_criterion():
    a = dict(id=1, name='Gyro', points=33, wins=1, position_sum=5, best_lap=60.0); b = dict(id=3, name='Hot Pants', points=33, wins=0, position_sum=6, best_lap=59.0)
    assert 'ON WINS' in S.tie_note([a, b])
    assert S.tie_note([dict(a, points=40), b]) == 'NO TIES: POINTS DECIDE'
