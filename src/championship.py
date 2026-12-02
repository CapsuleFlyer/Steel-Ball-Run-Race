"""Championship state, the title-stakes maths, saving and the hall of fame.  No GUI code, so it is easy to test.

Scoring is unchanged: 25, 18, 15, 12, 10, 8, 6, 4, 2, 1 by finishing position (src/engine/race.py documents the rest).
BONUS_FASTEST_LAP is an OPTIONAL extra rule (+1 point for the fastest lap of a stage).  It changes the scoring, so it
is OFF by default; turn it on only if the project brief allows it.
"""
from __future__ import annotations
import datetime, itertools, json, os
from src import paths
from src.core.algorithms import merge_sort, merge_sort_trace

SCORES = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
STAGES = 3
BONUS_FASTEST_LAP = False
DIFFICULTY = {'Easy': 0.94, 'Normal': 1.0, 'Hard': 1.05}      # opponent pace; Normal is exactly the documented rules
DIFFICULTIES = list(DIFFICULTY)
SAVE_VERSION = 1


class Championship:
    def __init__(self, seed=0, preset='Balanced', difficulty='Normal', bonus=None):
        self.seed, self.preset, self.difficulty = seed, preset, difficulty
        self.bonus = BONUS_FASTEST_LAP if bonus is None else bonus
        self.entries = {}          # rider id -> totals
        self.results = []          # (stage, position, name, points, time), the raw race history
        self.stages = []           # one record per finished stage, see award()
        self.race_no = 0           # stages finished so far

    # ------------------------------------------------------------ scoring
    def award(self, ordered, circuit=0, circuit_name=''):
        """ordered = racers in finishing order (Race.standings()).  Adds the points and records the stage."""
        finishers = [r for r in ordered if r.finished]
        fastest = min(finishers, key=lambda r: (r.best_lap, r.id)).id if finishers and self.bonus else None
        before = {rid: e['points'] for rid, e in self.entries.items()}
        rows = []
        for pos, r in enumerate(ordered, 1):
            pts = SCORES[pos-1] if pos <= len(SCORES) and r.finished else 0
            extra = 1 if r.id == fastest else 0
            e = self.entries.setdefault(r.id, {'id': r.id, 'name': r.name, 'points': 0, 'wins': 0, 'position_sum': 0, 'best_lap': 9999.})
            was = e['points']
            e['points'] += pts+extra; e['wins'] += int(pos == 1 and r.finished); e['position_sum'] += pos
            e['best_lap'] = min(e['best_lap'], r.best_lap)
            self.results.append((self.race_no, pos, r.name, pts, r.time))
            rows.append({'id': r.id, 'name': r.name, 'pos': pos, 'pts': pts, 'bonus': extra, 'time': r.time, 'finished': r.finished,
                         'dnf': r.dnf, 'best_lap': r.best_lap, 'before': was, 'after': e['points']})
        self.stages.append({'circuit': circuit, 'name': circuit_name, 'rows': rows})
        self.race_no += 1
        return rows

    def ranking(self):
        return merge_sort(list(self.entries.values()))

    def ranking_trace(self, entries=None):
        """(sorted, steps) for the merge-sort picture on the standings screen."""
        return merge_sort_trace(list(self.entries.values()) if entries is None else entries)

    @property
    def stages_left(self):
        return STAGES-self.race_no

    @property
    def complete(self):
        return self.race_no >= STAGES

    def stage_winner(self, stage):
        """Rider id who won a finished stage (None if nobody finished)."""
        rows = self.stages[stage]['rows'] if stage < len(self.stages) else []
        return next((r['id'] for r in rows if r['pos'] == 1 and r['finished']), None)

    def stage_row(self, stage, rid):
        return next((r for r in self.stages[stage]['rows'] if r['id'] == rid), None) if stage < len(self.stages) else None

    # ------------------------------------------------------------ saving
    def to_dict(self):
        return {'version': SAVE_VERSION, 'seed': self.seed, 'preset': self.preset, 'difficulty': self.difficulty, 'bonus': self.bonus,
                'race_no': self.race_no, 'entries': list(self.entries.values()), 'results': [list(x) for x in self.results], 'stages': self.stages}

    @classmethod
    def from_dict(cls, d):
        c = cls(d['seed'], d.get('preset', 'Balanced'), d.get('difficulty', 'Normal'), d.get('bonus', False))
        c.entries = {e['id']: e for e in d['entries']}; c.results = [tuple(x) for x in d['results']]
        c.stages = d['stages']; c.race_no = d['race_no']
        return c


# ---------------------------------------------------------------- title stakes
def _scenarios(stages_left, riders):
    """Every way the remaining stages could be finished, everyone finishing: a tuple of finishing orders per stage."""
    orders = list(itertools.permutations(riders))
    return itertools.product(orders, repeat=stages_left)


def _totals(points, scenario, bonus):
    t = dict(points)
    for order in scenario:
        for pos, rid in enumerate(order):
            t[rid] += SCORES[pos]
    return t


