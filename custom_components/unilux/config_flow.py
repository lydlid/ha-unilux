"""Config flow for Unilux Thermostat."""
from __future__ import annotations

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_BROKER_HOST,
    CONF_CONNECTION_MODE,
    CONF_DEVICE_ID,
    CONNECTION_MODE_LOCAL,
    CONNECTION_MODE_REMOTE,
    DOMAIN,
)

_CONNECTION_MODE_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[CONNECTION_MODE_REMOTE, CONNECTION_MODE_LOCAL],
        translation_key="connection_mode",
        mode=SelectSelectorMode.LIST,
    )
)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): str,
        vol.Required(CONF_CONNECTION_MODE, default=CONNECTION_MODE_REMOTE): _CONNECTION_MODE_SELECTOR,
    }
)

STEP_LOCAL_BROKER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_BROKER_HOST): str,
    }
)

STEP_ZEROCONF_CONFIRM_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_CONNECTION_MODE, default=CONNECTION_MODE_REMOTE): _CONNECTION_MODE_SELECTOR,
        vol.Optional(CONF_BROKER_HOST, default=""): str,
    }
)


class UniluxConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Unilux."""

    VERSION = 1

    def __init__(self) -> None:
        super().__init__()
        self._device_id: str = ""
        self._connection_mode: str = CONNECTION_MODE_REMOTE
        self._discovered_device_id: str = ""
        self._discovered_host: str = ""

    async def async_step_user(self, user_input: dict | None = None) -> FlowResult:
        """Handle the initial step — device ID and connection mode."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._device_id = user_input[CONF_DEVICE_ID].strip()
            self._connection_mode = user_input[CONF_CONNECTION_MODE]

            await self.async_set_unique_id(self._device_id)
            self._abort_if_unique_id_configured()

            if self._connection_mode == CONNECTION_MODE_LOCAL:
                return await self.async_step_local_broker()

            return self.async_create_entry(
                title=f"Unilux {self._device_id}",
                data={
                    CONF_DEVICE_ID: self._device_id,
                    CONF_CONNECTION_MODE: CONNECTION_MODE_REMOTE,
                    CONF_BROKER_HOST: "",
                },
            )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )

    async def async_step_local_broker(self, user_input: dict | None = None) -> FlowResult:
        """Collect the local broker address (only shown when local mode is selected)."""
        if user_input is not None:
            return self.async_create_entry(
                title=f"Unilux {self._device_id}",
                data={
                    CONF_DEVICE_ID: self._device_id,
                    CONF_CONNECTION_MODE: CONNECTION_MODE_LOCAL,
                    CONF_BROKER_HOST: user_input[CONF_BROKER_HOST].strip(),
                },
            )

        return self.async_show_form(
            step_id="local_broker",
            data_schema=STEP_LOCAL_BROKER_SCHEMA,
        )

    async def async_step_zeroconf(self, discovery_info) -> FlowResult:
        """Handle a device discovered via mDNS.

        The device advertises Universe-{id}._http._tcp.local. — extract the id
        from the hostname (Universe-{device_id}.local. → {device_id}).
        """
        hostname = discovery_info.hostname.rstrip(".")
        instance = hostname.removesuffix(".local")
        if not instance.startswith("Universe-"):
            return self.async_abort(reason="not_unilux_device")

        device_id = instance[len("Universe-"):]
        if not device_id:
            return self.async_abort(reason="not_unilux_device")

        await self.async_set_unique_id(device_id)
        self._abort_if_unique_id_configured()

        self._discovered_device_id = device_id
        self._discovered_host = discovery_info.host
        self.context["title_placeholders"] = {"device_id": device_id}

        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(self, user_input: dict | None = None) -> FlowResult:
        """Confirm adding a discovered device and choose connection mode."""
        if user_input is not None:
            connection_mode = user_input.get(CONF_CONNECTION_MODE, CONNECTION_MODE_REMOTE)
            broker_host = user_input.get(CONF_BROKER_HOST, "").strip()
            return self.async_create_entry(
                title=f"Unilux {self._discovered_device_id}",
                data={
                    CONF_DEVICE_ID: self._discovered_device_id,
                    CONF_CONNECTION_MODE: connection_mode,
                    CONF_BROKER_HOST: broker_host,
                },
            )

        return self.async_show_form(
            step_id="zeroconf_confirm",
            description_placeholders={
                "device_id": self._discovered_device_id,
                "host": self._discovered_host,
            },
            data_schema=STEP_ZEROCONF_CONFIRM_SCHEMA,
        )
