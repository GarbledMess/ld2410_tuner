"""One hybrid fit: evidence horizon, cached-cell search, common-fidelity scoring, selection.

``fit`` applies the evidence horizons, folds training cells only from days that
intersect the label regions, searches candidates (plus quiet-presence candidates
when occupied evidence is short), scores every compared pattern at one fidelity
with its quiet-presence pass, and selects with the evidence band and guards.
Reported ``before``/``after`` are pure training error costs; the quiet prior and
selection costs are separate diagnostics. Temporary files never outlive the fit.

Move and still have different roles. A radar with still channels gets its move gates from the
gap rule (``move_rule``: catch arrivals, clear of the empty room's noise) and its still gates
from the search on a still-only problem: the search never sees or weighs a move column, and
its presence labels leave out the presence only move sees (still at its empty noise there).
A radar tuning only move gates has nothing else to carry presence, so its move gates are
searched. Reports and checks score the full pattern, move and still together.
"""

import tempfile
from bisect import bisect_right
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import anomaly, gaps, leeway, selection
from .constants import (
    PRESENCE_ROUNDS,
    PRESENCE_SHIFTS,
    ROBUST_SEARCH_MIN_WEIGHT,
    ROBUST_SHORTLIST,
    ROBUST_SWEEPS,
)
from .domains import normalize_pattern
from .evaluate import Evaluators, evaluate_patterns, plan_scores, score_regions
from .evidence import evidence_horizon
from .move_rule import move_plan, still_truth
from .search import _unique, collect_training, quiet_candidates, run_search
from .search_data import pure_cells
from .training import TrainingStore
from .types import FitResult

STATES = ("present", "not_present")


class LabelDays:
    """The fit's day source restricted to days that intersect its label regions."""

    def __init__(self, days, regions):
        self.days = days
        self.starts = [a for a, _ in regions]
        self.ends = [b for _, b in regions]
        bounds = getattr(days, "bounds", None)
        if bounds is not None:
            self.bounds = bounds

    def _wanted(self, date):
        bounds = getattr(self, "bounds", None)
        if bounds is None:
            return True
        lo, hi = bounds(date)
        i = bisect_right(self.ends, lo)
        return i < len(self.starts) and self.starts[i] < hi

    def dates(self, device_id):
        return (date for date in self.days.dates(device_id) if self._wanted(date))

    def digest(self, device_id, date, channels):
        return self.days.digest(device_id, date, channels)


def with_horizon(problem):
    """Each zone's truth after the automatic and human evidence horizons."""
    zones = tuple(
        replace(z, truth=evidence_horizon(z.truth, problem.end, problem.policy))
        for z in problem.zones
    )
    return replace(problem, zones=zones)


def prepared(problem):
    """Horizon-clipped truth, read only within the hull of the label regions.

    Regions already include the timing warm-up, so nothing outside the hull is
    labelled or within timing reach: narrowing the window changes no score.
    """
    problem = with_horizon(problem)
    regions = score_regions(problem)
    if regions:
        problem = replace(problem, start=regions[0][0], end=regions[-1][1])
    return replace(problem, days=LabelDays(problem.days, regions))


class FitSession:
    """What the passes over one problem share when only their evidence policy differs.

    A policy changes what a label costs, never which rows a label covers or what a threshold
    detects: compiled training rows and replay records stay true across policies. Everything a
    search leaves on the training store is dropped between fits, policy-keyed or not, and a
    caller frees the records before starting another search.
    """

    def __enter__(self):
        self._temp = tempfile.TemporaryDirectory(prefix="hybrid-fit-")
        self.directory = Path(self._temp.name)
        self._store, self._compiled, self._clean = None, None, None
        self._evaluators = None
        return self

    def __exit__(self, *_):
        try:
            self.release_records()
            self._release_store()
        finally:
            self._temp.cleanup()

    def release_records(self):
        """Free every replay record: a search never starts with another's files open."""
        if self._evaluators is not None:
            self._evaluators.close()
        self._evaluators = None

    def _release_store(self):
        if self._store is not None:
            self._store.close()
        self._store = None

    def training(self, problem):
        """Training rows of ``problem``, compiled unless the last fit's rows are the same."""
        compiled = problem.start, problem.end, problem.zones, _sources(problem), _channels(problem)
        if compiled == self._compiled:
            self._store.__dict__.clear()
            self._store.__dict__.update(self._clean)
            return self._store
        self._release_store()
        self._store = TrainingStore(self.directory)
        collect_training(problem, self._store)
        self._compiled, self._clean = compiled, dict(self._store.__dict__)
        return self._store

    def evaluators(self, problem, plan):
        """Evaluators of ``plan`` for ``problem``, with records already made over its regions."""
        found = self._evaluators
        if found is not None and found.plan.regions == plan.regions:
            if _detects_alike(found.problem, problem):
                found.adopt(problem, plan)
                return found
        self.release_records()
        self._evaluators = Evaluators(problem, plan, directory=self.directory)
        return self._evaluators


