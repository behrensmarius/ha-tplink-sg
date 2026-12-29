"""Polling and changes."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
from time import monotonic
from typing import TYPE_CHECKING

from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import SwitchClient
from .const import (
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    VLAN_INTERVAL,
)
from .models import SwitchAuthError, SwitchData, SwitchError

if TYPE_CHECKING:
    from . import SwitchConfigEntry

_LOGGER = logging.getLogger(__name__)


class SwitchCoordinator(DataUpdateCoordinator[SwitchData]):
    """Reads a switch and changes its VLANs."""

    config_entry: SwitchConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SwitchConfigEntry) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.data[CONF_HOST]}",
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.client = SwitchClient(
            entry.data[CONF_HOST], entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD]
        )
        self.boot_time: datetime | None = None
        self._lock = asyncio.Lock()
        self._read_at: float | None = None
        self._vlans_at: float | None = None

    # ---- reading ---------------------------------------------------------

    async def _async_update_data(self) -> SwitchData:
        async with self._lock:
            try:
                return await self._read()
            except SwitchAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except SwitchError as err:
                raise UpdateFailed(str(err)) from err

    async def _read(self, *, vlans: bool = False) -> SwitchData:
        """Read the switch. VLANs change rarely and are read less often."""
        vlans = (
            vlans
            or self._vlans_at is None
            or monotonic() - self._vlans_at >= VLAN_INTERVAL
        )
        new = await self.client.fetch(vlans=vlans)
        now = monotonic()
        old = self.data
        if vlans:
            self._vlans_at = now
        elif old:
            new.vlans = old.vlans
            for number, port in new.ports.items():
                if before := old.ports.get(number):
                    port.untagged_vlan = before.untagged_vlan
                    port.tagged_vlans = before.tagged_vlans
        if old and self._read_at is not None and (elapsed := now - self._read_at) > 0:
            for number, port in new.ports.items():
                if before := old.ports.get(number):
                    port.rx_rate = _rate(before.rx_bytes, port.rx_bytes, elapsed)
                    port.tx_rate = _rate(before.tx_bytes, port.tx_bytes, elapsed)
        self._read_at = now
        if new.uptime is not None:
            boot = dt_util.utcnow().replace(microsecond=0) - timedelta(
                seconds=new.uptime
            )
            # Small jumps come from rounding, not from a restart.
            if self.boot_time is None or abs(boot - self.boot_time) > timedelta(
                minutes=2
            ):
                self.boot_time = boot
        return new

    # ---- changing --------------------------------------------------------

    async def _fresh(self) -> SwitchData:
        """Read the current state so that a change never relies on old values."""
        self.data = await self._read(vlans=True)
        if self.data.vlans is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="vlan_disabled"
            )
        return self.data

    async def _change(self, action) -> None:
        async with self._lock:
            try:
                await action()
            except SwitchAuthError as err:
                self.config_entry.async_start_reauth(self.hass)
                raise HomeAssistantError(str(err)) from err
            except SwitchError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="write_failed",
                    translation_placeholders={"error": str(err)},
                ) from err
            finally:
                data = self.data
        self.async_set_updated_data(data)

    async def async_set_port_vlan(
        self, number: int, untagged: int, tagged: frozenset[int] | None
    ) -> None:
        """Assign a port. ``tagged=None`` keeps the tagged VLANs of the port."""

        async def action() -> None:
            data = await self._fresh()
            port = data.ports.get(number)
            if port is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="unknown_port",
                    translation_placeholders={"port": str(number)},
                )
            want = (port.tagged_vlans if tagged is None else tagged) - {untagged}
            if missing := sorted({untagged, *want} - set(data.vlans)):
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="unknown_vlan",
                    translation_placeholders={"vlan": ", ".join(map(str, missing))},
                )
            if port.untagged_vlan == untagged and port.tagged_vlans == want:
                return
            await self.client.set_port_vlan(port, untagged, want)
            self.data = await self._read(vlans=True)
            result = self.data.ports[number]
            if result.untagged_vlan != untagged or result.tagged_vlans != want:
                raise SwitchError(
                    f"port {number} is now untagged {result.untagged_vlan}, "
                    f"tagged {sorted(result.tagged_vlans)}"
                )

        await self._change(action)

    async def async_create_vlan(
        self, vlan_id: int, name: str, ports: frozenset[int]
    ) -> None:
        """Create a VLAN and add the given ports tagged."""

        async def action() -> None:
            data = await self._fresh()
            if vlan_id in data.vlans:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="vlan_exists",
                    translation_placeholders={"vlan": str(vlan_id)},
                )
            if unknown := sorted(ports - set(data.ports)):
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="unknown_port",
                    translation_placeholders={"port": ", ".join(map(str, unknown))},
                )
            if self.client.NEEDS_MEMBER and not ports:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="port_needed"
                )
            await self.client.create_vlan(vlan_id, name, ports)
            self.data = await self._read(vlans=True)
            if vlan_id not in (self.data.vlans or {}):
                raise SwitchError(f"VLAN {vlan_id} was not created{self.client.hint}")
            for number in sorted(ports):
                port = self.data.ports[number]
                if vlan_id not in port.tagged_vlans:
                    await self.client.set_port_vlan(
                        port, port.untagged_vlan, port.tagged_vlans | {vlan_id}
                    )
            if ports:
                self.data = await self._read(vlans=True)
            if missing := [
                str(number)
                for number in sorted(ports)
                if vlan_id not in self.data.ports[number].tagged_vlans
            ]:
                raise SwitchError(f"VLAN {vlan_id} is missing on {', '.join(missing)}")

        await self._change(action)

    async def async_delete_vlan(self, vlan_id: int) -> None:
        """Delete a VLAN that no port uses."""

        async def action() -> None:
            data = await self._fresh()
            if vlan_id == 1 or vlan_id not in data.vlans:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="unknown_vlan",
                    translation_placeholders={"vlan": str(vlan_id)},
                )
            used = [
                str(port.number)
                for port in data.ports.values()
                if vlan_id == port.untagged_vlan
                # There the last tagged port cannot leave a VLAN.
                or (vlan_id in port.tagged_vlans and not self.client.NEEDS_MEMBER)
            ]
            if used:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="vlan_in_use",
                    translation_placeholders={
                        "vlan": str(vlan_id),
                        "ports": ", ".join(used),
                    },
                )
            await self.client.delete_vlan(vlan_id)
            self.data = await self._read(vlans=True)
            if vlan_id in (self.data.vlans or {}):
                raise SwitchError(f"VLAN {vlan_id} was not deleted")

        await self._change(action)

    async def async_set_poe(self, number: int, on: bool) -> None:
        """Switch PoE of a port."""

        async def action() -> None:
            await self.client.set_poe(number, on)
            self.data = await self._read()
            if self.data.ports[number].poe_enabled is not on:
                raise SwitchError(f"PoE of port {number} did not change")

        await self._change(action)

    async def async_save(self) -> None:
        """Store the running configuration permanently."""
        await self._change(self.client.save)


def _rate(before: int | None, now: int | None, seconds: float) -> float | None:
    """Return Mbit/s, or None after a counter reset."""
    if before is None or now is None or now < before:
        return None
    return round((now - before) * 8 / seconds / 1_000_000, 3)
