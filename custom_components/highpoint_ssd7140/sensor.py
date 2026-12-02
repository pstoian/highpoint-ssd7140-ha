
from homeassistant.components.sensor import (
    SensorEntity,
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.entity import EntityCategory

from .const import DOMAIN, DRIVE_IDS
from .coordinator import HighPointCoordinator


DRIVE_FIELDS = {
    "temperature_f": (
        "Composite Temperature",
        "°F",
        SensorDeviceClass.TEMPERATURE,
        SensorStateClass.MEASUREMENT,
    ),
    "temperature_sensor_1_f": (
        "Temperature Sensor 1",
        "°F",
        SensorDeviceClass.TEMPERATURE,
        SensorStateClass.MEASUREMENT,
    ),
    "temperature_sensor_2_f": (
        "Temperature Sensor 2",
        "°F",
        SensorDeviceClass.TEMPERATURE,
        SensorStateClass.MEASUREMENT,
    ),
    "percentage_used": (
        "Lifetime Used",
        "%",
        None,
        SensorStateClass.MEASUREMENT,
    ),
    "available_spare_pct": (
        "Available Spare",
        "%",
        None,
        SensorStateClass.MEASUREMENT,
    ),
    "data_units_read_bytes": (
        "Data Units Read",
        "B",
        SensorDeviceClass.DATA_SIZE,
        SensorStateClass.TOTAL_INCREASING,
    ),
    "data_units_written_bytes": (
        "Data Units Written",
        "B",
        SensorDeviceClass.DATA_SIZE,
        SensorStateClass.TOTAL_INCREASING,
    ),
    "host_read_commands": (
        "Host Read Commands",
        "commands",
        None,
        SensorStateClass.TOTAL_INCREASING,
    ),
    "host_write_commands": (
        "Host Write Commands",
        "commands",
        None,
        SensorStateClass.TOTAL_INCREASING,
    ),
    "controller_busy_time": (
        "Controller Busy Time",
        "min",
        None,
        SensorStateClass.TOTAL_INCREASING,
    ),
    "power_cycles": (
        "Power Cycles",
        "cycles",
        None,
        SensorStateClass.TOTAL_INCREASING,
    ),
    "power_on_hours": (
        "Power On Hours",
        "h",
        None,
        SensorStateClass.TOTAL_INCREASING,
    ),
    "unsafe_shutdowns": (
        "Unsafe Shutdowns",
        "shutdowns",
        None,
        SensorStateClass.TOTAL_INCREASING,
    ),
    "media_errors": (
        "Media Errors",
        "errors",
        None,
        SensorStateClass.TOTAL_INCREASING,
    ),
    "error_log_entries": (
        "Error Log Entries",
        "entries",
        None,
        SensorStateClass.TOTAL_INCREASING,
    ),
    "pcie_width": (
        "PCIe Width",
        "lanes",
        None,
        SensorStateClass.MEASUREMENT,
    ),
    "pcie_generation": (
        "PCIe Generation",
        "generation",
        None,
        SensorStateClass.MEASUREMENT,
    ),
    "capacity_gb": (
        "Capacity",
        "GB",
        None,
        SensorStateClass.MEASUREMENT,
    ),
}


ARRAY_FIELDS = {
    "capacity_gb": ("RAID Capacity", "GB"),
    "raid_type": ("RAID Type", None),
    "status": ("RAID Status", None),
    "name": ("RAID Name", None),
}


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator: HighPointCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities = []

    for drive_id in DRIVE_IDS:
        drive_slug = drive_id.replace("/", "_")
        drive_number = drive_id.split("/")[-1]

        for key, (label, unit, device_class, state_class) in DRIVE_FIELDS.items():
            entities.append(
                HighPointSensor(
                    coordinator,
                    drive_slug,
                    key,
                    f"SSD {drive_number} {label}",
                    unit,
                    device_class,
                    state_class,
                )
            )

        for key, label in (
            ("model", "Model"),
            ("serial", "Serial"),
            ("firmware", "Firmware"),
            ("status", "Status"),
            ("flag", "Flag"),
            ("pcie_speed", "PCIe Speed"),
        ):
            entities.append(
                HighPointSensor(
                    coordinator,
                    drive_slug,
                    key,
                    f"SSD {drive_number} {label}",
                    None,
                    None,
                    None,
                    diagnostic=True,
                )
            )

    for key, (label, unit) in ARRAY_FIELDS.items():
        entities.append(
            HighPointArraySensor(coordinator, key, label, unit)
        )

    async_add_entities(entities)


class HighPointSensor(CoordinatorEntity, SensorEntity):
    def __init__(
        self,
        coordinator,
        drive_slug,
        key,
        name,
        unit,
        device_class,
        state_class,
        diagnostic=False,
    ):
        super().__init__(coordinator)

        self.drive_slug = drive_slug
        self.key = key

        self._attr_name = name
        self._attr_unique_id = f"highpoint_ssd7140_{drive_slug}_{key}"
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        self._attr_state_class = state_class

        if diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

        if unit == "°F":
            self._attr_suggested_display_precision = 1

    @property
    def native_value(self):
        return (
            self.coordinator.data
            .get("drives", {})
            .get(self.drive_slug, {})
            .get(self.key)
        )

    @property
    def available(self):
        return (
            self.coordinator.data.get("availability") == "online"
            and self.drive_slug in self.coordinator.data.get("drives", {})
        )

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self.drive_slug)},
            "name": f"HighPoint SSD7140 SSD {self.drive_slug.split('_')[-1]}",
            "manufacturer": "HighPoint",
            "model": "SSD7140 NVMe Drive",
            "via_device_id": self.coordinator.controller_device_id,
        }


class HighPointArraySensor(CoordinatorEntity, SensorEntity):
    def __init__(self, coordinator, key, name, unit):
        super().__init__(coordinator)

        self.key = key
        self._attr_name = name
        self._attr_unique_id = f"highpoint_ssd7140_array_{key}"
        self._attr_native_unit_of_measurement = unit

        if key == "capacity_gb":
            self._attr_device_class = SensorDeviceClass.DATA_SIZE
            self._attr_state_class = SensorStateClass.MEASUREMENT
        else:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        return (
            self.coordinator.data
            .get("summary", {})
            .get("array", {})
            .get(self.key)
        )

    @property
    def available(self):
        return (
            self.coordinator.data.get("availability") == "online"
            and bool(self.coordinator.data.get("summary"))
        )

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, "array")},
            "name": "HighPoint SSD7140 RAID Array",
            "manufacturer": "HighPoint",
            "model": "RAID Array",
            "via_device_id": self.coordinator.controller_device_id,
        }