def _sources(problem):
    """Which row sources ``problem`` reads, seen through a still-only channel view."""
    return tuple(
        (rid, id(rows.source if isinstance(rows, _ChannelRows) else rows))
        for rid, rows in sorted(problem.rows.items())
    )


def _detects_alike(one, other):
    """Whether replay records of ``one`` are true of ``other``: same rows, settings and support."""
    if one.radars != other.radars:
        return False
    models, others = (item.policy.quality.get("models", {}) for item in (one, other))
    return all(
        one.rows.get(rid) is other.rows.get(rid) and models.get(rid) is others.get(rid)
        for rid in one.radars
    )


def _channels(problem):
    return tuple((rid, radar.channels) for rid, radar in sorted(problem.radars.items()))


@dataclass
class FitState:
    """Everything a later masked re-score reuses: candidates, plan and records."""

    problem: object
    training: object
    session: FitSession
    start: dict
    engine: object = None
    patterns: list = field(default_factory=list)
    plan: object = None
    evaluators: object = None
    scores: list = field(default_factory=list)
    quiet: list = field(default_factory=list)
    compared: list = field(default_factory=list)
    quiet_search: bool = False


def search_candidates(state):
    """Start-first finalists, plus quiet candidates when the prior weight is high."""
    problem, training = state.problem, state.training
    cells = pure_cells(training)
    if not all(cells.get(s) for s in STATES):
        return [state.start]
    state.engine, patterns = run_search(problem, training)
    weights = selection.weights(problem)
    state.quiet_search = max(weights.values(), default=0) > ROBUST_SEARCH_MIN_WEIGHT
    if state.quiet_search:
        extra = quiet_candidates(
            problem, training, state.engine, sweeps=ROBUST_SWEEPS, shortlist=ROBUST_SHORTLIST
        )
        patterns = _unique([*patterns, *extra], state.engine.coordinates)
    return patterns


def score(state, patterns, *, zones=None, keep=1, quiet=True):
    """Common-fidelity base and quiet scores; returns (indexes, base, quiet)."""
    problem = state.problem

    def rank(value):
        return selection.selection_costs(problem, [value], [value["quiet"]])[0][0]

    scores = evaluate_patterns(
        problem,
        patterns,
        state.plan,
        quiet=quiet,
        rank=rank,
        evaluators=state.evaluators,
        zones=zones,
        keep=keep,
        attribution=not _defer_attribution(state),
    )
    base = [{k: v for k, v in s.items() if k != "quiet"} for s in scores]
    return [s["pattern_index"] for s in scores], base, [s.get("quiet") for s in scores]


def _totals(metrics):
    zones = metrics["zones"].values()
    return {
        key: sum(z[key] for z in zones)
        for key in ("occupied_seconds", "empty_seconds", "occupied_episodes", "empty_periods")
    }


def _human_seconds(problem):
    return sum(
        max(0.0, min(s.end, problem.end) - max(s.start, problem.start))
        for z in problem.zones
        for s in z.truth
        if s.source == "human" and s.state in STATES
    )


def evidence(state):
    policy = state.problem.policy
    return {
        **_totals(state.scores[0]),
        "human_seconds": _human_seconds(state.problem),
        "pure_cells": pure_cells(state.training),
        "automatic_horizon_days": policy.automatic_horizon_days,
        "human_evidence_hours": policy.human_evidence_hours,
    }


def first_fit(state):
    """Search, plan once for every compared pattern, score, and select."""
    state.patterns = search_candidates(state)
    state.plan = plan_scores(state.problem, len(state.patterns), quiet=True)
    state.evaluators = state.session.evaluators(state.problem, state.plan)
    indexes, state.scores, state.quiet = score(state, state.patterns)
    state.compared = [state.patterns[i] for i in indexes]
    totals = _totals(state.scores[0])
    missing = [
        s
        for s, key in zip(STATES, ("occupied_seconds", "empty_seconds"), strict=True)
        if not totals[key]
    ]
    if missing:
        return 0, {"why": "insufficient evidence"}, missing
    stats = state.engine.stats if state.engine is not None else {}
    pick, info = selection.choose(state.problem, state.compared, state.scores, state.quiet, stats)
    return pick, info, []


