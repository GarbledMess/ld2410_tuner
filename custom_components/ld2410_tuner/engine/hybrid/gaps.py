"""Noise-to-presence gaps read from every recording: learned thresholds stay inside them.

On a gate where people and the empty room read clearly differently, the recordings alone show
it, labelled or not: most of the time sits in a narrow peak at the bottom (the empty room's
noise), some sits well above it (people), and almost none in between. Labels and guesses can be
wrong (an Empty label while someone was there, a Present label over a step-out), and a fit
that trusts them can put a threshold into the noise, where the radar never turns off, or onto
presence's edge. So before the search, each searched gate's six-second maxima over the fit
window form one histogram, and where it shows such a gap, the gate's thresholds are limited to
the gap, short of its top quarter (presence's edge), or off. Labels and guesses still choose
the threshold inside it.

Empty-labelled time in which a gapped gate reads above its gap is someone there, plainly: the
label is wrong there, so that time is dropped from the Empty labels and guesses (the rest of
each label is kept). Otherwise a fit could only catch the person by calling that "empty"
period mostly false-active, which its guards never allow.

A gap is the widest stretch of values, at least ``GAP_MIN_WIDTH`` wide, in which every
``GAP_WINDOW``-wide window holds less than ``GAP_SPARSE`` of the time, beginning within
``GAP_PEAK_REACH`` of the histogram's peak, with at least ``GAP_NOISE_SHARE`` of the time below
it and ``GAP_PRESENCE_SHARE`` above it. A gate whose quiet presence fills the middle (a bedroom)
has none, and is left as it was.
"""

from dataclasses import replace
from operator import add
from re import finditer

from .constants import (
    GAP_MIN_WIDTH,
    GAP_NOISE_SHARE,
    GAP_PEAK_REACH,
    GAP_PRESENCE_SHARE,
    GAP_SPARSE,
    GAP_WINDOW,
)
from .domains import normalize_pattern

VALUES = 101


def find(histogram):
    """``(low, high)``: the gap of a 101-value histogram (any units), or None."""
    total = sum(histogram)
    if not total:
        return None
    share = [mass / total for mass in histogram]
    below = GAP_WINDOW // 2 - 1
    window = [sum(share[max(0, v - below) : v + GAP_WINDOW - below]) for v in range(VALUES)]
    peak = max(range(VALUES), key=lambda v: (share[v], -v))
    found = [
        (low, high)
        for low, high in _sparse(window)
        if high - low >= GAP_MIN_WIDTH
        and peak <= low <= peak + GAP_PEAK_REACH
        and sum(share[:low]) >= GAP_NOISE_SHARE
        and sum(share[high + 1 :]) >= GAP_PRESENCE_SHARE
    ]
    # The widest; the lowest of equally wide ones.
    return max(found, key=lambda gap: (gap[1] - gap[0], -gap[0]), default=None)


def _sparse(window):
    """Each run ``(low, high)`` of values whose window holds less than ``GAP_SPARSE``."""
    v = 0
    while v < VALUES:
        if window[v] >= GAP_SPARSE:
            v += 1
            continue
        low = v
        while v < VALUES and window[v] < GAP_SPARSE:
            v += 1
        yield low, v - 1


def allowed(domain, gap):
    """``domain`` limited to ``gap``, from where the noise ends up to a quarter of the gap
    short of presence, and its top value (off); whole when none of its values lie there.
    Quiet presence can read anywhere in the gap, thinly, so the floor is the noise's end:
    any higher and that presence is cut off; labels and guesses choose the rest."""
    low, high = gap
    inside = tuple(t for t in domain if low <= t <= high - (high - low) / 4)
    if not inside:
        return domain
    return inside if domain[-1] in inside else (*inside, domain[-1])


def histograms(days, rid, channels, spans=()):
    """Per channel, how many six-second cells read each value, over every recorded day; and
    the digests of the days that ``spans`` overlap. A day source that can (``day_counts``)
    reuses the counts of the other days across the fits of one Learn."""
    found, digests = {c: [0] * VALUES for c in channels}, []
    for date in days.dates(rid):
        counts, digest = _day(days, rid, date, channels, spans)
        if digest is not None:
            digests.append(digest)
        for channel, values in counts.items():
            found[channel] = list(map(add, found[channel], values))
    return found, digests


def _day(days, rid, date, channels, spans):
    """One day's value counts, and its digest when ``spans`` overlap it."""
    counted = getattr(days, "day_counts", None)
    if counted is not None and not _overlaps(spans, *days.bounds(date)):
        return counted(rid, date, channels, value_counts) or {}, None
    digest = days.digest(rid, date, channels)
    if digest is None:
        return {}, None
    kept = digest if _overlaps(spans, *_span(digest)) else None
    return value_counts(digest.channels, channels), kept


