"""Configure the synthetic Qcells demo."""

from homeassistant import config_entries

from .const import DEMO_UNIQUE_ID, DOMAIN


class QcellsConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Create one explicitly synthetic demo entry."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Explain the demo and require confirmation."""
        if user_input is not None:
            await self.async_set_unique_id(DEMO_UNIQUE_ID)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="Qcells Demo", data={})
        return self.async_show_form(step_id="user")
