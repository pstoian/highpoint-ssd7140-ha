
from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorDeviceClass,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, DRIVE_IDS


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]

    entities = [
        CriticalWarning(
            coordinator,
            drive_id.replace("/", "_"),
            drive_id.split("/")[-1],
        )
        for drive_id in DRIVE_IDS
    ]

    async_add_entities(entities)


class CriticalWarning(CoordinatorEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator, slug, drive_num):
        super().__init__(coordinator)

        self.slug = slug

        self._attr_name = f"SSD {drive_num} Critical Warning"
        self._attr_unique_id = (
            f"highpoint_ssd7140_{slug}_critical_warning"
        )

    @property
    def is_on(self):
        value = (
            self.coordinator.data
            .get("drives", {})
            .get(self.slug, {})
            .get("critical_warning")
        )

        try:
            return int(value or 0) != 0
        except (TypeError, ValueError):
            return False

    @property
    def available(self):
        return (
            self.coordinator.data.get("availability") == "online"
            and self.slug in self.coordinator.data.get("drives", {})
        )

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self.slug)},
            "name": f"HighPoint SSD7140 SSD {self.slug.split('_')[-1]}",
            "manufacturer": "HighPoint",
            "model": "SSD7140 NVMe Drive",
            "via_device_id": self.coordinator.controller_device_id,
        }