def _lowered(pattern, amount, radars):
    """Each threshold ``amount`` lower, at the next value its radar supports (at least a step)."""

    def lower(domain, threshold):
        below = [t for t in domain if t < threshold]
        wanted = threshold - amount
        return max((t for t in below if t <= wanted), default=below[0] if below else threshold)

    return {
        rid: {c: lower(radars[rid].domains[c], t) for c, t in row.items()}
        for rid, row in pattern.items()
    }


def _gate_steps(pattern, radars):
    """Every pattern one supported step lower on a single channel."""
    for rid, row in pattern.items():
        for c, threshold in row.items():
            below = [t for t in radars[rid].domains[c] if t < threshold]
            if below:
                yield {**pattern, rid: {**row, c: below[-1]}}


def _presence_walk(state, base, zones):
    """Lower thresholds while presence is worth the false time: all together first, because
    that step is cheap to test, then one gate at a time, so a noisy gate stops only itself.

    The walk compares base scores alone, so only the pattern it ends on is priced for quiet."""
    radars = state.problem.radars
    current, found = base, None
    moves = [_lowered(base, k, radars) for k in PRESENCE_SHIFTS]
    for _ in range(PRESENCE_ROUNDS):
        patterns = _dedupe([current, *moves, *_gate_steps(current, radars)])
        _, scores, _ = score(state, patterns, zones=zones, keep=len(patterns), quiet=False)
        chosen = selection.presence_shift(scores)
        if chosen == 0:
            break
        current, found, moves = patterns[chosen], scores[chosen], []
    if found is None:
        return current, None
    return current, (found, score(state, [current], zones=zones)[2][0])


def presence_shift(state, pick, info, zones=None):
    """Spend false-active time on presence the cost-ranked candidates leave behind."""
    base = state.compared[pick]
    current, found = _presence_walk(state, base, zones)
    info["presence_shift"] = max(base[r][c] - current[r][c] for r in base for c in base[r])
    if found is None:
        return pick
    state.compared.append(current)
    state.scores.append(found[0])
    state.quiet.append(found[1])
    return len(state.compared) - 1


def _shift_scorer(state, pick, zones):
    """Scores of the choice shifted, each distinct pattern scored once (the choice never)."""
    base = state.compared[pick]
    radars, known = state.problem.radars, {_key(base): state.scores[pick]}

    def scorer(shifts):
        patterns = [leeway.shifted(base, t, radars) for t in shifts]
        fresh = [p for p in _dedupe(patterns) if _key(p) not in known]
        if fresh:
            indexes, scores, _ = score(state, fresh, zones=zones, keep=len(fresh), quiet=False)
            known.update((_key(fresh[i]), s) for i, s in zip(indexes, scores, strict=True))
        return [known[_key(p)] for p in patterns]

    return scorer


def centred(state, pick, info, zones=None):
    """Move the choice into the middle of its room when its evidence leaves some."""
    base = state.compared[pick]
    scorer = _shift_scorer(state, pick, zones)
    shift, below, above, before = leeway.room(scorer)
    info["leeway"] = {"shift": shift, "below": below, "above": above, "before": before}
    pattern = leeway.shifted(base, shift, state.problem.radars)
    if pattern == base:
        return pick
    state.compared.append(pattern)
    state.scores.append(scorer([shift])[0])
    state.quiet.append(score(state, [pattern], zones=zones)[2][0])
    return len(state.compared) - 1


def _defer_attribution(state):
    return any(len(zone.members) > 1 for zone in state.problem.zones)


def _reported_scores(state, pick):
    """Hydrate only report metrics from vectors already present in replay records."""
    if not _defer_attribution(state):
        return state.scores[0], state.scores[pick]
    indexes = tuple(dict.fromkeys((0, pick)))
    mode = "cells" if state.plan.mode == "cells" else "exact"
    patterns = [state.compared[i] for i in indexes]
    scores = state.evaluators.get(mode).scores(patterns, zones=state.problem.zones)
    reported = {i: {**state.scores[i], **score} for i, score in zip(indexes, scores, strict=True)}
    return reported[0], reported[pick]


