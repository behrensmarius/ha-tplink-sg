"""Diagnostics without credentials and addresses."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import SwitchConfigEntry

TO_REDACT = {"host", "username", "password", "mac", "serial", "unique_id"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SwitchConfigEntry
) -> dict[str, Any]:
    """Return what the integration has read."""
    data = asdict(entry.runtime_data.data)
    data["ports"] = [
        {**port, "tagged_vlans": sorted(port["tagged_vlans"])}
        for port in data["ports"].values()
    ]
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "data": async_redact_data(data, TO_REDACT),
        "vlan_page": entry.runtime_data.client.vlan_page,
    }
