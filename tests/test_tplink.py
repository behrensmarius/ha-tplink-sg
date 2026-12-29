"""Values that only this model delivers."""

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError


async def test_values(hass, entry, fake):
    """Ports and counters."""
    data = entry.runtime_data.data
    assert (data.name, data.model) == ("switch2", "TL-SG108PE 5.0")
    assert (data.ports[1].speed, data.ports[1].full_duplex) == (1000, True)
    assert (data.ports[2].speed, data.ports[2].full_duplex) == (10, False)
    assert data.ports[3].enabled is False
    assert (data.ports[4].tx_packets, data.ports[4].rx_packets) == (41, 42)
    assert data.ports[2].tagged_vlans == {20, 30}


async def test_empty_vlan(hass, entry, fake):
    """The switch refuses a VLAN without ports, so the action does too."""
    with pytest.raises(ServiceValidationError):
        await entry.runtime_data.async_create_vlan(400, "x", frozenset())
    assert 400 not in fake.vlans


async def test_last_port(hass, entry, fake):
    """The last port of a VLAN stays, and nothing is changed halfway."""
    before = fake.assignment()
    with pytest.raises(HomeAssistantError, match="last port of VLAN 10"):
        await entry.runtime_data.async_set_port_vlan(2, 20, frozenset())
    assert fake.assignment() == before


async def test_vlan_disabled(hass, entry, fake):
    """Without 802.1Q there is nothing to select."""
    fake.enabled = 0
    with pytest.raises(ServiceValidationError):
        await entry.runtime_data.async_set_port_vlan(3, 30, None)
    assert fake.assignment()[3] == (20, set())
    assert entry.runtime_data.data.vlans is None
