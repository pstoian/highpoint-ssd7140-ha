import json
import logging

from homeassistant.components import mqtt
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN, DRIVE_IDS

_LOGGER = logging.getLogger(__name__)


class HighPointCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, root_topic):
        super().__init__(
            hass,
            logger=_LOGGER,
            name=DOMAIN,
            update_interval=None,
        )

        self.root_topic = root_topic.rstrip("/")
        self.controller_device_id: str | None = None
        self.data = {
            "summary": {},
            "drives": {},
            "availability": "offline",
        }
        self._unsub = []

    async def async_start(self):
        """Subscribe to the collector's MQTT topics."""
        self._unsub.append(
            await mqtt.async_subscribe(
                self.hass,
                f"{self.root_topic}/summary",
                self._on_message,
            )
        )

        self._unsub.append(
            await mqtt.async_subscribe(
                self.hass,
                f"{self.root_topic}/drive/+/state",
                self._on_message,
            )
        )

        self._unsub.append(
            await mqtt.async_subscribe(
                self.hass,
                f"{self.root_topic}/availability",
                self._on_message,
            )
        )

    async def async_stop(self):
        """Unsubscribe from MQTT topics."""
        for unsubscribe in self._unsub:
            unsubscribe()

        self._unsub.clear()

    def _on_message(self, msg):
        """Handle incoming collector MQTT messages."""
        try:
            payload = msg.payload

            if isinstance(payload, bytes):
                payload = payload.decode("utf-8")

            if msg.topic == f"{self.root_topic}/availability":
                self.data["availability"] = payload.strip().lower()

            elif msg.topic == f"{self.root_topic}/summary":
                parsed = json.loads(payload)

                if not isinstance(parsed, dict):
                    raise ValueError("Summary payload is not a JSON object")

                self.data["summary"] = parsed

            elif msg.topic.startswith(f"{self.root_topic}/drive/"):
                parts = msg.topic.split("/")

                if len(parts) < 4 or parts[-1] != "state":
                    return

                slug = parts[-2]

                expected_slugs = {
                    drive_id.replace("/", "_") for drive_id in DRIVE_IDS
                }

                if slug not in expected_slugs:
                    _LOGGER.warning("Ignoring unknown drive topic: %s", msg.topic)
                    return

                parsed = json.loads(payload)

                if not isinstance(parsed, dict):
                    raise ValueError("Drive payload is not a JSON object")

                self.data["drives"][slug] = parsed

            else:
                return

            self.hass.add_job(self.async_set_updated_data, self.data)

        except (ValueError, UnicodeDecodeError) as err:
            _LOGGER.warning(
                "Unable to process MQTT message on %s: %s",
                msg.topic,
                err,
            )