def title_outlook(points, you, stages_left, bonus=False):
    """What the points alone prove about the title.  points = {rider id: points}.  Only claims the maths supports:
    ties are never counted as clinching, and the optional bonus point is allowed for by widening the margin.
    Returns dict(leader, clinched_by_finishing, clinch_if_win, you_can_win)."""
    riders = sorted(points)
    leader = max(riders, key=lambda r: (points[r], -r))
    out = dict(leader=leader, clinched_by_finishing=False, clinch_if_win=False, you_can_win=True)
    if stages_left <= 0:
        return out
    slack = stages_left if bonus else 0                           # bonus points anyone could still add
    clinched = wins_clinch = True; you_can_win = False
    for sc in _scenarios(stages_left, riders):
        t = _totals(points, sc, bonus)
        lead_ahead = t[leader] > max(t[r] for r in riders if r != leader)+slack
        clinched = clinched and lead_ahead
        if sc[0][0] == leader:                                    # the leader wins the next stage
            wins_clinch = wins_clinch and lead_ahead
        if t[you] >= max(t[r] for r in riders if r != you):
            you_can_win = True
    out.update(clinched_by_finishing=clinched, clinch_if_win=wins_clinch and not clinched, you_can_win=you_can_win)
    return out


def stakes(entries, you=0, stages_left=1, bonus=False):
    """(headline, detail) for the stage intro banner, from the real points.  entries = Championship.entries."""
    if not entries:
        return 'THREE STAGES. MOST POINTS WINS', ''
    points = {rid: e['points'] for rid, e in entries.items()}
    names = {rid: e['name'].upper() for rid, e in entries.items()}
    names[you] = 'YOU'
    order = sorted(points, key=lambda r: (-points[r], r))
    lead = order[0]; me = order.index(you)+1
    info = title_outlook(points, you, stages_left, bonus)
    who = names[lead]
    if info['clinched_by_finishing']:
        head = ('YOU CLINCH THE TITLE BY FINISHING' if lead == you else f'{who} CLINCHES BY FINISHING')
    elif info['clinch_if_win']:
        head = 'WIN TO TAKE THE TITLE' if lead == you else f'{who} TAKES THE TITLE WITH A WIN'
    elif stages_left == 1 and lead != you and not info['you_can_win']:
        head = 'THE TITLE IS OUT OF REACH'
    else:
        head = 'THE TITLE IS STILL OPEN'
    if lead == you:
        gap = points[you]-points[order[1]]
        detail = f'YOU LEAD BY {gap}'
    elif me == 2 or (me > 2 and not info['you_can_win']):
        second = order[1]
        detail = f'RACE FOR SECOND: YOU HOLD IT BY {points[you]-points[order[2]]}' if me == 2 else f'RACE FOR SECOND: YOU TRAIL BY {points[second]-points[you]}'
    else:
        detail = f'YOU TRAIL {who} BY {points[lead]-points[you]}'
    return head, detail


# ---------------------------------------------------------------- saving and the hall of fame
def _folder(folder):
    folder = folder or paths.SAVES
    os.makedirs(folder, exist_ok=True)
    return folder


def _write(path, data):
    tmp = path+'.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(data, f, indent=1)
    os.replace(tmp, path)


def save_championship(champ, folder=None):
    _write(os.path.join(_folder(folder), 'championship.json'), champ.to_dict())


def load_championship(folder=None):
    """The saved championship, or None if there is none or the file is unreadable."""
    path = os.path.join(folder or paths.SAVES, 'championship.json')
    try:
        with open(path, encoding='utf-8') as f: d = json.load(f)
        if d.get('version') != SAVE_VERSION: return None
        c = Championship.from_dict(d)
        return None if c.complete else c
    except (OSError, ValueError, KeyError, TypeError):
        return None


def clear_save(folder=None):
    try: os.remove(os.path.join(folder or paths.SAVES, 'championship.json'))
    except OSError: pass


def load_hall(folder=None):
    path = os.path.join(folder or paths.SAVES, 'hall_of_fame.json')
    empty = {'champions': [], 'best_times': {}, 'best_finish': None}
    try:
        with open(path, encoding='utf-8') as f: d = json.load(f)
        return {**empty, **d}
    except (OSError, ValueError):
        return empty


def record_stage(hall, circuit_name, rows, you=0):
    """Update best times and the player's best finish from one finished stage."""
    for r in rows:
        if r['finished'] and (circuit_name not in hall['best_times'] or r['time'] < hall['best_times'][circuit_name]['time']):
            hall['best_times'][circuit_name] = {'time': round(r['time'], 1), 'rider': r['name']}
        if r['id'] == you and r['finished'] and (hall['best_finish'] is None or r['pos'] < hall['best_finish']):
            hall['best_finish'] = r['pos']
    return hall


def record_champion(hall, champ):
    top = champ.ranking()[0]
    hall['champions'] = ([{'name': top['name'], 'points': top['points'], 'wins': top['wins'], 'seed': champ.seed,
                           'date': datetime.date.today().isoformat()}]+hall['champions'])[:10]
    return hall


def save_hall(hall, folder=None):
    _write(os.path.join(_folder(folder), 'hall_of_fame.json'), hall)
