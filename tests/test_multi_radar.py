"""Any number of radars on one Home Assistant device are separate radars.

An ESP can put several LD2410s on its main device; each radar's entities then share the
device and differ only in their entity-id prefix. Nothing here assumes how many radars there
are or what they are called: each case builds its radars from a list of prefixes.
"""

import types
import unittest
from unittest.mock import patch

import test_tuner as harness
from homeassistant.helpers import device_registry as dr
from tuner_under_test import entity_index
from tuner_under_test.calibration import device_io, recovery
from tuner_under_test.calibration.timing_config import read_timing

DEVICE = "esp"
# Layouts an ESP might use, from two radars to four, including one radar left without a
# name prefix (its entities carry only the device's) beside radars that have one.
LAYOUTS = {
    "two named": ["hall_sensor_left", "hall_sensor_right"],
    "three named": ["landing_north", "landing_east", "landing_south"],
    "four, one without a name prefix": ["hub", "hub_2", "hub_3", "hub_two_b"],
}


def radar_id(prefix):
    return f"{DEVICE}{entity_index.SEPARATOR}{prefix}"


class MultiRadarTests(unittest.IsolatedAsyncioTestCase):
    setUp = harness.RuntimeTests.setUp
    asyncTearDown = harness.RuntimeTests.asyncTearDown

    def entity(self, entity_id, state="0", device_id=DEVICE, **extra):
        self.registry.entities[entity_id] = types.SimpleNamespace(
            entity_id=entity_id, device_id=device_id, domain=entity_id.split(".")[0], **extra
        )
        self.states[entity_id] = types.SimpleNamespace(state=state, attributes={})
        entity_index.forget(self.runtime)  # The registry announces every change it makes.
        return entity_id

    def build(self, prefixes, device_id=DEVICE):
        """Each radar a full package's worth of entities, with values unique to it."""
        for index, prefix in enumerate(prefixes):
            for gate in range(9):
                for kind in ("move", "still"):
                    self.entity(f"sensor.{prefix}_g{gate}_{kind}_energy", "5", device_id)
                    self.entity(
                        f"number.{prefix}_g{gate}_{kind}_threshold", str(20 + index), device_id
                    )
            self.entity(f"number.{prefix}_max_move_distance_gate", str(8 - index), device_id)
            self.entity(f"number.{prefix}_max_still_distance_gate", str(8 - index), device_id)
            self.entity(
                f"number.{prefix}_timeout", str(index + 1), device_id, original_name="Timeout"
            )
            self.entity(f"button.{prefix}_query_params", "unknown", device_id)
            self.entity(f"button.{prefix}_radar_restart", "unknown", device_id)
            self.entity(f"switch.{prefix}_engineering_mode", "on", device_id)
            self.entity(f"sensor.{prefix}_gate_energies", "unknown", device_id)
        # Entities of the ESP itself, named after neither radar.
        self.entity("switch.board_bluetooth", "on", device_id)
        self.entity("sensor.board_uptime", "100", device_id)

    def index(self):
        return entity_index.read(self.runtime, self.registry)

    def test_each_layout_splits_into_one_radar_per_prefix(self):
        for layout, prefixes in LAYOUTS.items():
            with self.subTest(layout):
                self.registry.entities.clear()
                self.build(prefixes)
                index = self.index()
                assert set(index.radars) == {radar_id(prefix) for prefix in prefixes}
                for prefix in prefixes:
                    radar = index.radars[radar_id(prefix)]
                    assert len(radar["entities"]) == 18
                    assert {
                        name.split(".")[1].rsplit("_g", 1)[0] for name in radar["entities"]
                    } == {prefix}
                    assert radar["combined"] == f"sensor.{prefix}_gate_energies"
                    own = {entry.entity_id for entry in index.by_device[radar_id(prefix)]}
                    assert f"button.{prefix}_query_params" in own
                    assert "switch.board_bluetooth" in own  # The ESP's own: every radar's.
                    others = set(prefixes) - {prefix}
                    assert not any(f"button.{other}_query_params" in own for other in others)

    def test_a_radar_alone_on_its_device_keeps_the_device_id(self):
        self.build(["solo"], device_id="single")
        index = self.index()
        assert set(index.radars) == {"single"}
        assert index.labels == {}
        assert entity_index.device_of("single") == "single"

    def test_names_come_from_what_each_prefix_adds(self):
        for layout, prefixes in LAYOUTS.items():
            with self.subTest(layout):
                self.registry.entities.clear()
                self.build(prefixes)
                labels = [self.index().labels[radar_id(prefix)] for prefix in prefixes]
                assert len(set(labels)) == len(prefixes)
        self.registry.entities.clear()
        self.build(LAYOUTS["two named"])
        assert [self.index().labels[radar_id(p)] for p in LAYOUTS["two named"]] == ["Left", "Right"]

    async def test_every_radar_reads_and_writes_only_its_own_settings(self):
        prefixes = LAYOUTS["four, one without a name prefix"]
        self.build(prefixes)
        self.runtime.refresh_devices(self.registry)
        for index, prefix in enumerate(prefixes):
            rid = radar_id(prefix)
            assert len(self.runtime.data["devices"][rid]["entities"]) == 18
            entities, values = self.runtime._threshold_configuration(rid)
            assert all(entity.startswith(f"number.{prefix}_g") for entity in entities.values())
            assert set(values.values()) == {20 + index}
            assert read_timing(self.runtime, rid)["timeout"] == index + 1
            assert device_io.query_buttons(self.runtime, rid) == (f"button.{prefix}_query_params",)
            assert recovery.capability(self.runtime, rid, "button", ("radar_restart",)) == (
                f"button.{prefix}_radar_restart"
            )
            assert recovery.capability(
                self.runtime, rid, "switch", ("bluetooth",), device_wide=True
            ) == ("switch.board_bluetooth")
        self.hass.services.async_call.reset_mock()
        await self.runtime.set_gate_threshold(radar_id("hub_3"), "g0_still", 55)
        written = [
            call.args[2]["entity_id"]
            for call in self.hass.services.async_call.await_args_list
            if call.args[0] == "number"
        ]
        assert written == ["number.hub_3_g0_still_threshold"]

    def test_esp_controls_named_after_an_unprefixed_radar_serve_every_radar(self):
        # A radar without a name prefix shares its prefix with the ESP's own entities.
        prefixes = LAYOUTS["four, one without a name prefix"]
        self.build(prefixes)
        self.registry.entities.pop("switch.board_bluetooth")
        self.entity("switch.hub_bluetooth", "on")
        self.registry.entities.pop("button.hub_3_radar_restart")
        entity_index.forget(self.runtime)
        for prefix in prefixes:
            assert recovery.capability(
                self.runtime, radar_id(prefix), "switch", ("bluetooth",), device_wide=True
            ) == ("switch.hub_bluetooth")
        # A radar's own control never comes from another radar.
        assert (
            recovery.capability(self.runtime, radar_id("hub_3"), "button", ("radar_restart",))
            is None
        )

    def test_live_readings_reach_the_radar_they_came_from(self):
        prefixes = LAYOUTS["three named"]
        self.build(prefixes)
        self.runtime.refresh_devices(self.registry)
        changes = []
        with patch("tuner_under_test.runtime.discovery.ingest.change") as change:
            change.side_effect = lambda runtime, rid, frame, at: changes.append((rid, frame))
            for index, prefix in enumerate(prefixes):
                new_state = types.SimpleNamespace(
                    state=str(40 + index), last_updated=types.SimpleNamespace(timestamp=lambda: 1.0)
                )
                self.runtime.handle_state_change(
                    types.SimpleNamespace(
                        data={
                            "entity_id": f"sensor.{prefix}_g3_move_energy",
                            "new_state": new_state,
                        }
                    )
                )
        assert changes == [
            (radar_id(prefix), {"g3_move": 40.0 + index}) for index, prefix in enumerate(prefixes)
        ]
        for index, prefix in enumerate(prefixes):
            assert self.runtime._live[radar_id(prefix)]["g3_move"] == 40 + index

    def test_identity_names_each_radar_and_honours_entity_areas(self):
        self.build(LAYOUTS["two named"])
        left, right = (radar_id(prefix) for prefix in LAYOUTS["two named"])
        for name in self.index().radars[right]["entities"]:
            self.registry.entities[name].area_id = "landing"
        entity_index.forget(self.runtime)
        device = types.SimpleNamespace(name_by_user="Hall Sensor", name="esp", area_id="hall")
        with patch.object(
            dr, "async_get", return_value=types.SimpleNamespace(async_get=lambda key: device)
        ):
            assert entity_index.identity(self.runtime, left) == ("Hall Sensor Left", "hall")
            assert entity_index.identity(self.runtime, right) == ("Hall Sensor Right", "landing")

    def test_radars_split_from_a_merged_device_keep_its_labels_and_settings(self):
        labels = [{"start": 1.0, "end": 2.0, "state": "present", "source": "manual"}]
        self.runtime.data["devices"][DEVICE] = {
            "recording_enabled": True,
            "history_labels": labels,
            "entities": {"sensor.old": {}},
        }
        prefixes = LAYOUTS["three named"]
        self.build(prefixes)
        self.runtime.refresh_devices(self.registry)
        devices = self.runtime.data["devices"]
        assert devices[DEVICE]["entities"] == {}  # The merged radar is gone.
        for prefix in prefixes:
            radar = devices[radar_id(prefix)]
            assert radar["recording_enabled"] is True
            assert radar["history_labels"] == labels
            assert radar["history_labels"] is not labels  # Each radar edits its own copy.


if __name__ == "__main__":
    unittest.main()
