"""Base entity."""

from __future__ import annotations

from homeassistant.const import CONF_HOST
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import SwitchCoordinator
from .models import Port


class SwitchEntity(CoordinatorEntity[SwitchCoordinator]):
    """Entity of a switch or of one of its ports."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SwitchCoordinator, key: str, port: int | None = None
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        data = coordinator.data
        self._port = port
        self._attr_translation_key = key
        self._attr_unique_id = (
            f"{data.unique_id}_{key}"
            if port is None
            else f"{data.unique_id}_port_{port}_{key}"
        )
        if port is not None:
            self._attr_translation_placeholders = {"port": str(port)}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, data.unique_id)},
            connections={(CONNECTION_NETWORK_MAC, data.mac)} if data.mac else set(),
            name=data.name or data.model,
            manufacturer=MANUFACTURER,
            model=data.model,
            sw_version=data.firmware,
            serial_number=data.serial,
            configuration_url=f"http://{coordinator.config_entry.data[CONF_HOST]}",
        )

    @property
    def port(self) -> Port | None:
        """Return the port of this entity."""
        return self.coordinator.data.ports.get(self._port)

    @property
    def available(self) -> bool:
        """Return whether the port still exists."""
        return super().available and (self._port is None or self.port is not None)
