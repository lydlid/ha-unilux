"""Unilux sensor entities."""
from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import UniluxCoordinator
from .const import CONF_DEVICE_ID, DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: UniluxCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([UniluxHumiditySensor(coordinator, entry)])


class UniluxHumiditySensor(SensorEntity):
    """Relative humidity reported by the thermostat's built-in sensor."""

    _attr_has_entity_name = True
    _attr_name = "Humidity"
    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator: UniluxCoordinator, entry: ConfigEntry) -> None:
        self._coordinator = coordinator
        self._device_id = entry.data[CONF_DEVICE_ID]
        self._attr_unique_id = f"unilux_{self._device_id}_humidity"
        self._unsubscribe: callable | None = None

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(identifiers={(DOMAIN, self._device_id)})

    async def async_added_to_hass(self) -> None:
        self._unsubscribe = self._coordinator.register_listener(self._on_update)

    async def async_will_remove_from_hass(self) -> None:
        if self._unsubscribe is not None:
            self._unsubscribe()

    @callback
    def _on_update(self) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> float | None:
        return self._coordinator.humidity
