"""Leeway on both sides: move a chosen pattern into the middle of the room its evidence gives.

The error cost cannot tell a threshold just above the loudest labelled empty reading, or just
below the quietest labelled presence, from one in the middle of the gap: all three score the
same. On the edge, noise a little louder or presence a little quieter than anything recorded
flips the result. So the chosen pattern is shifted, every searched gate by the same energy.
Downwards, shifts are scored until one makes empty-time error worse than the choice's; upwards,
until one misses more presence. The room is everything between, and the choice moves to its
middle (the upper side on an odd split, as the halfway rule does), so it keeps as much leeway
from labelled empty noise as from labelled presence. Nothing in that room is worse than the choice on either class, so this
never trades errors for leeway. Where the room is the choice alone, it stays: riding an edge is
the last resort, taken only where the evidence leaves no room.

Shifts are scored in batches outwards and at most ``REACH`` either way. Gates switched off
(100) stay off, and no gate is switched off by a shift.
"""

from .selection import _zones, empty_cost

REACH = 24
BATCH = 4
_SAME = 1e-9


def shifted(pattern, amount, radars):
    """Every gate ``amount`` higher, at the nearest value its radar supports below 100."""

    def move(domain, threshold):
        usable = [t for t in domain if t < 100]
        if threshold >= 100 or not usable:
            return threshold
        wanted = threshold + amount
        return min(usable, key=lambda t: (abs(t - wanted), t))

    return {
        rid: {c: move(radars[rid].domains[c], t) for c, t in row.items()}
        for rid, row in pattern.items()
    }


def _missed_cost(metrics):
    part = metrics.get("class_components", {}).get("present")
    return 100 * (part["time_fraction"] + part["episode_fraction"]) if part else 0.0


def measures(score):
    """(empty-time part, missed-presence part) of the error cost, summed over zones."""
    zones = list(_zones(score).values())
    return sum(map(empty_cost, zones)), sum(map(_missed_cost, zones))


def _edge(scorer, step, side, limit):
    """Furthest shift in direction ``step`` before ``side`` of the measures exceeds ``limit``."""
    edge = 0
    while abs(edge) < REACH:
        shifts = [edge + step * k for k in range(1, BATCH + 1) if abs(edge + step * k) <= REACH]
        for shift, found in zip(shifts, scorer(shifts), strict=True):
            if measures(found)[side] > limit + _SAME:
                return edge
            edge = shift
    return edge


def room(scorer):
    """(chosen shift, leeway below it, leeway above it, leeway before moving).

    ``scorer`` maps a list of shifts to their scores; shift 0 is the choice."""
    empty, missed = measures(scorer([0])[0])
    low = _edge(scorer, -1, 0, empty)
    high = _edge(scorer, 1, 1, missed)
    middle = (low + high + 1) // 2
    return middle, middle - low, high - middle, min(-low, high)
