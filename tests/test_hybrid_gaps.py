"""Unlabelled noise-to-presence gaps keep every learned threshold inside the gap."""

import random
from dataclasses import replace

import pytest
import test_tuner  # noqa: F401
from test_hybrid_anomaly import TIMING, B, CachedDays
from test_hybrid_evidence import truth as span
from test_hybrid_exact import Rows
from tuner_under_test.engine.hybrid import gaps
from tuner_under_test.engine.hybrid.engine import fit as engine_fit
from tuner_under_test.engine.hybrid.types import EvidencePolicy, FitProblem, RadarSpec, ZoneSpec


def histogram(mass):
    """``mass``: {value: share of time}; the rest of the 101 values hold none."""
    found = [0.0] * 101
    for value, share in mass.items():
        found[value] = share
    return found


def spread(low, high, share):
    return dict.fromkeys(range(low, high + 1), share / (high - low + 1))


def test_a_noise_peak_and_a_presence_peak_leave_the_gap_between_them():
    found = gaps.find(histogram({**spread(0, 9, 0.75), **spread(90, 100, 0.25)}))
    assert found is not None
    low, high = found
    assert 9 < low <= 15 and 84 <= high < 90


def test_no_presence_above_the_noise_leaves_no_gap():
    assert gaps.find(histogram(spread(0, 9, 1.0))) is None


def test_presence_spread_through_the_middle_leaves_no_gap():
    # A bedroom: quiet presence fills every value between the noise and the loud readings.
    assert gaps.find(histogram({**spread(0, 9, 0.2), **spread(10, 100, 0.8)})) is None


def test_a_sparse_stretch_far_above_the_noise_peak_is_not_a_gap():
    # Readings fill 0-65 (noise and quiet presence alike); only 66-95 is sparse.
    mass = {**spread(0, 9, 0.4), **spread(10, 65, 0.5), **spread(96, 100, 0.1)}
    assert gaps.find(histogram(mass)) is None


def test_a_narrow_sparse_stretch_is_not_a_gap():
    assert gaps.find(histogram({**spread(0, 20, 0.7), **spread(30, 100, 0.3)})) is None


def test_empty_time_holds_no_gap():
    assert gaps.find([0.0] * 101) is None


def test_thresholds_run_from_where_the_noise_ends_to_a_quarter_short_of_presence_and_off():
    domain = tuple(range(101))
    allowed = gaps.allowed(domain, (10, 90))
    assert allowed == (*range(10, 71), 100)


def test_quiet_presence_just_above_the_noise_stays_reachable():
    """Regression (a bedroom, 14 Dec): presence spread thinly across a wide gap was cut
    off by a floor a quarter of the way up, and Learn fell short of its recall target."""
    assert gaps.allowed(tuple(range(101)), (15, 94))[0] == 15


def test_a_domain_without_values_in_the_gap_is_left_whole():
    domain = (0, 5, 95, 100)
    assert gaps.allowed(domain, (10, 90)) == domain


def office_rows(seed=3):
    """1 s rows of an office: the empty room reads 0-9 on still gate 0 (channel 1), a person
    85-100; every other channel is 0-9 noise throughout."""
    rng = random.Random(seed)
    segments = [
        (7200, "empty"),  # unlabelled empty
        (750, "busy"),  # labelled Present ...
        (300, "empty"),  # ... with a step-out inside the label
        (750, "busy"),
        (1200, "empty"),  # labelled Empty, right
        (1800, "busy"),  # labelled Empty, wrong: someone was there
        (7200, "empty"),  # unlabelled empty
    ]
    rows, spans, t = [], [], float(B + 3600)
    for seconds, kind in segments:
        spans.append((t, t + seconds))
        for _ in range(seconds):
            values = [rng.randint(0, 9) for _ in range(18)]
            if kind == "busy":
                values[1] = rng.randint(85, 100)
            rows.append((t, t + 1, values))
            t += 1
    labels = [
        span(spans[1][0], spans[3][1], "present", "human", 1.0, "present"),
        span(spans[4][0], spans[4][1], "not_present", "human", 1.0, "right-empty"),
        span(spans[5][0], spans[5][1], "not_present", "human", 1.0, "wrong-empty"),
    ]
    return rows, labels


