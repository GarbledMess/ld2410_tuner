"""Who may label rooms from room pages outside the panel (``rooms/quick_labels.py``).

Every other command is admin-only. These two follow the integration's options: admins
only (the default), everyone, or admins plus chosen users. Changing them takes effect on
the next call, without reloading the integration.
"""

from __future__ import annotations

from ..const import DOMAIN

MODE = "card_labels_access"
USERS = "card_labels_users"
ADMINS, EVERYONE, SELECTED = "admins", "everyone", "selected"
MODES = (ADMINS, EVERYONE, SELECTED)
OPTIONS = (MODE, USERS)
COMMANDS = frozenset({"quick_label_areas", "quick_label_area"})


def _options(hass):
    entries = hass.config_entries.async_entries(DOMAIN)
    return dict(entries[0].options) if entries else {}


def allowed(hass, user) -> bool:
    """Whether ``user`` may list and label rooms from room pages."""
    if user is None:
        return False
    if user.is_admin:
        return True
    options = _options(hass)
    mode = options.get(MODE, ADMINS)
    if mode == EVERYONE:
        return True
    return mode == SELECTED and user.id in options.get(USERS, [])


async def user_choices(hass) -> list[dict[str, str]]:
    """People who can log in and aren't admins: those an admin can let label rooms."""
    users = await hass.auth.async_get_users()
    people = [
        user for user in users if user.is_active and not user.system_generated and not user.is_admin
    ]
    return [
        {"value": user.id, "label": user.name or user.id}
        for user in sorted(people, key=lambda user: (user.name or "").lower())
    ]
