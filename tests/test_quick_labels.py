"""Quick room labels around now, as Overview Extras' room pages set them."""

import asyncio
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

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
        self.assertEqual((listed["version"], listed["past"]), (2, True))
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

    def test_negative_seconds_label_the_past(self):
        self.office()
        self.at(1000.0)
        result = quick_labels.label_area(self.runtime, "office", "not_present", -300)
        self.assertEqual(
            result["labelled"], {"state": "not_present", "start": 700.0, "end": 1000.0}
        )
        self.assertIsNone(result["active"])
        self.assertEqual(self.spans(), [(700.0, 1000.0, "not_present")])
        self.assertNotIn("area:office", self.runtime.data.get("quick_labels", {}))

    def test_past_label_leaves_the_running_label_running(self):
        self.office()
        self.at(1000.0)
        quick_labels.label_area(self.runtime, "office", "present", 600)
        with patch.object(quick_labels.time, "time", return_value=1100.0):
            result = quick_labels.label_area(self.runtime, "office", "not_present", -120)
        self.assertEqual(result["active"]["state"], "present")
        self.assertEqual(
            self.spans(),
            [(980.0, 1100.0, "not_present"), (1100.0, 1600.0, "present")],
        )

    def test_past_durations_are_bounded_too(self):
        self.office()
        for seconds in (-5, -5 * 3600):
            with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                quick_labels.label_area(self.runtime, "office", "present", seconds)


card_access = sys.modules["tuner_under_test.runtime.card_access"]
integration = sys.modules["tuner_under_test"]


def fake_hass(options=None, runtime=None):
    entry = types.SimpleNamespace(options=options or {}, entry_id="entry")
    entries = types.SimpleNamespace(async_entries=lambda domain: [entry], async_reload=AsyncMock())
    data = {"ld2410_tuner": runtime} if runtime is not None else {}
    return types.SimpleNamespace(config_entries=entries, data=data), entry


def user(is_admin=False, user_id="u1"):
    return types.SimpleNamespace(is_admin=is_admin, id=user_id)


class CardAccessTests(unittest.TestCase):
    def test_admins_only_by_default(self):
        hass, _ = fake_hass()
        self.assertTrue(card_access.allowed(hass, user(is_admin=True)))
        self.assertFalse(card_access.allowed(hass, user()))
        self.assertFalse(card_access.allowed(hass, None))

    def test_everyone(self):
        hass, _ = fake_hass({card_access.MODE: "everyone"})
        self.assertTrue(card_access.allowed(hass, user()))

    def test_admins_and_selected_users(self):
        hass, _ = fake_hass({card_access.MODE: "selected", card_access.USERS: ["u1"]})
        self.assertTrue(card_access.allowed(hass, user(user_id="u1")))
        self.assertFalse(card_access.allowed(hass, user(user_id="u2")))
        self.assertTrue(card_access.allowed(hass, user(is_admin=True, user_id="u2")))

    def test_chosen_users_only_count_in_selected_mode(self):
        hass, _ = fake_hass({card_access.MODE: "admins", card_access.USERS: ["u1"]})
        self.assertFalse(card_access.allowed(hass, user(user_id="u1")))

    def test_user_choices_leave_out_admins_system_and_inactive_users(self):
        people = [
            types.SimpleNamespace(
                id="b", name="Bea", is_active=True, system_generated=False, is_admin=False
            ),
            types.SimpleNamespace(
                id="a", name="al", is_active=True, system_generated=False, is_admin=False
            ),
            types.SimpleNamespace(
                id="x", name="Admin", is_active=True, system_generated=False, is_admin=True
            ),
            types.SimpleNamespace(
                id="s", name="Supervisor", is_active=True, system_generated=True, is_admin=False
            ),
            types.SimpleNamespace(
                id="o", name="Old", is_active=False, system_generated=False, is_admin=False
            ),
        ]
        hass = types.SimpleNamespace(
            auth=types.SimpleNamespace(async_get_users=AsyncMock(return_value=people))
        )
        choices = asyncio.run(card_access.user_choices(hass))
        self.assertEqual(choices, [{"value": "a", "label": "al"}, {"value": "b", "label": "Bea"}])


class CardAccessWebsocketTests(unittest.IsolatedAsyncioTestCase):
    def handler(self, name):
        route = next(route for route in harness.ws._websocket_routes() if route[0] == name)
        return harness.ws._websocket_handler(route)

    def connection(self, who):
        return types.SimpleNamespace(
            user=who,
            send_error=unittest.mock.Mock(),
            send_result=unittest.mock.Mock(),
        )

    def test_only_the_card_commands_skip_the_admin_check(self):
        self.assertFalse(getattr(self.handler("quick_label_areas"), "admin_only", False))
        self.assertFalse(getattr(self.handler("quick_label_area"), "admin_only", False))
        self.assertTrue(self.handler("label_room_range").admin_only)

    async def test_refused_user_gets_unauthorized(self):
        runtime = types.SimpleNamespace(quick_label_areas=lambda: {"areas": {}})
        hass, _ = fake_hass(runtime=runtime)
        connection = self.connection(user())
        await self.handler("quick_label_areas")(hass, connection, {"id": 7})
        connection.send_error.assert_called_once_with(
            7, "unauthorized", "Not allowed to label rooms"
        )
        connection.send_result.assert_not_called()

    async def test_allowed_user_gets_the_result(self):
        runtime = types.SimpleNamespace(quick_label_areas=lambda: {"areas": {}})
        hass, _ = fake_hass({card_access.MODE: "everyone"}, runtime=runtime)
        connection = self.connection(user())
        await self.handler("quick_label_areas")(hass, connection, {"id": 8})
        connection.send_result.assert_called_once_with(8, {"areas": {}})


class OptionsReloadTests(unittest.IsolatedAsyncioTestCase):
    async def test_access_changes_apply_without_a_reload(self):
        hass, entry = fake_hass({"history_location": "/media/usb"})
        hass.data[integration._LOADED_OPTIONS] = integration._reload_options(dict(entry.options))
        entry.options = {**entry.options, card_access.MODE: "everyone", card_access.USERS: ["u1"]}
        await integration._options_updated(hass, entry)
        hass.config_entries.async_reload.assert_not_called()

    async def test_other_changes_still_reload(self):
        hass, entry = fake_hass({"history_location": "/media/usb"})
        hass.data[integration._LOADED_OPTIONS] = integration._reload_options(dict(entry.options))
        entry.options = {"history_location": "/share/nas"}
        await integration._options_updated(hass, entry)
        hass.config_entries.async_reload.assert_awaited_once_with("entry")
