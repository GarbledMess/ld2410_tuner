"""Quick room labels from now, as Overview Extras' room cards set them."""

import unittest
from unittest.mock import patch

import test_rooms as rooms_harness
import test_tuner as harness
from tuner_under_test.rooms import groups, quick_labels, room_labels


class QuickLabelTests(unittest.IsolatedAsyncioTestCase):
    setUp = harness.RuntimeTests.setUp
    asyncTearDown = harness.RuntimeTests.asyncTearDown
    office = rooms_harness.GroupTests.office

    def at(self, now):
        clock = patch.object(quick_labels.time, "time", return_value=now)
        clock.start()
        self.addCleanup(clock.stop)

    def spans(self):
        return [
            (x["start"], x["end"], x["state"])
            for x in room_labels.room_labels_for(self.runtime, "area:office")
        ]

    def test_lists_only_areas_with_recording_radars(self):
        self.office()
        listed = quick_labels.areas(self.runtime)
        self.assertEqual(listed["version"], 1)
        self.assertEqual(list(listed["areas"]), ["office"])
        office = listed["areas"]["office"]
        self.assertEqual(
            (office["group_id"], office["radars"], office["active"]), ("area:office", 2, None)
        )

    def test_zones_are_not_listed_as_areas(self):
        self.office()
        groups.configure(self.runtime, None, "Desk", "office", ["a"])
        self.assertEqual(list(quick_labels.areas(self.runtime)["areas"]), ["office"])

    def test_labels_room_from_now(self):
        self.office()
        self.at(1000.0)
        result = quick_labels.label_area(self.runtime, "office", "present", 300)
        self.assertEqual(result["group_id"], "area:office")
        self.assertEqual(result["active"]["remaining"], 300)
        self.assertEqual(self.spans(), [(1000.0, 1300.0, "present")])
        self.assertEqual(self.runtime.data["room_label_revision"]["area:office"], 1)

    def test_active_label_is_listed_until_it_ends(self):
        self.office()
        self.at(1000.0)
        quick_labels.label_area(self.runtime, "office", "not_present", 60)
        with patch.object(quick_labels.time, "time", return_value=1030.0):
            active = quick_labels.areas(self.runtime)["areas"]["office"]["active"]
        self.assertEqual((active["state"], active["remaining"]), ("not_present", 30.0))
        with patch.object(quick_labels.time, "time", return_value=1060.0):
            self.assertIsNone(quick_labels.areas(self.runtime)["areas"]["office"]["active"])

    def test_new_quick_label_replaces_the_rest_of_the_previous_one(self):
        self.office()
        self.at(1000.0)
        quick_labels.label_area(self.runtime, "office", "present", 900)
        with patch.object(quick_labels.time, "time", return_value=1060.0):
            quick_labels.label_area(self.runtime, "office", "not_present", 60)
        self.assertEqual(
            self.spans(), [(1000.0, 1060.0, "present"), (1060.0, 1120.0, "not_present")]
        )

    def test_cancel_ends_the_quick_label_now(self):
        self.office()
        self.at(1000.0)
        quick_labels.label_area(self.runtime, "office", "present", 600)
        with patch.object(quick_labels.time, "time", return_value=1100.0):
            result = quick_labels.label_area(self.runtime, "office", "cancel", 0)
        self.assertIsNone(result["active"])
        self.assertEqual(self.spans(), [(1000.0, 1100.0, "present")])
        self.assertNotIn("area:office", self.runtime.data["quick_labels"])

    def test_cancel_without_a_running_label_changes_no_labels(self):
        self.office()
        room_labels.label_room_range(self.runtime, "area:office", 10, 5000, "present")
        self.at(1000.0)
        quick_labels.label_area(self.runtime, "office", "cancel", 0)
        self.assertEqual(self.spans(), [(10, 5000, "present")])
        self.assertEqual(self.runtime.data["room_label_revision"]["area:office"], 1)

    def test_replacing_never_touches_labels_of_another_state(self):
        self.office()
        room_labels.label_room_range(self.runtime, "area:office", 1200, 1300, "unknown")
        self.at(1000.0)
        quick_labels.label_area(self.runtime, "office", "present", 600)
        with patch.object(quick_labels.time, "time", return_value=1100.0):
            quick_labels.label_area(self.runtime, "office", "cancel", 0)
        # The quick label overwrote 1200-1300 when it was set; cancelling only drops its own tail.
        self.assertEqual(self.spans(), [(1000.0, 1100.0, "present")])

    def test_sensor_labels_are_kept(self):
        self.office()
        self.runtime.data["room_labels"] = {
            "area:office": [{"start": 0, "end": 5000, "state": "present", "source": "sensor"}]
        }
        self.at(1000.0)
        quick_labels.label_area(self.runtime, "office", "not_present", 60)
        sources = sorted(
            (x["source"], x["state"])
            for x in room_labels.room_labels_for(self.runtime, "area:office")
        )
        self.assertEqual(sources, [("manual", "not_present"), ("sensor", "present")])

    def test_rejects_unknown_rooms_states_and_durations(self):
        self.office()
        with self.assertRaisesRegex(ValueError, "No recording LD2410 radar"):
            quick_labels.label_area(self.runtime, "kitchen", "present", 60)
        for state, seconds in (("unknown", 60), ("present", 5), ("present", 5 * 3600)):
            with self.subTest(state=state, seconds=seconds), self.assertRaises(ValueError):
                quick_labels.label_area(self.runtime, "office", state, seconds)
        self.assertNotIn("room_labels", self.runtime.data)

    async def test_websocket_dispatch_through_coordinator(self):
        self.office()
        listed = await harness.ws._websocket_result(self.runtime, "quick_label_areas", (), {})
        self.assertIn("office", listed["areas"])
        result = await harness.ws._websocket_result(
            self.runtime,
            "quick_label_area",
            ("area_id", "state", "seconds"),
            {"area_id": "office", "state": "present", "seconds": 60},
        )
        self.assertEqual(result["active"]["state"], "present")

    def test_routes_are_registered(self):
        names = {route[0] for route in harness.ws._websocket_routes()}
        self.assertLessEqual({"quick_label_areas", "quick_label_area"}, names)
