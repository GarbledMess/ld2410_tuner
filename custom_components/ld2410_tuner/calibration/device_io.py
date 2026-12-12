"""Paced radar writes and bounded recovery of missing configuration states.

ESPHome publishes threshold changes optimistically. Matching HA states are useful
checks, but are not a hardware acknowledgement, even after Query Params.
"""

from __future__ import annotations

import asyncio
import math
from contextlib import contextmanager

from homeassistant.helpers import entity_registry as er

from .. import entity_index
from ..const import GATE_RE
from . import thresholds

SETTLE_SECONDS = 1.0
SERVICE_TIMEOUT = 5.0
RECOVERY_ATTEMPTS = 2
READBACK_NOTE = (
    "Reported thresholds match after paced writes. ESPHome reports requested values "
    "optimistically, so this is not proof of radar persistence. Use Query Params "
    "and check the values again; see the ESPHome recovery guide."
)


@contextmanager
def device_operation(runtime, device_id):
    """Keep manual writes and Apply from interleaving on the same radar."""
    if device_id in runtime._applying:
        raise ValueError("Radar configuration update is already in progress")
    runtime._applying.add(device_id)
    try:
        yield
    finally:
        runtime._applying.discard(device_id)


def number_value(state):
    """Read a numeric HA state without inventing values for unknown entities."""
    try:
        return float(state.state) if state else float("nan")
    except (TypeError, ValueError):
        return float("nan")


def threshold_value(value):
    """HA reports "20.0"; gate thresholds are integers and index mask tables."""
    return int(value) if value.is_integer() else value


def distance_kind(entity_id):
    """Support both documented ESPHome names for the gate-limit numbers."""
    for kind in ("move", "still"):
        if entity_id.endswith((f"max_{kind}_distance_gate", f"max_{kind}_distance")):
            return kind
    return None


QUERY_SUFFIXES = ("query_params", "query_parameters")


def _orphaned(runtime, entity_id):
    """A registry entry nothing provides any more, such as a radar's old button left on the
    ESP's main device after the radar moved to its own subdevice: Home Assistant restores
    such entries as unavailable with ``restored`` set, or gives them no state at all."""
    state = runtime.hass.states.get(entity_id)
    if state is None:
        return True
    return (getattr(state, "attributes", None) or {}).get("restored") is True


def entries(runtime, device_id):
    """The registry entries of the radar ``device_id`` (entity_index: on a device with
    several radars, its own and the device's shared ones)."""
    return entity_index.read(runtime, er.async_get(runtime.hass)).by_device.get(device_id, ())


def device_entries(runtime, device_id):
    """Every registry entry of the Home Assistant device the radar ``device_id`` is on."""
    index = entity_index.read(runtime, er.async_get(runtime.hass))
    return index.devices.get(entity_index.device_of(device_id), ())


def radar_prefixes(runtime, device_id):
    """The entity-id prefixes of the radar's gate entities."""
    return {
        match.group("prefix")
        for entry in entries(runtime, device_id)
        if (match := GATE_RE.match(entry.entity_id.split(".", 1)[1]))
    }


def narrow(runtime, device_id, entity_ids, suffixes):
    """Of several candidates for one radar, the ones it provides: entries nothing provides
    are dropped, then those named after the radar are kept (``<prefix>_<suffix>``). Each
    step applies only when something is left after it."""
    found = list(entity_ids)
    if len(found) < 2:
        return found
    found = [e for e in found if not _orphaned(runtime, e)] or found
    names = {
        f"{prefix}_{suffix}" for prefix in radar_prefixes(runtime, device_id) for suffix in suffixes
    }
    return [e for e in found if e.split(".", 1)[1] in names] or found


