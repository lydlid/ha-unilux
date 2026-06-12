"""Unilux Thermostat integration."""
from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    ATTR_CHANGE_OVER_MODE,
    ATTR_CHANGE_OVER_TEMP,
    ATTR_CHANGE_OVER_TEMP_COOLING,
    ATTR_CHANGE_OVER_TEMP_HEATING,
    ATTR_CONTROL_MODE,
    ATTR_FAN_MODE,
    ATTR_FAN_STATUS,
    ATTR_FORCE_VENT,
    ATTR_HUMIDITY_CANDIDATES,
    ATTR_INTERNAL_OFFSET,
    ATTR_MAC,
    ATTR_MAIN_MODE,
    ATTR_MCU_FW,
    ATTR_MODEL,
    ATTR_OVERRIDE_STATUS,
    ATTR_PRG_MODE,
    ATTR_PRG_NEXT_DAYS_TIME,
    ATTR_PRG_NEXT_ENABLE,
    ATTR_PRG_NEXT_SETPOINT,
    ATTR_ROOM_TEMP,
    ATTR_SP_VALUE,
    ATTR_SWITCHING_DIFF_COOLING,
    ATTR_SWITCHING_DIFF_HEATING,
    ATTR_TEMP_UNIT,
    ATTR_TIME_FORMAT,
    ATTR_VACATION_HOLD,
    ATTR_WIFI_FW,
    CLOUD_BROKER_HOST,
    CLOUD_BROKER_PORT,
    CONF_BROKER_HOST,
    CONF_CONNECTION_MODE,
    CONF_DEVICE_ID,
    CONNECTION_MODE_LOCAL,
    CONNECTION_MODE_REMOTE,
    DOMAIN,
    RPC_GET_ATTRIBUTES,
    RPC_GET_DEVICE_STATUS,
    RPC_GET_MENU_SET,
    RPC_GET_TELEMETRY,
    TOPIC_ATTRIBUTES,
    TOPIC_ATTRIBUTES_REQUEST,
    TOPIC_ATTRIBUTES_RESPONSE,
    TOPIC_RPC_REQUEST,
    TOPIC_RPC_RESPONSE,
    TOPIC_TELEMETRY,
)
from .mqtt_client import UniluxMqttClient

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["climate"]
# "sensor" omitted until humidity key is confirmed (coordinator probes in background)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Unilux from a config entry."""
    device_id = entry.data[CONF_DEVICE_ID]
    connection_mode = entry.data.get(CONF_CONNECTION_MODE, CONNECTION_MODE_REMOTE)
    broker_host = entry.data.get(CONF_BROKER_HOST, "").strip()

    if connection_mode == CONNECTION_MODE_LOCAL:
        host = broker_host or CLOUD_BROKER_HOST  # fall back if somehow empty
        port = CLOUD_BROKER_PORT
    else:
        host = CLOUD_BROKER_HOST
        port = CLOUD_BROKER_PORT

    mqtt_client = UniluxMqttClient(host, port)
    coordinator = UniluxCoordinator(
        hass, device_id, mqtt_client,
        connection_mode=connection_mode,
        broker_host=broker_host,
    )

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    # Start the MQTT connection before entity setup so the client is ready,
    # but register entities first so their listeners exist before any poll
    # response arrives.
    mqtt_client.start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.async_subscribe()
    coordinator.async_start_polling()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    coordinator: UniluxCoordinator = hass.data[DOMAIN][entry.entry_id]
    coordinator.async_unsubscribe()

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok


