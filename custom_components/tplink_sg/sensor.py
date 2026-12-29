"""Measured values."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfDataRate,
    UnitOfInformation,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SwitchConfigEntry
from .coordinator import SwitchCoordinator
from .entity import SwitchEntity
from .models import Port

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class PortSensorDescription(SensorEntityDescription):
    """Sensor of a port."""

    value: Callable[[Port], float | None]
    exists: Callable[[Port], bool]


@dataclass(frozen=True, kw_only=True)
class DeviceSensorDescription(SensorEntityDescription):
    """Sensor of the switch."""

    value: Callable[[SwitchCoordinator], float | datetime | None]


def _rate(key: str, value, exists) -> PortSensorDescription:
    return PortSensorDescription(
        key=key,
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        suggested_display_precision=2,
        value=value,
        exists=exists,
    )


def _total(key: str, value) -> PortSensorDescription:
    return PortSensorDescription(
        key=key,
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIGABYTES,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value=value,
        exists=lambda port: value(port) is not None,
    )


def _packets(key: str, value) -> PortSensorDescription:
    return PortSensorDescription(
        key=key,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value=value,
        exists=lambda port: value(port) is not None,
    )


PORT_SENSORS = (
    PortSensorDescription(
        key="speed",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        suggested_display_precision=0,
        value=lambda port: (port.speed or 0) if port.link else 0,
        exists=lambda port: True,
    ),
    _rate("rx_rate", lambda p: p.rx_rate, lambda p: p.rx_bytes is not None),
    _rate("tx_rate", lambda p: p.tx_rate, lambda p: p.tx_bytes is not None),
    _total("rx_bytes", lambda port: port.rx_bytes),
    _total("tx_bytes", lambda port: port.tx_bytes),
    _packets("rx_packets", lambda port: port.rx_packets),
    _packets("tx_packets", lambda port: port.tx_packets),
    PortSensorDescription(
        key="poe_power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=1,
        value=lambda port: port.poe_power,
        exists=lambda port: port.poe_enabled is not None,
    ),
    PortSensorDescription(
        key="module_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda port: port.module_temperature,
        exists=lambda port: port.module_temperature is not None,
    ),
)

DEVICE_SENSORS = (
    DeviceSensorDescription(
        key="total_poe_power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=1,
        value=lambda coordinator: coordinator.data.poe_power,
    ),
    DeviceSensorDescription(
        key="cpu",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda coordinator: coordinator.data.cpu,
    ),
    DeviceSensorDescription(
        key="memory",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda coordinator: coordinator.data.memory,
    ),
    DeviceSensorDescription(
        key="last_restart",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda coordinator: coordinator.boot_time,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SwitchConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors that this model delivers."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        PortSensor(coordinator, description, number)
        for number, port in coordinator.data.ports.items()
        for description in PORT_SENSORS
        if description.exists(port)
    ]
    entities += [
        DeviceSensor(coordinator, description)
        for description in DEVICE_SENSORS
        if description.value(coordinator) is not None
    ]
    async_add_entities(entities)


class PortSensor(SwitchEntity, SensorEntity):
    """Value of one port."""

    entity_description: PortSensorDescription

    def __init__(self, coordinator, description, number) -> None:
        """Initialize."""
        super().__init__(coordinator, description.key, number)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        """Return the value."""
        return self.entity_description.value(self.port)


class DeviceSensor(SwitchEntity, SensorEntity):
    """Value of the whole switch."""

    entity_description: DeviceSensorDescription

    def __init__(self, coordinator, description) -> None:
        """Initialize."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | datetime | None:
        """Return the value."""
        return self.entity_description.value(self.coordinator)
