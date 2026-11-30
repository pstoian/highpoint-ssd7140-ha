
import voluptuous as vol

from homeassistant import config_entries

from .const import DOMAIN, DEFAULT_TOPIC


class HighPointSSD7140ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            topic = user_input["topic"].strip()

            if not topic:
                return self.async_show_form(
                    step_id="user",
                    data_schema=self._get_schema(),
                    errors={"topic": "required"},
                )

            await self.async_set_unique_id(topic)
            self._abort_if_unique_id_configured()

            return self.async_create_entry(
                title="HighPoint SSD7140",
                data={"topic": topic},
            )

        return self.async_show_form(
            step_id="user",
            data_schema=self._get_schema(),
        )

    @staticmethod
    def _get_schema():
        return vol.Schema(
            {
                vol.Required("topic", default=DEFAULT_TOPIC): vol.All(
                    str, vol.Length(min=1)
                )
            }
        )