class UniluxCoordinator:
    """Holds the latest device state and manages MQTT subscriptions."""

    def __init__(
        self,
        hass: HomeAssistant,
        device_id: str,
        mqtt_client: UniluxMqttClient,
        *,
        connection_mode: str = CONNECTION_MODE_REMOTE,
        broker_host: str = "",
    ) -> None:
        self.hass = hass
        self.device_id = device_id
        self._mqtt = mqtt_client
        self._connection_mode = connection_mode
        self._broker_host = broker_host

        # Telemetry
        self.room_temp: float | None = None
        self.change_over_temp: float | None = None

        # Device status (from remoteGetMenuSet)
        self.sp_value: float | None = None
        self.control_mode: str | None = None
        self.fan_mode: str | None = None
        self.main_mode: str | None = None

        # Device status (from remoteGetDeviceStatus)
        self.fan_status: str | None = None

        # Change-over / HVAC mode
        self.change_over_mode: str | None = None
        self.change_over_temp_heating: float | None = None
        self.change_over_temp_cooling: float | None = None

        # Menu settings
        self.internal_offset: float | None = None
        self.switching_diff_heating: float | None = None
        self.switching_diff_cooling: float | None = None
        self.force_vent: bool | None = None
        self.vacation_hold: int | None = None
        self.temp_unit: str | None = None
        self.time_format: str | None = None

        # Program / schedule
        self.prg_mode: str | None = None
        self.override_status: bool | None = None
        self.prg_next_enable: bool | None = None
        self.prg_next_days_time: str | None = None
        self.prg_next_setpoint: float | None = None

        # Humidity (key to be confirmed via testing — see ATTR_HUMIDITY_CANDIDATES)
        self.humidity: float | None = None
        self._humidity_key: str | None = None

        # Device identity (populated once from attributes on connect)
        self.model: str | None = None
        self.mac: str | None = None
        self.wifi_fw: str | None = None
        self.mcu_fw: str | None = None

        self._listeners: list[Callable] = []
        self._unsub_callbacks: list[Callable] = []
        self._unsub_poll: Callable | None = None

    def async_subscribe(self) -> None:
        """Subscribe to device MQTT topics."""
        did = self.device_id
        subs = [
            (TOPIC_TELEMETRY.format(device_id=did), self._on_telemetry),
            (TOPIC_ATTRIBUTES.format(device_id=did), self._on_attributes),
            (TOPIC_RPC_RESPONSE.format(device_id=did), self._on_rpc_response),
            (TOPIC_ATTRIBUTES_REQUEST.format(device_id=did), self._on_attributes_request),
        ]
        for topic, handler in subs:
            self._unsub_callbacks.append(self._mqtt.subscribe(topic, handler))
            _LOGGER.debug("Subscribed to %s", topic)

    def async_unsubscribe(self) -> None:
        """Cancel all MQTT subscriptions, the periodic poll, and the MQTT client."""
        for unsub in self._unsub_callbacks:
            unsub()
        self._unsub_callbacks.clear()
        if self._unsub_poll is not None:
            self._unsub_poll()
            self._unsub_poll = None
        self._mqtt.stop()

    def async_start_polling(self, interval_seconds: int = 60) -> None:
        """Poll device state immediately and then on a fixed interval."""

        @callback
        def _schedule_poll(_) -> None:
            self.hass.async_create_task(self.async_poll_initial_state())

        self.hass.async_create_task(self.async_poll_initial_state())
        self._unsub_poll = async_track_time_interval(
            self.hass, _schedule_poll, timedelta(seconds=interval_seconds)
        )

    async def async_poll_initial_state(self) -> None:
        """Send GET RPCs to populate / refresh all device state."""
        if not await self._mqtt.wait_connected(timeout=30.0):
            _LOGGER.warning("MQTT not connected after 30 s; skipping poll")
            return
        for method in (RPC_GET_ATTRIBUTES, RPC_GET_TELEMETRY, RPC_GET_MENU_SET, RPC_GET_DEVICE_STATUS):
            await self._publish_rpc(method, None)

    def register_listener(self, listener: Callable) -> Callable:
        """Register a state-change callback. Returns an unregister function."""
        self._listeners.append(listener)

        def _remove() -> None:
            self._listeners.remove(listener)

        return _remove

    def _notify_listeners(self) -> None:
        for listener in self._listeners:
            listener()

    # ------------------------------------------------------------------ #
    # MQTT callbacks                                                       #
    # ------------------------------------------------------------------ #

    @callback
    def _on_telemetry(self, msg) -> None:
        """Handle periodic telemetry from the device."""
        _LOGGER.debug("Telemetry ← %s", msg.payload)
        try:
            payload = json.loads(msg.payload)
        except ValueError:
            _LOGGER.warning("Invalid telemetry JSON: %s", msg.payload)
            return

        changed = False
        if ATTR_ROOM_TEMP in payload:
            self.room_temp = float(payload[ATTR_ROOM_TEMP])
            changed = True
        if ATTR_CHANGE_OVER_TEMP in payload:
            self.change_over_temp = float(payload[ATTR_CHANGE_OVER_TEMP])
            changed = True

        if self._humidity_key is None:
            for candidate in ATTR_HUMIDITY_CANDIDATES:
                if candidate in payload:
                    self._humidity_key = candidate
                    _LOGGER.info("Humidity key discovered: %r", candidate)
                    break
        if self._humidity_key and self._humidity_key in payload:
            new_hum = float(payload[self._humidity_key])
            if self.humidity != new_hum:
                self.humidity = new_hum
                changed = True

        if changed:
            self._notify_listeners()

    @callback
    def _on_attributes(self, msg) -> None:
        """Handle attribute updates (device acks after SET RPCs and on connect)."""
        _LOGGER.debug("Attributes ← %s", msg.payload)
        try:
            payload = json.loads(msg.payload)
        except ValueError:
            _LOGGER.warning("Invalid attributes JSON: %s", msg.payload)
            return
        self._apply_state(payload)

    @callback
    def _on_attributes_request(self, msg) -> None:
        """Respond to device shared-attribute requests and refresh state.

        Device sends {"sharedKeys":"cloudHost,uploadFreq,..."} on every connect.
        In local mode we respond with the configured cloudHost so the device keeps
        pointing at the local broker. In both modes we use this as a reliable
        "device just joined" signal to poll fresh state.
        """
        if self._connection_mode == CONNECTION_MODE_LOCAL and self._broker_host:
            topic: str = msg.topic
            req_id = topic.rsplit("/", 1)[-1]
            response_topic = TOPIC_ATTRIBUTES_RESPONSE.format(
                device_id=self.device_id, req_id=req_id
            )
            self._mqtt.publish(
                response_topic,
                json.dumps({"cloudHost": self._broker_host}),
            )
            _LOGGER.debug("Responded to attributes/request with cloudHost=%s", self._broker_host)

        self.hass.async_create_task(self.async_poll_initial_state())
        _LOGGER.info(
            "Device %s connected (attributes/request received); polling state",
            self.device_id,
        )

    @callback
    def _on_rpc_response(self, msg) -> None:
        """Handle responses to GET RPCs (device → rpc/response/0)."""
        _LOGGER.debug("RPC response ← %s", msg.payload)
        try:
            payload = json.loads(msg.payload)
        except ValueError:
            _LOGGER.warning("Invalid rpc/response JSON: %s", msg.payload)
            return
        self._apply_state(payload)

    def _apply_state(self, payload: dict) -> None:
        """Apply a dict of key/value pairs to local state and notify."""
        changed = False

        mapping = {
            ATTR_SP_VALUE:                  ("sp_value",                  float),
            ATTR_CONTROL_MODE:              ("control_mode",               str),
            ATTR_FAN_MODE:                  ("fan_mode",                   str),
            ATTR_FAN_STATUS:                ("fan_status",                 str),
            ATTR_MAIN_MODE:                 ("main_mode",                  str),
            ATTR_ROOM_TEMP:                 ("room_temp",                  float),
            ATTR_CHANGE_OVER_TEMP:          ("change_over_temp",           float),
            ATTR_CHANGE_OVER_MODE:          ("change_over_mode",           str),
            ATTR_CHANGE_OVER_TEMP_HEATING:  ("change_over_temp_heating",   float),
            ATTR_CHANGE_OVER_TEMP_COOLING:  ("change_over_temp_cooling",   float),
            ATTR_INTERNAL_OFFSET:           ("internal_offset",            float),
            ATTR_SWITCHING_DIFF_HEATING:    ("switching_diff_heating",     float),
            ATTR_SWITCHING_DIFF_COOLING:    ("switching_diff_cooling",     float),
            ATTR_FORCE_VENT:                ("force_vent",                 bool),
            ATTR_VACATION_HOLD:             ("vacation_hold",              int),
            ATTR_TEMP_UNIT:                 ("temp_unit",                  str),
            ATTR_TIME_FORMAT:               ("time_format",                str),
            ATTR_PRG_MODE:                  ("prg_mode",                   str),
            ATTR_OVERRIDE_STATUS:           ("override_status",            bool),
            ATTR_PRG_NEXT_ENABLE:           ("prg_next_enable",            bool),
            ATTR_PRG_NEXT_DAYS_TIME:        ("prg_next_days_time",         str),
            ATTR_PRG_NEXT_SETPOINT:         ("prg_next_setpoint",          float),
            ATTR_MODEL:                     ("model",                      str),
            ATTR_MAC:                       ("mac",                        str),
            ATTR_WIFI_FW:                   ("wifi_fw",                    str),
            ATTR_MCU_FW:                    ("mcu_fw",                     str),
        }

        for key, (attr, cast) in mapping.items():
            if key in payload:
                new_val = cast(payload[key]) if cast is not bool else bool(payload[key])
                old_val = getattr(self, attr)
                if old_val != new_val:
                    if old_val is None:
                        _LOGGER.info("State: %s = %s (first value)", attr, new_val)
                    setattr(self, attr, new_val)
                    changed = True

        if self._humidity_key is None:
            for candidate in ATTR_HUMIDITY_CANDIDATES:
                if candidate in payload:
                    self._humidity_key = candidate
                    _LOGGER.info("Humidity key discovered in attributes: %r", candidate)
                    break
        if self._humidity_key and self._humidity_key in payload:
            new_hum = float(payload[self._humidity_key])
            if self.humidity != new_hum:
                self.humidity = new_hum
                changed = True

        if changed:
            self._notify_listeners()

    # ------------------------------------------------------------------ #
    # Command helper                                                       #
    # ------------------------------------------------------------------ #

    async def _publish_rpc(self, method: str, params) -> None:
        """Publish an RPC request to the device."""
        topic = TOPIC_RPC_REQUEST.format(device_id=self.device_id)
        payload: dict = {"method": method}
        if params is not None:
            payload["params"] = params
        self._mqtt.publish(topic, json.dumps(payload))
        _LOGGER.debug("RPC → %s  %s", method, params)
