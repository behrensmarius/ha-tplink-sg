"""Link state per port."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SwitchConfigEntry
from .entity import SwitchEntity
from .models import vlan_label

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SwitchConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the link sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        LinkSensor(coordinator, "link", number) for number in coordinator.data.ports
    )


class LinkSensor(SwitchEntity, BinarySensorEntity):
    """On while something is connected."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self) -> bool:
        """Return the link state."""
        return self.port.link

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return details that need no entity of their own."""
        port = self.port
        names = self.coordinator.data.vlans or {}
        return {
            "port": port.number,
            "description": port.description or None,
            "enabled": port.enabled,
            "full_duplex": port.full_duplex if port.link else None,
            "untagged_vlan": (
                vlan_label(port.untagged_vlan, names.get(port.untagged_vlan))
                if port.untagged_vlan
                else None
            ),
            "tagged_vlans": [
                vlan_label(vlan, names.get(vlan)) for vlan in sorted(port.tagged_vlans)
            ],
        }