def office_problem(start):
    rows, labels = office_rows()
    channels = tuple(range(18))
    radar = RadarSpec(
        "a",
        channels,
        dict.fromkeys(channels, tuple(range(101))),
        dict.fromkeys(channels, start),
        TIMING,
    )
    return FitProblem(
        {"a": radar},
        (ZoneSpec("room", ("a",), tuple(labels)),),
        rows[0][0],
        rows[-1][1],
        CachedDays(rows),
        {"a": Rows(rows)},
        EvidencePolicy(0, False, {}),
    )


def test_bounded_snaps_a_locked_on_start_into_the_gap_and_keeps_other_gates():
    bounded, _dropped = gaps.bounded(office_problem(0))
    radar = bounded.radars["a"]
    low = radar.domains[1][0]
    assert 10 <= low <= 25  # where the 0-9 noise's six-second maxima end
    assert radar.current[1] == low
    assert radar.domains[1][-1] == 100
    assert all(t <= 75 for t in radar.domains[1][:-1])
    assert radar.domains[0] == tuple(range(101))  # noise only: no gap, no bound
    assert radar.current[0] == 0


def test_empty_labelled_time_reading_clearly_above_the_gap_is_dropped():
    """A wrong Empty label over someone who was there is obvious where the room has a gap:
    that time is not empty evidence. Right Empty labels and Present labels are kept."""
    problem = office_problem(0)
    rows, labels = office_rows()
    bounded, dropped = gaps.bounded(problem)
    kept = {s.episode_id: s for s in bounded.zones[0].truth}
    by_id = {s.episode_id: s for s in labels}
    assert "wrong-empty" not in kept
    wrong = by_id["wrong-empty"]
    assert [tuple(t) for t in dropped["room"]] == [(wrong.start, wrong.end)]
    for episode in ("present", "right-empty"):
        assert (kept[episode].start, kept[episode].end) == (
            by_id[episode].start,
            by_id[episode].end,
        )


def test_presence_inside_an_empty_label_drops_only_that_time():
    problem = office_problem(0)
    rows, labels = office_rows()
    # One Empty label over the right-empty and wrong-empty segments together.
    merged = span(labels[1].start, labels[2].end, "not_present", "human", 1.0, "empty")
    zone = problem.zones[0]
    problem = replace(problem, zones=(replace(zone, truth=(labels[0], merged)),))
    pieces = [s for s in gaps.bounded(problem)[0].zones[0].truth if s.episode_id == "empty"]
    assert sum(s.end - s.start for s in pieces) == pytest.approx(1200, abs=12)
    assert pieces[0].start == merged.start


def test_a_locked_on_radar_with_bad_labels_learns_the_middle_of_the_gap():
    """Regression (Office, 13 Dec): a wrong Empty label over clear presence and a step-out
    inside a Present label kept still thresholds at 0, in the empty room's noise."""
    for start in (0, 50, 95):
        found = engine_fit(office_problem(start)).thresholds["a"]
        assert 25 <= found[1] <= 75, (start, found[1])


class CountingDays(CachedDays):
    """``CachedDays`` that also offers reusable day counts, as the worker's days do."""

    def __init__(self, rows):
        super().__init__(rows)
        self.counted = 0

    def day_counts(self, rid, date, channels, count):
        self.counted += 1
        return count(self.digest(rid, date, channels).channels, channels)


def test_days_without_empty_labels_are_counted_through_the_reusable_counts():
    rows, _labels = office_rows()
    days = CountingDays(rows)
    found, digests = gaps.histograms(days, "a", (0, 1), [])
    assert days.counted == 1
    assert digests == []
    assert sum(found[1]) > 0


def test_days_with_empty_labels_are_read_whole_for_the_drop():
    rows, labels = office_rows()
    days = CountingDays(rows)
    found, digests = gaps.histograms(days, "a", (0, 1), labels)
    assert days.counted == 0
    assert len(digests) == 1
    assert found == gaps.histograms(CachedDays(rows), "a", (0, 1))[0]
