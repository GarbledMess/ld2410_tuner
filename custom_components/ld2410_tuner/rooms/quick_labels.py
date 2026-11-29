"""Short room labels around now, for room pages outside the panel (such as Overview Extras').

A card asks which Home Assistant areas can be labelled (``areas``) and labels one for the
next few minutes (``label_area`` with positive ``seconds``) or the last few (negative
``seconds``: ``[now + seconds, now)``, which leaves a running quick label running). The area is labelled at room level, exactly as its room
chart labels it (``room_labels.label_room_range``): its Empty is Empty for each of its
radars, its Present is credited to the radars that saw it.

Pressing again replaces what is left of the previous quick label for that room, so
"Present 15m" followed by "Empty 1m" does not turn back to Present a minute later;
``cancel`` ends it now. Only the unexpired part of the quick label is touched, never a
label from before it was set.
"""

from __future__ import annotations

import time
from typing import Any

from . import groups, room_labels

KEY = "quick_labels"
STATES = ("present", "not_present", "cancel")
MIN_SECONDS = 10
MAX_SECONDS = 4 * 3600
NO_RADARS = "No recording LD2410 radar is in this room"


def _area_groups(runtime) -> dict[str, tuple[str, dict[str, Any]]]:
    """``{area_id: (group_id, group)}``: each area's own room group, where it has one."""
    found = {}
    for group_id, group in groups.definitions(runtime)[2].items():
        if group.get("kind") == "area" and group.get("area_id"):
            found.setdefault(group["area_id"], (group_id, group))
    return found


def _active(runtime, group_id, now):
    """The quick label still running on ``group_id``, or None."""
    entry = runtime.data.get(KEY, {}).get(group_id)
    if entry and float(entry["end"]) > now:
        return entry
    return None


def _public(entry, now):
    if entry is None:
        return None
    return {
        "state": entry["state"],
        "start": entry["start"],
        "end": entry["end"],
        "remaining": max(0.0, float(entry["end"]) - now),
    }


def areas(runtime) -> dict[str, Any]:
    """Areas that can be labelled, each with its running quick label (if any)."""
    now = time.time()
    return {
        "version": 2,
        "past": True,  # Negative ``seconds`` label the past (version 2).
        "min_seconds": MIN_SECONDS,
        "max_seconds": MAX_SECONDS,
        "areas": {
            area_id: {
                "group_id": group_id,
                "name": group.get("name", area_id),
                "radars": len(group["device_ids"]),
                "active": _public(_active(runtime, group_id, now), now),
            }
            for area_id, (group_id, group) in _area_groups(runtime).items()
        },
    }


def _trim(manual, entry, now):
    """``manual`` without the unexpired part of ``entry``: only labels of its state inside
    ``[now, entry end)``, the stretch the quick label wrote."""
    end, state = float(entry["end"]), entry["state"]
    kept = []
    for label in manual:
        start, stop = float(label["start"]), float(label["end"])
        if label.get("state") != state or stop <= now or start >= end:
            kept.append(label)
            continue
        if start < now:
            kept.append({**label, "end": now})
        if stop > end:
            kept.append({**label, "start": end})
    return kept


def _validate(state, seconds):
    if state not in STATES:
        raise ValueError("Choose Present, Empty or cancel")
    if state != "cancel" and not MIN_SECONDS <= abs(seconds) <= MAX_SECONDS:
        raise ValueError(f"Choose between {MIN_SECONDS} seconds and {MAX_SECONDS // 3600} hours")


def _group_for(runtime, area_id):
    found = _area_groups(runtime).get(area_id)
    if found is None:
        raise ValueError(NO_RADARS)
    return found[0]


def _write(runtime, group_id, previous, entry, now):
    """Room labels with ``previous``'s unexpired part removed and ``entry`` written."""
    others, manual = room_labels.split_manual(runtime, group_id)
    if previous is not None:
        manual = _trim(manual, previous, now)
    if entry is not None:
        manual = room_labels.apply_range(manual, entry["start"], entry["end"], entry["state"])
    room_labels.save_manual(runtime, group_id, others, manual)


def _label_past(runtime, group_id, state, seconds, now):
    """``[now + seconds, now)`` labelled ``state``; a running quick label keeps running."""
    others, manual = room_labels.split_manual(runtime, group_id)
    room_labels.save_manual(
        runtime, group_id, others, room_labels.apply_range(manual, now + seconds, now, state)
    )
    return {
        "ok": True,
        "group_id": group_id,
        "labelled": {"state": state, "start": now + seconds, "end": now},
        "active": _public(_active(runtime, group_id, now), now),
    }


def label_area(runtime, area_id, state, seconds) -> dict[str, Any]:
    """Label ``area_id`` ``state`` from now for ``seconds`` (the last ``-seconds`` when
    negative), or end its quick label."""
    _validate(state, seconds)
    group_id = _group_for(runtime, area_id)
    now = time.time()
    if state != "cancel" and seconds < 0:
        return _label_past(runtime, group_id, state, seconds, now)
    previous = _active(runtime, group_id, now)
    store = runtime.data.setdefault(KEY, {})
    # Expired entries say nothing any more.
    for key in [key for key, item in store.items() if float(item["end"]) <= now]:
        del store[key]
    entry = None
    if state == "cancel":
        store.pop(group_id, None)
    else:
        entry = store[group_id] = {"state": state, "start": now, "end": now + seconds}
    if previous is not None or entry is not None:
        _write(runtime, group_id, previous, entry, now)
    else:
        runtime._schedule_save()
    return {"ok": True, "group_id": group_id, "active": _public(entry, now)}
