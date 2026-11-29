from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import DOMAIN
from .history import location
from .runtime import card_access


class LD2410TunerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="LD2410 Tuner", data={})
        return self.async_show_form(step_id="user")

    @staticmethod
    @callback
    def async_get_options_flow(_config_entry):
        return LD2410TunerOptionsFlow()


class LD2410TunerOptionsFlow(config_entries.OptionsFlow):
    """Where recorded history is stored (saving reloads the integration, which moves it), and
    who may label rooms from room cards (applies at once, without a reload)."""

    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=["location", "card_labels"])

    def _save(self, changes):
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    async def async_step_location(self, user_input=None):
        options = self.config_entry.options
        errors = {}
        if user_input is not None:
            try:
                chosen = await self.hass.async_add_executor_job(
                    location.check, self.hass, user_input.get(location.OPTION, "")
                )
            except location.LocationError as error:
                errors[location.OPTION] = error.reason
            else:
                return self._save(
                    {
                        location.OPTION: chosen,
                        location.MOVE_OPTION: bool(user_input.get(location.MOVE_OPTION, True)),
                    }
                )
        schema = vol.Schema(
            {
                vol.Optional(
                    location.OPTION,
                    description={"suggested_value": options.get(location.OPTION, "")},
                ): str,
                vol.Optional(
                    location.MOVE_OPTION, default=options.get(location.MOVE_OPTION, True)
                ): bool,
            }
        )
        return self.async_show_form(step_id="location", data_schema=schema, errors=errors)

    async def async_step_card_labels(self, user_input=None):
        if user_input is not None:
            return self._save(
                {
                    card_access.MODE: user_input[card_access.MODE],
                    card_access.USERS: list(user_input.get(card_access.USERS, [])),
                }
            )
        options = self.config_entry.options
        people = await card_access.user_choices(self.hass)
        known = {person["value"] for person in people}
        schema = vol.Schema(
            {
                vol.Required(
                    card_access.MODE, default=options.get(card_access.MODE, card_access.ADMINS)
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=list(card_access.MODES),
                        mode=selector.SelectSelectorMode.LIST,
                        translation_key=card_access.MODE,
                    )
                ),
                vol.Optional(
                    card_access.USERS,
                    default=[x for x in options.get(card_access.USERS, []) if x in known],
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=people, multiple=True, mode=selector.SelectSelectorMode.LIST
                    )
                ),
            }
        )
        return self.async_show_form(step_id="card_labels", data_schema=schema)
