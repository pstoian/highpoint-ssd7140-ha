import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from .const import DOMAIN, DEFAULT_TOPIC

class HighPointConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    async def async_step_user(self, user_input=None):
        if user_input is not None:
            await self.async_set_unique_id(user_input["topic"])
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="HighPoint SSD7140", data=user_input)
        schema = vol.Schema({vol.Required("topic", default=DEFAULT_TOPIC): str})
        return self.async_show_form(step_id="user", data_schema=schema)
