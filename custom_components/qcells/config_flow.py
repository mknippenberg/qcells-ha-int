"""Configure Qcells telemetry."""

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import mqtt
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import DEMO_UNIQUE_ID, DOMAIN, LIVE_UNIQUE_ID

DEFAULT_LIVE_PORT = 1883


class QcellsConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Create a synthetic demo or read-only gateway telemetry entry."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Select the telemetry source."""
        if user_input is not None:
            mode = user_input["mode"]
            if mode == "live":
                return await self.async_step_live()
            if not mqtt.mqtt_config_entry_enabled(self.hass):
                return self.async_show_form(
                    step_id="user",
                    data_schema=self._mode_schema(),
                    errors={"base": "mqtt_not_configured"},
                )
            await self.async_set_unique_id(DEMO_UNIQUE_ID)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="Qcells Demo", data={"mode": "demo"})
        return self.async_show_form(
            step_id="user",
            data_schema=self._mode_schema(),
        )

    async def async_step_live(self, user_input=None):
        """Configure a direct, anonymous read-only gateway connection."""
        if user_input is not None:
            await self.async_set_unique_id(LIVE_UNIQUE_ID)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title="Qcells Gateway",
                data={
                    "mode": "live",
                    CONF_HOST: user_input[CONF_HOST],
                    CONF_PORT: user_input[CONF_PORT],
                },
            )
        return self.async_show_form(
            step_id="live",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST): vol.All(
                        str,
                        vol.Length(min=1, max=253),
                        vol.Match(r"^[-a-zA-Z0-9.:%]+$"),
                    ),
                    vol.Required(CONF_PORT, default=DEFAULT_LIVE_PORT): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=65535)
                    ),
                }
            ),
        )

    @staticmethod
    def _mode_schema():
        """Return the telemetry source selector schema."""
        return vol.Schema(
            {
                vol.Required("mode", default="demo"): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            {"value": "demo", "label": "Synthetic demo"},
                            {
                                "value": "live",
                                "label": "Read-only gateway telemetry",
                            },
                        ],
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                )
            }
        )
