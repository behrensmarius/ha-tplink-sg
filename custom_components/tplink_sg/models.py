"""Data model shared by the client and the entities."""

from __future__ import annotations

from dataclasses import dataclass, field


class SwitchError(Exception):
    """The switch could not be reached or sent an unexpected answer."""


class SwitchAuthError(SwitchError):
    """The switch rejected user name or password."""


class SwitchWriteError(SwitchError):
    """The switch did not take over a change."""


@dataclass
class Port:
    """One physical port."""

    number: int
    description: str = ""
    enabled: bool = True
    link: bool = False
    speed: int | None = None
    full_duplex: bool | None = None
    rx_bytes: int | None = None
    tx_bytes: int | None = None
    rx_packets: int | None = None
    tx_packets: int | None = None
    rx_rate: float | None = None
    tx_rate: float | None = None
    poe_enabled: bool | None = None
    poe_active: bool | None = None
    poe_power: float | None = None
    module_temperature: float | None = None
    untagged_vlan: int | None = None
    tagged_vlans: frozenset[int] = frozenset()


@dataclass
class SwitchData:
    """Everything known about a switch at one point in time."""

    unique_id: str
    name: str
    model: str
    firmware: str | None = None
    mac: str | None = None
    serial: str | None = None
    uptime: int | None = None
    cpu: float | None = None
    memory: float | None = None
    poe_power: float | None = None
    ports: dict[int, Port] = field(default_factory=dict)
    # VLAN id -> name. None means that 802.1Q VLANs are switched off.
    vlans: dict[int, str] | None = None


def vlan_label(vlan_id: int, name: str | None) -> str:
    """Return the text shown for a VLAN."""
    return f"VLAN {vlan_id} ({name})" if name else f"VLAN {vlan_id}"


def parse_vlan_list(text: str) -> frozenset[int]:
    """Parse lists such as ``1,10,99-100``."""
    result: set[int] = set()
    for part in text.replace("\u200b", "").split(","):
        first, _, last = part.strip().partition("-")
        if first.strip().isdigit():
            end = int(last) if last.strip().isdigit() else int(first)
            result.update(range(int(first), end + 1))
    return frozenset(result)
