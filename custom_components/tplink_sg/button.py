"""Store the configuration."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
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
    """Add the button if the switch does not store changes by itself."""
    coordinator = entry.runtime_data
    if coordinator.client.NEEDS_SAVE:
        async_add_entities([SaveButton(coordinator, "save")])


class SaveButton(SwitchEntity, ButtonEntity):
    """Keeps the running configuration across a restart of the switch."""

    _attr_entity_category = EntityCategory.CONFIG

    async def async_press(self) -> None:
        """Store the configuration."""
        await self.coordinator.async_save()
