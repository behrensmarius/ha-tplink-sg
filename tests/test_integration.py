"""The integration inside Home Assistant."""

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.tplink_sg.const import DOMAIN
from custom_components.tplink_sg.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .fake import PASSWORD, USER, FakeSwitch

# In the simulated switch: port 3 has no link and is untagged in VLAN 20,
# port 1 has a link and is untagged in VLAN 1.


def _entity(hass, platform, key):
    result = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{FakeSwitch.UNIQUE_ID}_{key}"
    )
    assert result, key
    return result


def _device(hass):
    return (
        dr.async_get(hass).async_get_device({(DOMAIN, FakeSwitch.UNIQUE_ID)}).id
    )


async def _call(hass, action, /, **data):
    await hass.services.async_call(
        DOMAIN, action, {"device_id": _device(hass), **data}, blocking=True
    )


async def test_states(hass, entry):
    """Links and VLANs arrive as states."""
    assert hass.states.get(_entity(hass, "binary_sensor", "port_1_link")).state == "on"
    assert hass.states.get(_entity(hass, "binary_sensor", "port_3_link")).state == "off"
    state = hass.states.get(_entity(hass, "select", "port_3_untagged_vlan"))
    assert state.state == "VLAN 20 (iot)"
    assert "VLAN 30 (guest)" in state.attributes["options"]


async def test_select_changes_vlan(hass, entry, fake):
    """The selector moves the port."""
    entity = _entity(hass, "select", "port_3_untagged_vlan")
    others = {n: p for n, p in fake.assignment().items() if n != 3}
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": entity, "option": "VLAN 30 (guest)"},
        blocking=True,
    )
    assert hass.states.get(entity).state == "VLAN 30 (guest)"
    assert fake.assignment()[3] == (30, set())
    assert {n: p for n, p in fake.assignment().items() if n != 3} == others


async def test_connected_port_can_be_changed(hass, entry, fake):
    """There is no lock for ports in use."""
    await _call(hass, "set_port_vlan", port=1, untagged_vlan=30, tagged_vlans=[20])
    assert fake.assignment()[1] == (30, {20})


async def test_tagged_and_back(hass, entry, fake):
    """Tagged VLANs are added and removed again."""
    before = fake.assignment()
    await _call(
        hass, "set_port_vlan", port=3, untagged_vlan=30, tagged_vlans=["1", "20"]
    )
    assert fake.assignment()[3] == (30, {1, 20})
    await _call(hass, "set_port_vlan", port=3, untagged_vlan=20)
    assert fake.assignment() == before


async def test_create_and_delete(hass, entry, fake):
    """A VLAN can be created and deleted."""
    await _call(hass, "create_vlan", vlan_id=400, name="test", tagged_ports=["3"])
    assert fake.vlans[400] == "test"
    assert fake.assignment()[3] == (20, {400})
    with pytest.raises(ServiceValidationError):
        await _call(hass, "create_vlan", vlan_id=400)
    if not entry.runtime_data.client.NEEDS_MEMBER:
        with pytest.raises(ServiceValidationError):
            await _call(hass, "delete_vlan", vlan_id=400)
        await _call(hass, "set_port_vlan", port=3, untagged_vlan=20)
    await _call(hass, "delete_vlan", vlan_id=400)
    assert 400 not in fake.vlans


async def test_refused(hass, entry, fake):
    """Impossible changes never reach the switch."""
    before = fake.assignment()
    for name, data in (
        ("set_port_vlan", {"port": 3, "untagged_vlan": 77}),
        ("set_port_vlan", {"port": 99, "untagged_vlan": 1}),
        ("create_vlan", {"vlan_id": 400, "tagged_ports": [99]}),
        ("delete_vlan", {"vlan_id": 20}),
        ("delete_vlan", {"vlan_id": 1}),
    ):
        with pytest.raises(ServiceValidationError):
            await _call(hass, name, **data)
    assert fake.assignment() == before


async def test_ignored_change_is_reported(hass, entry, fake):
    """A change that the switch ignores is an error."""
    fake.ignore_writes = True
    with pytest.raises(HomeAssistantError):
        await _call(hass, "set_port_vlan", port=3, untagged_vlan=30)
    state = hass.states.get(_entity(hass, "select", "port_3_untagged_vlan"))
    assert state.state == "VLAN 20 (iot)"


async def test_session_expires(hass, entry, fake):
    """The client logs in again by itself."""
    fake.sessions.clear()
    await entry.runtime_data.async_refresh()
    assert entry.runtime_data.last_update_success


async def test_unreachable(hass, entry, fake):
    """An error makes the entities unavailable."""
    fake.broken = True
    await entry.runtime_data.async_refresh()
    entity = _entity(hass, "binary_sensor", "port_1_link")
    assert hass.states.get(entity).state == "unavailable"
    fake.broken = False
    await entry.runtime_data.async_refresh()
    assert hass.states.get(entity).state == "on"


async def test_diagnostics(hass, entry):
    """Diagnostics contain no secrets."""
    text = str(await async_get_config_entry_diagnostics(hass, entry))
    assert PASSWORD not in text
    assert FakeSwitch.UNIQUE_ID not in text


async def test_setup_dialog(hass, fake):
    """The dialog rejects a wrong password and then creates the entry."""
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    data = {"host": f"http://{fake.host}/", "username": USER, "password": "falsch"}
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], data)
    assert flow["errors"] == {"base": "invalid_auth"}
    flow = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {**data, "password": PASSWORD}
    )
    assert flow["type"] == "create_entry"
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.state is ConfigEntryState.LOADED
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        flow["flow_id"], {"scan_interval": 60}
    )
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval.total_seconds() == 60
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_password_changed(hass, entry, fake):
    """A new password on the switch starts the login dialog."""
    fake.password = "neu"
    fake.sessions.clear()
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert [flow["step_id"] for flow in flows] == ["reauth_confirm"]
    flow = await hass.config_entries.flow.async_configure(
        flows[0]["flow_id"], {"username": USER, "password": "neu"}
    )
    assert flow["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