def query_buttons(runtime, device_id):
    """The radar's enabled Query Params buttons to press, as a tuple (empty without one).
    Where it is still unclear which is the radar's own, each is pressed: Query Params only
    reads settings."""
    matches = [
        entry.entity_id
        for entry in entries(runtime, device_id)
        if entry.domain == "button"
        and not getattr(entry, "disabled_by", None)
        and entry.entity_id.endswith(tuple(f"_{suffix}" for suffix in QUERY_SUFFIXES))
    ]
    return tuple(narrow(runtime, device_id, matches, QUERY_SUFFIXES))


async def _call(runtime, domain, service, data):
    try:
        async with asyncio.timeout(SERVICE_TIMEOUT):
            await runtime.hass.services.async_call(domain, service, data, blocking=True)
    except Exception as error:
        raise ValueError(
            f"{domain}.{service} failed; check device connectivity: {error}"
        ) from error


async def refresh_parameters(runtime, buttons):
    """Request settings without restarting the radar or altering Bluetooth."""
    for button in buttons:
        await _call(runtime, "button", "press", {"entity_id": button})
    if buttons:
        await asyncio.sleep(SETTLE_SECONDS)


def _required_numbers(runtime, device_id, keys):
    required = {}
    for key in keys:
        gate = key.split("_")[0]
        for kind in ("move", "still"):
            entity_id = runtime._find_threshold_entity(device_id, f"{gate}_{kind}")
            required[entity_id] = (0, 100)
    for entry in entries(runtime, device_id):
        if entry.domain == "number" and distance_kind(entry.entity_id):
            required[entry.entity_id] = (2, 8)
    return required


def _missing_numbers(runtime, required):
    missing = []
    for entity_id, (low, high) in required.items():
        value = number_value(runtime.hass.states.get(entity_id))
        if not math.isfinite(value) or not low <= value <= high or value != int(value):
            missing.append(entity_id)
    return missing


async def prepare_device(runtime, device_id, keys):
    """Refresh when available; refuse writes until gate pairs and limits load."""
    required = _required_numbers(runtime, device_id, keys)
    button = query_buttons(runtime, device_id)
    if not _missing_numbers(runtime, required):
        return button
    for _ in range(RECOVERY_ATTEMPTS):
        await refresh_parameters(runtime, button)
        missing = _missing_numbers(runtime, required)
        if not missing:
            return button
        if not button:
            break
    raise ValueError(
        "Radar configuration is unavailable; no thresholds were written. "
        "Add/enable the ESPHome LD2410 Query Params button and press it; "
        "if needed use the LD2410 Radar Restart button, then retry. Missing: " + ", ".join(missing)
    )


async def write_threshold(runtime, device_id, key, value, button):
    """Wait between paired-gate transactions and catch rejected/reverted states."""
    entity_id = runtime._find_threshold_entity(device_id, key)
    required = _required_numbers(runtime, device_id, [key])
    if _missing_numbers(runtime, required):
        raise ValueError("Radar configuration became unavailable; stopped before the next write")
    state = runtime.hass.states.get(entity_id)
    rounded = thresholds.rounded_entity(runtime, entity_id)
    if thresholds.reading(state, rounded) != value:
        # A rounded control takes the value it shows, not the radar's own threshold.
        control = thresholds.control_value(value, thresholds.from_state(state, rounded))
        await _call(runtime, "number", "set_value", {"entity_id": entity_id, "value": control})
        await asyncio.sleep(SETTLE_SECONDS)
        await refresh_parameters(runtime, button)
    check_reported(runtime, {key: entity_id}, {key: value})
    return {"ok": True, "entity_id": entity_id, "value": value, "verification": "reported_state"}


def check_reported(runtime, entities, expected):
    """Do not label service-call success as a matching configuration."""
    registry = er.async_get(runtime.hass)
    for key, value in expected.items():
        rounded = thresholds.rounded_entity(runtime, entities[key], registry)
        actual = thresholds.reading(runtime.hass.states.get(entities[key]), rounded)
        if actual != value:
            raise ValueError(
                f"{key}: requested {value}, device reports {actual:g}; stopped. Query Params and retry"
            )