def result(state, pick, info, missing, extra=None):
    """FitResult with pure error costs and separately reported selection terms."""
    costs = selection.selection_costs(state.problem, state.scores, state.quiet)
    before, after = _reported_scores(state, pick)
    status = "insufficient" if missing else ("fitted" if pick else "kept")
    diagnostics = {
        "status": status,
        "scoring_mode": state.plan.mode,
        "score_plan": state.plan,
        "decision": info,
        "finalists": len(state.patterns),
        "scored": len(state.scores),
        "quiet_search": state.quiet_search,
        "quiet_weight": selection.weights(state.problem),
        "baseline_cost": costs[0][0],
        "base_cost": selection.base_cost(after),
        "quiet_cost": costs[pick][1],
        "selection_cost": costs[pick][0],
        "row_work": state.plan.row_count,
        "operations": state.evaluators.operations,
        "spilled_bytes": state.evaluators.spilled_bytes,
        "evidence": evidence(state),
    }
    if missing:
        diagnostics["insufficient_classes"] = missing
    diagnostics.update(extra or {})
    thresholds = {rid: dict(v) for rid, v in state.compared[pick].items()}
    return FitResult(thresholds, before, after, diagnostics)


def _key(pattern):
    return tuple((rid, tuple(sorted(v.items()))) for rid, v in sorted(pattern.items()))


def _dedupe(patterns):
    seen, out = set(), []
    for pattern in patterns:
        key = _key(pattern)
        if key not in seen:
            seen.add(key)
            out.append(pattern)
    return out


def _rescore_patterns(state, masked, found, first):
    """Fit 1's start, choice and candidates plus closed-form masked gap centres."""
    quiet = max(selection.weights(masked).values(), default=0) > ROBUST_SEARCH_MIN_WEIGHT
    seeds, stats = anomaly.masked_seeds(
        masked, state.training, found.masks, state.start, quiet=quiet
    )
    return _dedupe([state.start, first, *state.patterns, *seeds]), stats


def _masked_fit(state, found, first):
    """Re-score fit 1's shortlist with suspects masked (no search, same fidelity)."""
    masked = anomaly.masked_problem(state.problem, found.masks)
    patterns, stats = _rescore_patterns(state, masked, found, first)
    work = anomaly.operations(state.problem, state.plan, len(patterns))
    if not anomaly.within_budget(work):
        return None, work, None, None
    second = replace(state, problem=masked, patterns=patterns, quiet_search=state.quiet_search)
    indexes, second.scores, second.quiet = score(second, patterns, zones=masked.zones, keep=2)
    second.compared = [patterns[i] for i in indexes]
    pick, info = selection.choose(masked, second.compared, second.scores, second.quiet, stats)
    return second, work, pick, info


def _gain(second, pick, first):
    costs = selection.selection_costs(second.problem, second.scores, second.quiet)
    at = second.compared.index(first) if first in second.compared else 0
    return costs[at][0] - costs[pick][0]


def audited(state, first, unshifted):
    """Fit 1 unless masking audited suspects improves selection beyond the band."""
    found = anomaly.audit(state.problem, state.training)
    if not found.accepted:
        first.diagnostics["anomaly"] = anomaly.report(found, "clean")
        return first
    # Against the unshifted choice: the shift's false time must not make masking look better.
    second, work, choice, info = _masked_fit(state, found, unshifted)
    if second is None:
        status = "kept: not tested (operation budget)"
        first.diagnostics["anomaly"] = anomaly.report(found, status, work=work)
        return first
    totals = _totals(second.scores[0])
    gain = _gain(second, choice, unshifted)
    margin = anomaly.masked_margin(second.scores[0])
    measured = {"gain": round(gain, 6), "margin": round(margin, 6), "work": work}
    if totals["occupied_seconds"] and totals["empty_seconds"] and gain > margin:
        summary = {
            "status": first.diagnostics["status"],
            "thresholds": first.thresholds,
            "base_cost": first.diagnostics["base_cost"],
            "selection_cost": first.diagnostics["selection_cost"],
        }
        report = anomaly.report(found, "discarded", **measured)
        # Reports re-measure on the same masked truth: discarded time stays unobserved.
        report["discarded_intervals"] = {
            gid: [list(span) for span in spans] for gid, spans in found.masks.items()
        }
        extra = {"anomaly": report, "first_fit": summary}
        choice = presence_shift(second, choice, info, second.problem.zones)
        choice = centred(second, choice, info, second.problem.zones)
        return result(second, choice, info, [], extra)
    first.diagnostics["anomaly"] = anomaly.report(found, "kept: no influence", **measured)
    return first


