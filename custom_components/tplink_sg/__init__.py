"""TP-Link Easy Smart VLAN integration."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID, CONF_NAME, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType

from .const import (
    ATTR_PORT,
    ATTR_TAGGED,
    ATTR_TAGGED_PORTS,
    ATTR_UNTAGGED,
    ATTR_VLAN_ID,
    DOMAIN,
    MAX_VLAN_ID,
)
from .coordinator import SwitchCoordinator

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type SwitchConfigEntry = ConfigEntry[SwitchCoordinator]

_VLAN_ID = vol.All(vol.Coerce(int), vol.Range(min=1, max=MAX_VLAN_ID))


def _coordinator(hass: HomeAssistant, call: ServiceCall) -> SwitchCoordinator:
    device = dr.async_get(hass).async_get(call.data[ATTR_DEVICE_ID])
    for entry_id in device.config_entries if device else ():
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry and entry.domain == DOMAIN and entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise ServiceValidationError(
        translation_domain=DOMAIN, translation_key="device_not_found"
    )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""

    async def set_port_vlan(call: ServiceCall) -> None:
        await _coordinator(hass, call).async_set_port_vlan(
            call.data[ATTR_PORT],
            call.data[ATTR_UNTAGGED],
            frozenset(call.data[ATTR_TAGGED]),
        )

    async def create_vlan(call: ServiceCall) -> None:
        await _coordinator(hass, call).async_create_vlan(
            call.data[ATTR_VLAN_ID],
            call.data[CONF_NAME],
            frozenset(call.data[ATTR_TAGGED_PORTS]),
        )

    async def delete_vlan(call: ServiceCall) -> None:
        await _coordinator(hass, call).async_delete_vlan(call.data[ATTR_VLAN_ID])

    device = {vol.Required(ATTR_DEVICE_ID): cv.string}
    hass.services.async_register(
        DOMAIN,
        "set_port_vlan",
        set_port_vlan,
        vol.Schema(
            {
                **device,
                vol.Required(ATTR_PORT): vol.All(vol.Coerce(int), vol.Range(min=1)),
                vol.Required(ATTR_UNTAGGED): _VLAN_ID,
                vol.Optional(ATTR_TAGGED, default=[]): vol.All(
                    cv.ensure_list, [_VLAN_ID]
                ),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "create_vlan",
        create_vlan,
        vol.Schema(
            {
                **device,
                vol.Required(ATTR_VLAN_ID): _VLAN_ID,
                vol.Optional(CONF_NAME, default=""): cv.string,
                vol.Optional(ATTR_TAGGED_PORTS, default=[]): vol.All(
                    cv.ensure_list, [vol.All(vol.Coerce(int), vol.Range(min=1))]
                ),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "delete_vlan",
        delete_vlan,
        vol.Schema({**device, vol.Required(ATTR_VLAN_ID): _VLAN_ID}),
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SwitchConfigEntry) -> bool:
    """Set up one switch."""
    coordinator = SwitchCoordinator(hass, entry)
    try:
        await coordinator.async_config_entry_first_refresh()
    except BaseException:
        await coordinator.client.close()
        raise
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: SwitchConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SwitchConfigEntry) -> bool:
    """Unload one switch."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.client.close()
    return unloaded
