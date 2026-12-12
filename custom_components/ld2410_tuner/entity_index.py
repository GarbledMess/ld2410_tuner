"""The entity registry, read once for the questions a poll asks of it.

A radar is the set of gate energy sensors sharing one entity-id prefix (``<prefix>_g<n>_
<move|still>_energy``) on one Home Assistant device. Most devices carry one radar, which
keeps the device's id. A device carrying several (an ESP with any number of radars on its
main device) is split: each radar gets the id ``<device id>#<prefix>`` and the device's
other entities go to the radar whose prefix their entity id starts with (the longest such
prefix), or to every radar on the device when none does (an ESP-wide Bluetooth switch).
"""

from __future__ import annotations

import os
from typing import NamedTuple

from .const import GATE_RE

COMBINED_SUFFIX = "gate_energies"
SEPARATOR = "#"


class Entities(NamedTuple):
    """What the entity registry held when it was read."""

    registry: object
    size: int
    by_device: dict  # radar id -> its entities, in registry order.
    # radar id -> {"entities": {energy entity id: {"gate", "kind"}}, "combined": the
    # radar's Gate Energies sensor (runtime/gate_report.py) or None}.
    radars: dict
    timing: dict  # radar id -> its timing entities by field (calibration/timing_config.py).
    ranges: dict  # radar id -> its range settings by kind (gate_range.py).
    owner: dict  # entity id -> the one radar id it belongs to (shared entities have none).
    labels: dict  # radar id -> its name on a device with several radars ("Left"); else absent.
    devices: dict  # Home Assistant device id -> all its entities, in registry order.


def read(runtime, registry) -> Entities:
    """The registry's entities by radar and the radars among them. A poll asks the registry
    many questions about a handful of devices; the registry (thousands of entities in a busy
    home) is read once, and again when its size changes or it announces a change (``forget``,
    from ``runtime.discovery.handle_registry_update``). Home Assistant announces every registry
    change; a change of the same size that was somehow not announced stays unseen until the
    next event."""
    known = getattr(runtime, "_entity_index", None)
    if known is None or known.registry is not registry or known.size != len(registry.entities):
        known = runtime._entity_index = _scan(registry)
    return known


def device_of(radar_id) -> str:
    """The Home Assistant device a radar is on."""
    return radar_id.split(SEPARATOR, 1)[0]


def _scan(registry) -> Entities:
    devices = {}
    for entity in registry.entities.values():
        if device_id := getattr(entity, "device_id", None):
            devices.setdefault(device_id, []).append(entity)
    by_device, owner, labels = {}, {}, {}
    for device_id, entries in devices.items():
        _split(device_id, entries, by_device, owner, labels)
    radars = {}
    for radar_id, entries in by_device.items():
        if radar := _radar(radar_id, entries, owner):
            radars[radar_id] = radar
    return Entities(
        registry, len(registry.entities), by_device, radars, {}, {}, owner, labels, devices
    )


def _split(device_id, entries, by_device, owner, labels):
    """File one device's ``entries`` under its radars (see the module docstring)."""
    prefixes = sorted(
        {match.group("prefix") for entry in entries if (match := _energy_match(entry))}
    )
    if len(prefixes) < 2:
        by_device[device_id] = list(entries)
        owner.update((entry.entity_id, device_id) for entry in entries)
        return
    ids = {prefix: f"{device_id}{SEPARATOR}{prefix}" for prefix in prefixes}
    for radar_id in ids.values():
        by_device[radar_id] = []
    for entry in entries:
        prefix = _prefix_of(entry, prefixes)
        if prefix is None:
            for radar_id in ids.values():
                by_device[radar_id].append(entry)
        else:
            by_device[ids[prefix]].append(entry)
            owner[entry.entity_id] = ids[prefix]
    labels.update((ids[prefix], label) for prefix, label in _labels(prefixes).items())


def _prefix_of(entry, prefixes):
    """The longest of ``prefixes`` that ``entry``'s entity id starts with, else None."""
    object_id = entry.entity_id.split(".", 1)[1]
    found = [prefix for prefix in prefixes if object_id.startswith(f"{prefix}_")]
    return max(found, key=len) if found else None


def _labels(prefixes):
    """Each prefix's own part after the whole words all of a device's radar prefixes share:
    ``Left`` and ``Right`` for ``hall_left`` and ``hall_right``; ``2`` for ``hub_2`` beside
    ``hub``. A prefix that is all shared part (``hub``, a radar without a name prefix beside
    ones with) is named by its whole prefix."""
    shared = os.path.commonprefix(prefixes)
    if not all(prefix == shared or prefix[len(shared)] == "_" for prefix in prefixes):
        shared = shared[: shared.rfind("_") + 1]
    elif shared:
        shared += "_"
    return {
        prefix: (prefix[len(shared) :].strip("_") or prefix).replace("_", " ").title()
        for prefix in prefixes
    }


def _radar(radar_id, entries, owner):
    energies = {entry.entity_id: energy for entry in entries if (energy := _energy(entry))}
    if not energies:
        return None
    combined = [
        entry.entity_id
        for entry in entries
        if named(entry, "sensor", COMBINED_SUFFIX) and owner.get(entry.entity_id) == radar_id
    ]
    return {"entities": energies, "combined": combined[0] if len(combined) == 1 else None}


def named(entry, domain, suffix) -> bool:
    """Whether a registry ``entry`` is an enabled ``domain`` entity whose id or original name
    ends with ``suffix``, as the ESPHome package names it."""
    if entry.domain != domain or getattr(entry, "disabled_by", None):
        return False
    name = str(getattr(entry, "original_name", "") or "").lower().replace(" ", "_")
    return entry.entity_id.endswith(suffix) or name.endswith(suffix)


def _energy_match(entity):
    match = entity.domain == "sensor" and GATE_RE.match(entity.entity_id.split(".", 1)[1])
    return match if match and match.group("metric") == "energy" else None


def _energy(entity):
    """``{"gate", "kind"}`` of a radar's gate energy sensor, None for any other entity."""
    match = _energy_match(entity)
    return {"gate": int(match.group("gate")), "kind": match.group("kind")} if match else None


def identity(runtime, radar_id):
    """A radar's ``(name, area_id)``. A radar alone on its device has the device's name and
    area. One of several gets the device's name followed by its own (``Hall Sensor Left``);
    its area is the one its gate energy sensors are all set to in Home Assistant, where they
    are, so radars on one ESP can cover different rooms, and otherwise the device's."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    device = dr.async_get(runtime.hass).async_get(device_of(radar_id))
    name = (device.name_by_user or device.name or radar_id) if device else radar_id
    area_id = device.area_id if device else None
    index = read(runtime, er.async_get(runtime.hass))
    label = index.labels.get(radar_id)
    if label is None:
        return name, area_id
    areas = {
        getattr(entry, "area_id", None)
        for entry in index.by_device.get(radar_id, ())
        if _energy(entry) and index.owner.get(entry.entity_id) == radar_id
    }
    if len(areas) == 1 and None not in areas:
        area_id = next(iter(areas))
    return f"{name} {label}", area_id


def forget(runtime) -> None:
    """The registry changed: read it again when it is next asked."""
    runtime._entity_index = None
