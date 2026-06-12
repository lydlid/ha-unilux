"""Unilux climate entity."""
from __future__ import annotations

import logging

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import UniluxCoordinator
from .const import (
    CHANGE_OVER_AUTO,
    CHANGE_OVER_COOL,
    CHANGE_OVER_HEAT,
    CONF_DEVICE_ID,
    CONTROL_MODE_OFF,
    CONTROL_MODE_ON,
    DOMAIN,
    FAN_MODES,
    RPC_SET_CHANGE_OVER_MODE,
    RPC_SET_CONTROL_MODE,
    RPC_SET_FAN_MODE,
    RPC_SET_SP_VALUE,
)

_LOGGER = logging.getLogger(__name__)

_CHANGE_OVER_TO_HVAC: dict[str, HVACMode] = {
    CHANGE_OVER_COOL: HVACMode.COOL,
    CHANGE_OVER_HEAT: HVACMode.HEAT,
    CHANGE_OVER_AUTO: HVACMode.HEAT_COOL,
}
_HVAC_TO_CHANGE_OVER: dict[HVACMode, str] = {v: k for k, v in _CHANGE_OVER_TO_HVAC.items()}

SUPPORTED_HVAC_MODES = [HVACMode.OFF, HVACMode.COOL, HVACMode.HEAT, HVACMode.HEAT_COOL]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: UniluxCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([UniluxClimate(coordinator, entry)])


class UniluxClimate(ClimateEntity):
    """Representation of a Unilux fan-coil thermostat."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_hvac_modes = SUPPORTED_HVAC_MODES
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.FAN_MODE
    )
    _attr_fan_modes = FAN_MODES
    _attr_target_temperature_step = 0.5
    _attr_min_temp = 10.0
    _attr_max_temp = 40.0

    def __init__(self, coordinator: UniluxCoordinator, entry: ConfigEntry) -> None:
        self._coordinator = coordinator
        self._device_id = entry.data[CONF_DEVICE_ID]
        self._attr_unique_id = f"unilux_{self._device_id}"
        self._unsubscribe: callable | None = None

    @property
    def device_info(self) -> DeviceInfo:
        c = self._coordinator
        info = DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            name=f"Unilux {self._device_id}",
            manufacturer="Unilux",
            model=c.model or "Thermostat",
        )
        if c.mcu_fw:
            info["sw_version"] = c.mcu_fw
        if c.mac:
            info["connections"] = {("mac", c.mac)}
        return info

    async def async_added_to_hass(self) -> None:
        self._unsubscribe = self._coordinator.register_listener(self._on_update)

    async def async_will_remove_from_hass(self) -> None:
        if self._unsubscribe is not None:
            self._unsubscribe()

    @callback
    def _on_update(self) -> None:
        self.async_write_ha_state()

    # ------------------------------------------------------------------ #
    # State properties                                                     #
    # ------------------------------------------------------------------ #

    @property
    def available(self) -> bool:
        # Stay unavailable until we have confirmed device state from at least
        # one successful poll or on-connect attribute push.
        return self._coordinator.sp_value is not None

    # ------------------------------------------------------------------ #
    # Unit conversion helpers                                              #
    # ------------------------------------------------------------------ #

    def _to_c(self, value: float | None) -> float | None:
        """Convert an absolute temperature from the device's native unit to °C."""
        if value is None:
            return None
        if self._coordinator.temp_unit and "F" in self._coordinator.temp_unit.upper():
            return round((value - 32) * 5 / 9, 1)
        return value

    def _from_c(self, celsius: float) -> float:
        """Convert a °C value from HA back to the device's native unit for RPCs."""
        if self._coordinator.temp_unit and "F" in self._coordinator.temp_unit.upper():
            return round(celsius * 9 / 5 + 32, 1)
        return celsius

    # ------------------------------------------------------------------ #
    # State properties                                                     #
    # ------------------------------------------------------------------ #

    @property
    def temperature_unit(self) -> str:
        return UnitOfTemperature.CELSIUS  # always present Celsius to HA

    @property
    def current_temperature(self) -> float | None:
        return self._to_c(self._coordinator.room_temp)

    @property
    def target_temperature(self) -> float | None:
        return self._to_c(self._coordinator.sp_value)

    @property
    def fan_mode(self) -> str | None:
        return self._coordinator.fan_mode

    @property
    def hvac_mode(self) -> HVACMode:
        if self._coordinator.control_mode == CONTROL_MODE_OFF:
            return HVACMode.OFF
        mode = self._coordinator.change_over_mode
        return _CHANGE_OVER_TO_HVAC.get(mode, HVACMode.HEAT_COOL)

    @property
    def extra_state_attributes(self) -> dict:
        c = self._coordinator
        return {
            "change_over_temp": self._to_c(c.change_over_temp),
            "change_over_temp_heating": self._to_c(c.change_over_temp_heating),
            "change_over_temp_cooling": self._to_c(c.change_over_temp_cooling),
            "fan_status": c.fan_status,
            "main_mode": c.main_mode,
            "internal_offset": c.internal_offset,
            "force_vent": c.force_vent,
            "vacation_hold": c.vacation_hold,
            "prg_mode": c.prg_mode,
            "override_status": c.override_status,
            "prg_next_enable": c.prg_next_enable,
            "prg_next_days_time": c.prg_next_days_time,
            "prg_next_setpoint": c.prg_next_setpoint,
        }

    # ------------------------------------------------------------------ #
    # Commands                                                             #
    # ------------------------------------------------------------------ #

    async def async_set_temperature(self, **kwargs) -> None:
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            return
        await self._coordinator._publish_rpc(RPC_SET_SP_VALUE, self._from_c(temp))

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        await self._coordinator._publish_rpc(RPC_SET_FAN_MODE, fan_mode)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self._coordinator._publish_rpc(RPC_SET_CONTROL_MODE, CONTROL_MODE_OFF)
            return

        if self._coordinator.control_mode == CONTROL_MODE_OFF:
            await self._coordinator._publish_rpc(RPC_SET_CONTROL_MODE, CONTROL_MODE_ON)

        change_over = _HVAC_TO_CHANGE_OVER.get(hvac_mode)
        if change_over is not None:
            await self._coordinator._publish_rpc(RPC_SET_CHANGE_OVER_MODE, change_over)