def value_counts(columns, channels):
    """Per channel, how many cells of its six-second ``columns`` read each value."""
    return {c: list(map(columns[c].count, range(VALUES))) for c in channels}


def _span(digest):
    return digest.k0 * digest.resolution, (digest.k0 + digest.n) * digest.resolution


def _overlaps(spans, lo, hi):
    return any(s.start < hi and s.end > lo for s in spans)


def busy(digests, highs):
    """The times, merged and in order, in which any gate of ``highs`` reads at least its
    value: someone is plainly there."""
    found = []
    for digest in digests:
        mask = bytes(digest.n)
        for channel, high in highs.items():
            table = bytes(int(high <= v < VALUES) for v in range(256))
            column = digest.channels[channel].translate(table)
            mask = bytes(a | b for a, b in zip(mask, column, strict=False))
        for run in finditer(b"+", mask):
            lo = (digest.k0 + run.start()) * digest.resolution
            hi = (digest.k0 + run.end()) * digest.resolution
            if found and lo <= found[-1][1]:
                found[-1] = found[-1][0], max(hi, found[-1][1])
            else:
                found.append((lo, hi))
    return found


def without(span, times):
    """The pieces of ``span`` outside ``times`` (ordered, disjoint intervals)."""
    pieces, start = [], span.start
    for lo, hi in times:
        if hi <= start or lo >= span.end:
            continue
        if lo > start:
            pieces.append(replace(span, end=lo, start=start))
        start = max(start, hi)
    if start < span.end:
        pieces.append(replace(span, start=start))
    return pieces


def _empty_spans(problem, rid):
    return [
        s
        for zone in problem.zones
        if rid in zone.members
        for s in zone.truth
        if s.state == "not_present"
    ]


def bounded(problem):
    """``problem`` with each radar's gapped gates limited to their gap, its current
    thresholds moved to the nearest allowed value, and Empty time in which someone is plainly
    there dropped from its zones; and that dropped time, ``{zone group id: [(lo, hi)]}``."""
    if problem.days is None:
        return problem, {}
    radars, present = {}, {}
    for rid, radar in problem.radars.items():
        radars[rid], present[rid] = _radar(problem, rid, radar)
    current = normalize_pattern(radars)
    radars = {rid: replace(radar, current=current[rid]) for rid, radar in radars.items()}
    zones, dropped = [], {}
    for zone in problem.zones:
        times = _merged(t for rid in zone.members for t in present.get(rid, ()))
        kept = drop_empty(zone, times)
        zones.append(kept)
        removed = _removed(zone, kept)
        if removed:
            dropped[zone.group_id] = removed
    return replace(problem, radars=radars, zones=tuple(zones)), dropped


def _radar(problem, rid, radar):
    """``radar`` with its gapped gates bounded, and the times it plainly sees someone during
    Empty labels and guesses."""
    spans = _empty_spans(problem, rid)
    found, digests = histograms(problem.days, rid, radar.channels, spans)
    domains, highs = dict(radar.domains), {}
    for channel in radar.channels:
        gap = find(found[channel])
        if gap is not None:
            domains[channel] = allowed(radar.domains[channel], gap)
            highs[channel] = gap[1] + 1
    return replace(radar, domains=domains), busy(digests, highs) if highs else []


def drop_empty(zone, times):
    """``zone`` without Empty labels or guesses during ``times`` (ordered, disjoint)."""
    if not times:
        return zone
    truth = []
    for span in zone.truth:
        truth.extend(without(span, times) if span.state == "not_present" else (span,))
    return replace(zone, truth=tuple(truth))


def _merged(times):
    found = []
    for lo, hi in sorted(times):
        if found and lo <= found[-1][1]:
            found[-1] = found[-1][0], max(hi, found[-1][1])
        else:
            found.append((lo, hi))
    return found


def _removed(before, after):
    """The Empty time ``before`` holds and ``after`` does not, merged."""
    kept = _merged((s.start, s.end) for s in after.truth if s.state == "not_present")
    return _merged(
        piece
        for span in before.truth
        if span.state == "not_present"
        for piece in _outside((span.start, span.end), kept)
    )


def _outside(interval, times):
    start, end = interval
    for lo, hi in times:
        if hi <= start or lo >= end:
            continue
        if lo > start:
            yield start, lo
        start = max(start, hi)
    if start < end:
        yield start, end
