import json
import logging
from homeassistant.components import mqtt
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from .const import DOMAIN, DRIVE_IDS


class HighPointCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, root_topic):
        super().__init__(hass, logger=logging.getLogger(__name__), name=DOMAIN, update_interval=None)
        self.root_topic = root_topic.rstrip("/")
        self.data = {"summary": {}, "drives": {}}
        self._unsub = []
    async def async_start(self):
        self._unsub.append(await mqtt.async_subscribe(self.hass, f"{self.root_topic}/summary", self._on_message))
        self._unsub.append(await mqtt.async_subscribe(self.hass, f"{self.root_topic}/drive/+/state", self._on_message))
        self._unsub.append(await mqtt.async_subscribe(self.hass, f"{self.root_topic}/availability", self._on_message))
    async def async_stop(self):
        for unsub in self._unsub:
            unsub()
        self._unsub.clear()
    def _on_message(self, msg):
        try:
            payload = msg.payload
            if isinstance(payload, bytes): payload = payload.decode()
            if msg.topic.endswith("/availability"):
                self.data["availability"] = payload
            elif msg.topic.endswith("/summary"):
                self.data["summary"] = json.loads(payload)
            else:
                slug = msg.topic.split("/")[-2]
                self.data["drives"][slug] = json.loads(payload)
            self.async_set_updated_data(self.data)
        except (ValueError, UnicodeDecodeError):
            return
