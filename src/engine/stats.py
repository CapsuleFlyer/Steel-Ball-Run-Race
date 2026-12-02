"""Numbers for the race breakdown screen, worked out from a finished Race.  No GUI code."""
from __future__ import annotations
from src.core.algorithms import shortest_path


def ordinal(n):
    return f'{n}{"TH" if 10 <= n % 100 <= 20 else {1: "ST", 2: "ND", 3: "RD"}.get(n % 10, "TH")}'


def awards(race):
    """The three race awards: fastest lap, most nitro boosts, least fuel burned.  Each is (rider, text) or None."""
    racers = race.racers
    timed = [r for r in racers if r.best_lap < 9000]
    fastest = min(timed, key=lambda r: (r.best_lap, r.id)) if timed else None
    boosted = max(racers, key=lambda r: (r.boosts, -r.id))
    finishers = [r for r in racers if r.finished]
    thrifty = min(finishers, key=lambda r: (r.fuel_burned, r.id)) if finishers else None
    return {
        'fastest': (fastest, f'{fastest.best_lap:.1f}S') if fastest else None,
        'boosts': (boosted, f'{boosted.boosts} BOOSTS' if boosted.boosts != 1 else '1 BOOST') if boosted.boosts else None,
        'fuel': (thrifty, f'{thrifty.fuel_burned:.0f} BURNED') if thrifty else None,
    }


def shortest_leg_costs(race):
    """Minimum distance for every leg (start to checkpoint 1, ... checkpoint 12 back to the start)."""
    return [shortest_path(race.g, a, b, 'Distance')['cost'] for a, b in race._legs()]


def route_length(race, route):
    return sum(race.g.edge_between(a, b).distance for a, b in zip(route, route[1:]) if race.g.edge_between(a, b))


def ride_report(race, rid=0, planned_stops=0):
    """What one rider did: distance, refuels, boosts, fuel left, and how that compares with the shortest line.
    detour = (leg number, extra distance) for the leg that cost the most extra, or None if every leg was close to shortest."""
    r = race.racers[rid]
    legs = shortest_leg_costs(race)
    per = len(legs)
    shortest_total = sum(legs)*race.laps
    extra = (r.distance/shortest_total-1.0) if shortest_total and r.distance else 0.0
    worst = None
    for i, d in enumerate(r.leg_distance):
        over = d-legs[i % per]
        if over > max(8.0, 0.08*legs[i % per]) and (worst is None or over > worst[1]):
            worst = (i % per, over)
    return dict(distance=r.distance, refuels=r.refuels, planned=planned_stops, boosts=r.boosts, fuel_left=max(0.0, r.fuel),
                extra=extra, shortest_total=shortest_total, detour=worst, trail=list(r.trail), shortest=list(race.main_route))
