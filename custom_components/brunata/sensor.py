"""Sensors for Brunata meters."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    ALLOCATION_COLD_WATER,
    ALLOCATION_HOT_WATER,
    DOMAIN,
    ENERGY_UNITS,
    METER_KEYS,
    VOLUME_UNITS,
)
from .coordinator import BrunataConfigEntry, BrunataCoordinator
from .models import BrunataMeter


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BrunataConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Brunata sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        BrunataMeterSensor(coordinator, meter)
        for meter in coordinator.data.values()
        if meter.native_unit is not None
    )


class BrunataMeterSensor(CoordinatorEntity[BrunataCoordinator], SensorEntity):
    """Latest reading of one meter."""

    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, coordinator: BrunataCoordinator, meter: BrunataMeter) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
            name="Brunata",
            manufacturer="Brunata",
            model="Brunata Online",
            configuration_url="https://online.brunata.com",
        )
        self._meter_id = meter.meter_id
        self._attr_unique_id = f"{coordinator.config_entry.unique_id}_{meter.meter_id}"
        if key := METER_KEYS.get(meter.allocation_unit):
            self._attr_translation_key = key
        else:
            self._attr_translation_key = "meter"
            self._attr_translation_placeholders = {
                "meter_no": meter.meter_no,
                "allocation": meter.allocation_unit,
            }
        if meter.unit in ENERGY_UNITS:
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_native_unit_of_measurement = ENERGY_UNITS[meter.unit]
            self._attr_icon = "mdi:radiator"
        else:
            self._attr_native_unit_of_measurement = VOLUME_UNITS[meter.unit]
            if meter.allocation_unit in (ALLOCATION_COLD_WATER, ALLOCATION_HOT_WATER):
                self._attr_device_class = SensorDeviceClass.WATER
            else:
                self._attr_device_class = SensorDeviceClass.VOLUME
                self._attr_icon = "mdi:water-sync"
            self._attr_suggested_display_precision = meter.decimals

    @property
    def _meter(self) -> BrunataMeter | None:
        return self.coordinator.data.get(self._meter_id)

    @property
    def available(self) -> bool:
        """Return if the meter has a reading."""
        meter = self._meter
        return super().available and meter is not None and meter.value is not None

    @property
    def native_value(self) -> float | None:
        """Return the meter reading."""
        meter = self._meter
        return meter.value if meter else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the reading time and meter details."""
        meter = self._meter
        if meter is None:
            return {}
        return {
            "meter_number": meter.meter_no,
            "reading_date": meter.reading_date,
            "consumption_last_30_days": meter.consumption_30_days,
        }
