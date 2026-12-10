"""Leeway on both sides: a chosen pattern moves into the middle of the room its evidence gives."""

import random

import test_tuner  # noqa: F401
from test_hybrid_evidence import truth
from test_hybrid_selection import fit_problem
from tuner_under_test.engine.hybrid.types import RadarSpec


def _scored(empty, missed):
    parts = {
        "present": {"time_fraction": missed / 100, "episode_fraction": 0.0},
        "not_present": {"time_fraction": empty / 100, "episode_fraction": 0.0},
    }
    return {"class_components": parts}


def _scorer(threshold, empty_top, presence_bottom, seen):
    """Shifts of one gate at ``threshold``: empty error below ``empty_top``, misses above
    ``presence_bottom`` (strictly-above detection)."""

    def scorer(shifts):
        seen.extend(shifts)
        return [
            _scored(
                max(0, empty_top - (threshold + s)), max(0, threshold + s - presence_bottom + 1)
            )
            for s in shifts
        ]

    return scorer


def test_a_choice_on_the_empty_edge_moves_to_the_middle_of_the_gap():
    from tuner_under_test.engine.hybrid.leeway import room

    seen = []
    # Empty readings reach 30, presence starts at 40: 30..39 detect all presence, none empty.
    assert room(_scorer(30, 30, 40, seen)) == (5, 5, 4, 0)
    assert room(_scorer(39, 30, 40, seen)) == (-4, 5, 4, 0)
    assert max(map(abs, seen)) <= 12  # the scan stops at the first worse batch


def test_no_room_keeps_the_choice():
    from tuner_under_test.engine.hybrid.leeway import room

    # Classes overlap: every shift is worse on one side, so the choice stays where it is.
    assert room(_scorer(35, 37, 33, [])) == (0, 0, 0, 0)


def test_the_scan_stops_at_its_reach():
    from tuner_under_test.engine.hybrid.leeway import REACH, room

    seen = []
    shift, below, above, before = room(_scorer(50, 0, 101, seen))
    assert (below, above) == (REACH + shift, REACH - shift)
    assert max(map(abs, seen)) == REACH


def test_shifts_keep_switched_off_gates_off_and_follow_the_domain():
    from tuner_under_test.engine.hybrid.leeway import shifted

    radar = RadarSpec(
        "a",
        (0, 1, 2),
        {0: tuple(range(0, 101, 5)), 1: tuple(range(101)), 2: tuple(range(101))},
        {0: 30, 1: 100, 2: 98},
        {},
    )
    radars = {"a": radar}
    pattern = {"a": {0: 30, 1: 100, 2: 98}}
    assert shifted(pattern, 4, radars) == {"a": {0: 35, 1: 100, 2: 99}}  # never switched off
    assert shifted(pattern, -2, radars) == {"a": {0: 30, 1: 100, 2: 96}}
    assert shifted(pattern, -200, radars) == {"a": {0: 0, 1: 100, 2: 0}}


def _hallway(passes, seed, presence=(40, 80)):
    rng = random.Random(seed)
    rows, spans, t = [], [], 0
    for i in range(passes + 1):
        lo = t
        for _ in range(2214 // 6):
            flicker = rng.random() < 0.01
            rows.append((t, t + 6, [rng.randint(15, 30) if flicker else rng.randint(3, 12)]))
            t += 6
        spans.append(truth(lo, t, "not_present", episode=f"e{i}"))
        if i < passes:
            for k in range(5):
                rows.append((t + 6 * k, t + 6 * k + 6, [rng.randint(*presence)]))
            spans.append(truth(t, t + 30, episode=f"p{i}"))
            t += 30
    return [(a, b, v + [255] * 17) for a, b, v in rows], tuple(spans)


def test_fit_keeps_leeway_from_both_empty_noise_and_presence():
    from tuner_under_test.engine.hybrid.engine import fit

    for passes, seed in ((3, 2), (6, 1), (12, 5)):
        rows, spans = _hallway(passes, seed)
        empty_top = max(v[0] for a, b, v in rows if v[0] < 40)
        presence_bottom = min(v[0] for a, b, v in rows if v[0] >= 40)
        got = fit(fit_problem(rows, spans, current=50))
        threshold = got.thresholds["a"][0]
        room = got.diagnostics["decision"]["leeway"]
        assert threshold - empty_top >= 4 and presence_bottom - threshold >= 4, (passes, threshold)
        assert min(room["below"], room["above"]) >= 4
        assert got.after["false_triggers"] == 0 and got.after["missed_seconds"] == 0


def test_fit_never_trades_errors_for_leeway(monkeypatch):
    from tuner_under_test.engine.hybrid import engine, leeway

    def errors(got):
        return got.after["false_active_seconds"], got.after["missed_seconds"]

    for presence in ((40, 80), (20, 45)):  # a clear gap, then presence overlapping the noise
        rows, spans = _hallway(12, 5, presence=presence)
        centred = engine.fit(fit_problem(rows, spans, current=50))
        with monkeypatch.context() as patch:
            patch.setattr(leeway, "REACH", 0)
            edge = engine.fit(fit_problem(rows, spans, current=50))
        assert edge.diagnostics["decision"]["leeway"]["shift"] == 0
        assert all(c <= e for c, e in zip(errors(centred), errors(edge), strict=True))
        assert centred.after["cost"] <= edge.after["cost"] + 1e-9
