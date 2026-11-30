"""Websocket operations on the shared runtime state."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.components import websocket_api

from ..const import DOMAIN, RANGE_STATES, TRAINING_STATES
from ..worker.supervisor import Busy, Closed
from . import card_access


def _websocket_routes():
    device = {vol.Required("device_id"): str}
    state = {vol.Required("state"): vol.In(TRAINING_STATES)}
    # Labelling a range may also clear it ("unlabelled"); the live label cannot.
    range_state = {vol.Required("state"): vol.In(sorted(RANGE_STATES))}
    return [
        (
            "snapshot",
            {
                vol.Optional("room_label_tokens", default=None): vol.Any({str: str}, None),
                vol.Optional("seen_by", default=None): vol.Any([str], None),
            },
            "snapshot",
            ("room_label_tokens", "seen_by"),
            None,
            False,
        ),
        ("bermuda_devices", {}, "bermuda_devices", (), None, False),
        (
            "configure_bermuda",
            {vol.Required("settings"): dict},
            "configure_bermuda",
            ("settings",),
            "invalid_request",
            False,
        ),
        (
            "recording_days",
            {
                vol.Optional("device_id", default=None): vol.Any(str, None),
                vol.Optional("offset", default=0): vol.All(int, vol.Range(min=0)),
                vol.Optional("limit", default=50): vol.All(int, vol.Range(min=1, max=100)),
            },
            "async_recording_days",
            ("device_id", "offset", "limit"),
            "invalid_request",
            False,
        ),
        (
            "recording_rows",
            {
                **device,
                vol.Required("date"): str,
                vol.Optional("offset", default=0): vol.All(int, vol.Range(min=0)),
                vol.Optional("limit", default=100): vol.All(int, vol.Range(min=1, max=10000)),
                vol.Optional("end", default=None): vol.Any(vol.Coerce(float), None),
                vol.Optional("revision", default=None): vol.Any(int, None),
            },
            "async_recording_rows",
            ("device_id", "date", "offset", "limit", "end", "revision"),
            "invalid_request",
            False,
        ),
        (
            "recording_csv",
            {
                **device,
                vol.Required("date"): str,
                vol.Optional("end", default=None): vol.Any(vol.Coerce(float), None),
                vol.Optional("revision", default=None): vol.Any(int, None),
            },
            "async_recording_csv",
            ("device_id", "date", "end", "revision"),
            "invalid_request",
            False,
        ),
        (
            "learn_set",
            {vol.Required("set_id"): str},
            "learn_set",
            ("set_id",),
            "invalid_request",
            False,
        ),
        (
            "apply_set",
            {
                vol.Required("set_id"): str,
                vol.Required("result_id"): str,
                vol.Required("source"): vol.In(["user", "automatic"]),
            },
            "apply_set",
            ("set_id", "result_id", "source"),
            "invalid_request",
            False,
        ),
        (
            "configure_room",
            {
                vol.Optional("group_id"): str,
                vol.Required("name"): str,
                vol.Optional("area_id"): vol.Any(str, None),
                vol.Required("device_ids"): [str],
            },
            "configure_room",
            ("group_id", "name", "area_id", "device_ids"),
            "invalid_request",
            False,
        ),
        (
            "configure_room_priority",
            {vol.Required("group_id"): str, vol.Required("priority"): vol.Coerce(float)},
            "configure_room_priority",
            ("group_id", "priority"),
            "invalid_request",
            False,
        ),
        (
            "remove_room",
            {vol.Required("group_id"): str},
            "remove_room",
            ("group_id",),
            "invalid_request",
            False,
        ),
        (
            "assess_room",
            {vol.Required("group_id"): str, vol.Optional("hours", default=24): vol.Coerce(float)},
            "assess_room",
            ("group_id", "hours"),
            "invalid_request",
            False,
        ),
        (
            "compare_results",
            {**device, vol.Optional("force", default=False): bool},
            "compare_results",
            ("device_id", "force"),
            "invalid_device",
            False,
        ),
        (
            "configure_timing",
            {vol.Required("settings"): dict},
            "configure_timing",
            ("settings",),
            "invalid_request",
            False,
        ),
        (
            "configure_presence_sources",
            {**device, vol.Required("settings"): dict},
            "configure_presence_sources",
            ("device_id", "settings"),
            "invalid_request",
            False,
        ),
        (
            "configure_room_sources",
            {vol.Required("group_id"): str, vol.Required("settings"): dict},
            "configure_room_sources",
            ("group_id", "settings"),
            "invalid_request",
            False,
        ),
        (
            "set_recording",
            {**device, vol.Required("enabled"): bool},
            "set_recording",
            ("device_id", "enabled"),
            "invalid_request",
            False,
        ),
        (
            "label_several",
            {
                vol.Optional("device_ids", default=list): [str],
                vol.Optional("group_ids", default=list): [str],
                **range_state,
                vol.Required("start"): vol.Coerce(float),
                vol.Required("end"): vol.Coerce(float),
            },
            "label_several",
            ("device_ids", "group_ids", "start", "end", "state"),
            "invalid_history_range",
            False,
        ),
        (
            "save_label_template",
            {
                vol.Required("name"): str,
                vol.Optional("device_ids", default=list): [str],
                vol.Optional("group_ids", default=list): [str],
            },
            "save_label_template",
            ("name", "device_ids", "group_ids"),
            "invalid_request",
            False,
        ),
        (
            "delete_label_template",
            {vol.Required("name"): str},
            "delete_label_template",
            ("name",),
            "invalid_request",
            False,
        ),
        (
            "set_excluded",
            {**device, vol.Required("excluded"): bool},
            "set_excluded",
            ("device_id", "excluded"),
            "invalid_request",
            False,
        ),
        (
            "configure_storage",
            {vol.Required("settings"): dict},
            "configure_storage",
            ("settings",),
            "invalid_request",
            False,
        ),
        (
            "trim_storage",
            {vol.Optional("target_mib"): vol.Coerce(float)},
            "trim_storage",
            ("target_mib",),
            "invalid_request",
            False,
        ),
        (
            "set_training_state",
            {
                **device,
                **state,
                vol.Optional("timeout_seconds", default=0): vol.All(
                    vol.Coerce(int), vol.Range(min=0)
                ),
            },
            "set_training_state",
            ("device_id", "state", "timeout_seconds"),
            "invalid_device",
            True,
        ),
        ("start_learning", device, "start_learning", ("device_id",), "invalid_device", False),
        ("learn", device, "async_learn", ("device_id",), "invalid_device", False),
        (
            "apply",
            {
                **device,
                vol.Optional("slot"): vol.In(["user", "previous", "current", "automatic"]),
                vol.Optional("result_id"): str,
                vol.Optional("expected"): dict,
            },
            "apply",
            ("device_id", "slot", "result_id", "expected"),
            "invalid_device",
            False,
        ),
        (
            "configure_device_auto_apply",
            {**device, vol.Required("mode"): vol.In(["inherit", "off", "overnight", "all"])},
            "configure_device_auto_apply",
            ("device_id", "mode"),
            "invalid_request",
            False,
        ),
        (
            "configure_device_timeout_apply",
            {**device, vol.Required("mode"): vol.In(["inherit", "off", "overnight", "all"])},
            "configure_device_timeout_apply",
            ("device_id", "mode"),
            "invalid_request",
            False,
        ),
        (
            "configure_learning_schedule",
            {
                vol.Required("enabled"): bool,
                vol.Required("at"): str,
                vol.Optional("auto_apply"): bool,
                vol.Optional("auto_apply_scope"): vol.In(["overnight", "all"]),
                vol.Optional("timeout_apply"): bool,
                vol.Optional("timeout_apply_scope"): vol.In(["overnight", "all"]),
                vol.Optional("timeout_keep"): vol.All(int, vol.Range(min=50, max=100)),
            },
            "configure_learning_schedule",
            (
                "enabled",
                "at",
                "auto_apply",
                "auto_apply_scope",
                "timeout_apply",
                "timeout_apply_scope",
                "timeout_keep",
            ),
            "invalid_request",
            False,
        ),
        (
            "configure_automatic_weight",
            {vol.Required("weight"): vol.Coerce(float)},
            "configure_automatic_weight",
            ("weight",),
            "invalid_request",
            False,
        ),
        (
            "export",
            {vol.Optional("device_id"): str},
            "async_export_data",
            ("device_id",),
            None,
            False,
        ),
        ("export_file", device, "async_export_file", ("device_id",), None, False),
        ("clear", device, "clear_samples", ("device_id",), None, True),
        (
            "label_history",
            {
                **device,
                **range_state,
                vol.Required("start"): vol.Coerce(float),
                vol.Required("end"): vol.Coerce(float),
            },
            "label_history_range",
            ("device_id", "start", "end", "state"),
            "invalid_history_range",
            False,
        ),
        (
            "edit_history_label",
            {
                **device,
                vol.Required("label_start"): vol.Coerce(float),
                vol.Required("label_end"): vol.Coerce(float),
                vol.Required("start"): vol.Coerce(float),
                vol.Required("end"): vol.Coerce(float),
                **range_state,
                vol.Required("revision"): vol.Coerce(int),
            },
            "edit_history_label",
            ("device_id", "label_start", "label_end", "start", "end", "state", "revision"),
            "invalid_history_range",
            False,
        ),
        (
            "label_room_range",
            {
                vol.Required("group_id"): str,
                **range_state,
                vol.Required("start"): vol.Coerce(float),
                vol.Required("end"): vol.Coerce(float),
            },
            "label_room_range",
            ("group_id", "start", "end", "state"),
            "invalid_request",
            False,
        ),
        (
            "edit_room_label",
            {
                vol.Required("group_id"): str,
                vol.Required("label_start"): vol.Coerce(float),
                vol.Required("label_end"): vol.Coerce(float),
                vol.Required("start"): vol.Coerce(float),
                vol.Required("end"): vol.Coerce(float),
                **range_state,
                vol.Required("revision"): vol.Coerce(int),
            },
            "edit_room_label",
            ("group_id", "label_start", "label_end", "start", "end", "state", "revision"),
            "invalid_request",
            False,
        ),
        # For room pages outside the panel (such as Overview Extras'): rooms/quick_labels.py.
        # Who may call these two is an option (runtime/card_access.py); the rest are admin-only.
        ("quick_label_areas", {}, "quick_label_areas", (), "invalid_request", False),
        (
            "quick_label_area",
            {
                vol.Required("area_id"): str,
                vol.Required("state"): vol.In(["present", "not_present", "cancel"]),
                vol.Optional("seconds", default=300): vol.Coerce(int),
            },
            "quick_label_area",
            ("area_id", "state", "seconds"),
            "invalid_request",
            False,
        ),
        (
            "room_estimate_feedback",
            {vol.Required("group_id"): str, vol.Required("correct"): bool},
            "room_estimate_feedback",
            ("group_id", "correct"),
            "invalid_request",
            False,
        ),
        (
            "auto_feedback",
            {**device, vol.Required("correct"): bool},
            "record_auto_feedback",
            ("device_id", "correct"),
            "invalid_device",
            False,
        ),
        (
            "refresh_references",
            {vol.Optional("device_id"): vol.Any(str, None)},
            "refresh_references",
            ("device_id",),
            "invalid_request",
            False,
        ),
        (
            "room_series",
            {
                vol.Required("device_ids"): [str],
                vol.Required("keys"): [str],
                vol.Optional("hours", default=24): vol.Coerce(float),
                vol.Optional("max_points", default=400): vol.Coerce(int),
                vol.Optional("end"): vol.Coerce(float),
            },
            "async_room_series",
            ("device_ids", "keys", "hours", "max_points", "end"),
            "invalid_request",
            False,
        ),
        (
            "history_series_multi",
            {
                **device,
                vol.Required("keys"): [str],
                vol.Optional("hours", default=6): vol.Coerce(float),
                vol.Optional("max_points", default=400): vol.Coerce(int),
                vol.Optional("end"): vol.Coerce(float),
                vol.Optional("summary"): bool,
            },
            "async_history_series",
            ("device_id", "keys", "hours", "max_points", "end", "summary"),
            "invalid_request",
            False,
        ),
        (
            "set_gate_threshold",
            {**device, vol.Required("key"): str, vol.Required("value"): vol.Coerce(float)},
            "set_gate_threshold",
            ("device_id", "key", "value"),
            "invalid_request",
            False,
        ),
    ]


async def _websocket_result(runtime, method, fields, message):
    import inspect

    values = [message.get(field) for field in fields]
    if method == "set_training_state":
        values[-1] = values[-1] or None
    result = getattr(runtime, method)(*values)
    return await result if inspect.isawaitable(result) else result


def _websocket_error(connection, message_id, error, error_code):
    if isinstance(error, Busy):
        error_code, detail = "busy", "Tuner is busy; please retry shortly"
    elif isinstance(error, Closed):
        error_code, detail = "unavailable", "Tuner workers are unavailable"
    elif error_code is None:
        raise error
    else:
        detail = str(error)
    connection.send_error(message_id, error_code, detail)


def _websocket_handler(route):
    name, schema, method, fields, error_code, acknowledge = route

    async def handle(hass, connection, message):
        if name in card_access.COMMANDS and not card_access.allowed(hass, connection.user):
            connection.send_error(message["id"], "unauthorized", "Not allowed to label rooms")
            return
        runtime = hass.data.get(DOMAIN)
        if runtime is None:
            connection.send_error(message["id"], "not_loaded", "LD2410 Tuner is not loaded")
            return
        try:
            result = await _websocket_result(runtime, method, fields, message)
        except (Busy, Closed, ValueError) as error:
            _websocket_error(connection, message["id"], error, error_code)
            return
        connection.send_result(message["id"], {"ok": True} if acknowledge else result)

    response = websocket_api.async_response(handle)
    command = websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/{name}", **schema})(
        response
    )
    if name in card_access.COMMANDS:
        return command
    return websocket_api.require_admin(command)


def _register_websocket_commands(hass):
    for route in _websocket_routes():
        websocket_api.async_register_command(hass, _websocket_handler(route))
