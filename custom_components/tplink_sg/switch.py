"""PoE per port."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity as HaSwitch
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SwitchConfigEntry
from .entity import SwitchEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SwitchConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add PoE switches where the model has PoE."""
    coordinator = entry.runtime_data
    async_add_entities(
        PoeSwitch(coordinator, "poe", number)
        for number, port in coordinator.data.ports.items()
        if port.poe_enabled is not None
    )


class PoeSwitch(SwitchEntity, HaSwitch):
    """Power supply of a port."""

    # As a configuration entity it is left out of area and voice commands.
    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = SwitchDeviceClass.OUTLET

    @property
    def is_on(self) -> bool | None:
        """Return whether PoE is allowed."""
        return self.port.poe_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Allow PoE."""
        await self.coordinator.async_set_poe(self._port, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Cut the power."""
        await self.coordinator.async_set_poe(self._port, False)