def fit(problem, *, audit=True, session=None):
    """Fit one shared threshold vector per radar for every zone of ``problem``.

    With ``audit`` (the production default) suspect label stretches are masked
    and fit 1's candidates re-scored; the masked choice replaces fit 1 only when
    its selection gain on the retained labels exceeds their evidence band.
    A ``session`` lets fits of the same rows under another policy reuse their work.
    Thresholds are first limited to each gate's noise-to-presence gap
    (``gaps``), read from every recording of the window, labelled or not, and Empty
    time in which a gate reads plainly above its gap is dropped (reported as
    ``gaps.discarded_intervals``). Without evidence for both classes, gates the fit did not
    move keep their current thresholds.
    """
    current = normalize_pattern(problem.radars)
    problem, dropped = gaps.bounded(problem)
    snapped = normalize_pattern(problem.radars)
    problem = prepared(problem)
    plan = move_plan(still_carried(problem))
    searched = still_only(still_truth(problem, plan))
    if session is not None:
        found = with_moves(_fit(searched, audit, session), problem, plan.thresholds)
    else:
        with FitSession() as own:
            found = with_moves(_fit(searched, audit, own), problem, plan.thresholds)
    found.diagnostics["gaps"] = {
        "discarded_intervals": {gid: [list(t) for t in v] for gid, v in dropped.items()}
    }
    if found.diagnostics.get("status") == "insufficient":
        return replace(found, thresholds=_unsnapped(found.thresholds, snapped, current))
    return found


def _unsnapped(thresholds, snapped, current):
    """Without the evidence to judge them, gates the fit left where the gap pass moved them
    go back to their current thresholds: a gap alone never moves a threshold."""
    return {
        rid: {c: current[rid][c] if t == snapped[rid][c] else t for c, t in pattern.items()}
        for rid, pattern in thresholds.items()
    }


def _still_channels(radar):
    return tuple(c for c in radar.channels if c % 2)


def still_carried(problem):
    """Only the radars whose presence a still gate carries: their move gates follow the rule."""
    radars = {rid: r for rid, r in problem.radars.items() if _still_channels(r)}
    return replace(problem, radars=radars)


class _ChannelRows:
    """A row source whose windows carry only ``channels``; everything else is the source's."""

    def __init__(self, source, channels):
        self.source, self.channels = source, channels

    def window(self, lo, hi):
        times, ends, columns = self.source.window(lo, hi)
        return times, ends, {c: columns[c] for c in self.channels}

    def __getattr__(self, name):
        return getattr(self.source, name)


class _ChannelDays:
    """Day digests read with each radar's full channels, so a still-only fit shares the
    digests and caches every other pass reads; consumers index only the channels they fit."""

    def __init__(self, days, channels):
        self.days, self.channels = days, channels

    def digest(self, device_id, date, _channels):
        return self.days.digest(device_id, date, self.channels[device_id])

    def __getattr__(self, name):
        return getattr(self.days, name)


def still_only(problem):
    """``problem`` without the move channels of radars that have still channels."""
    full = {rid: radar.channels for rid, radar in problem.radars.items()}
    radars, rows = {}, dict(problem.rows)
    for rid, radar in problem.radars.items():
        keep = _still_channels(radar) or radar.channels
        if keep == radar.channels:
            radars[rid] = radar
            continue
        radars[rid] = replace(
            radar,
            channels=keep,
            domains={c: radar.domains[c] for c in keep},
            current={c: radar.current[c] for c in keep},
        )
        if rid in rows and hasattr(rows[rid], "window"):
            rows[rid] = _ChannelRows(rows[rid], keep)
    if radars == problem.radars:
        return problem
    days = _ChannelDays(problem.days, full) if problem.days is not None else None
    return replace(problem, radars=radars, rows=rows, days=days)


def with_moves(found, problem, moves):
    """The full pattern: current values, then the still search's, then the move rule's."""
    current = normalize_pattern(problem.radars)
    thresholds = {
        rid: {**current[rid], **found.thresholds.get(rid, {}), **moves.get(rid, {})}
        for rid in problem.radars
    }
    diagnostics = {**found.diagnostics, "move_rule": moves}
    return replace(found, thresholds=thresholds, diagnostics=diagnostics)


def _fit(problem, audit, session):
    training = session.training(problem)
    state = FitState(problem, training, session, normalize_pattern(problem.radars))
    pick, info, missing = first_fit(state)
    if missing:
        return result(state, pick, info, missing)
    unshifted = state.compared[pick]
    shifted = presence_shift(state, pick, info)
    first = result(state, centred(state, shifted, info), info, missing)
    return audited(state, first, unshifted) if audit else first
