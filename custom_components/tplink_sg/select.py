"""Untagged VLAN per port."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SwitchConfigEntry
from .entity import SwitchEntity
from .models import vlan_label

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SwitchConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add one selector per port."""
    coordinator = entry.runtime_data
    async_add_entities(
        VlanSelect(coordinator, "untagged_vlan", number)
        for number in coordinator.data.ports
    )


class VlanSelect(SwitchEntity, SelectEntity):
    """Selects the untagged VLAN; tagged VLANs stay as they are."""

    # As a configuration entity it is left out of area and voice commands.
    _attr_entity_category = EntityCategory.CONFIG

    def _labels(self) -> dict[str, int]:
        vlans = self.coordinator.data.vlans or {}
        return {vlan_label(number, name): number for number, name in vlans.items()}

    @property
    def available(self) -> bool:
        """VLANs can be switched off on the device."""
        return super().available and self.coordinator.data.vlans is not None

    @property
    def options(self) -> list[str]:
        """Return the VLANs of the switch."""
        return list(self._labels())

    @property
    def current_option(self) -> str | None:
        """Return the current VLAN."""
        for label, number in self._labels().items():
            if number == self.port.untagged_vlan:
                return label
        return None

    async def async_select_option(self, option: str) -> None:
        """Move the port into another VLAN."""
        await self.coordinator.async_set_port_vlan(
            self._port, self._labels()[option], None
        )
