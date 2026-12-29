"""Fixtures: a small web server that behaves like the switch."""

import pytest
from aiohttp.test_utils import TestServer
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.tplink_sg.const import DOMAIN

from .fake import PASSWORD, USER, FakeSwitch


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    """Load the integration from this repository."""


@pytest.fixture
async def fake(socket_enabled):
    """Run the simulated switch."""
    switch = FakeSwitch()
    server = TestServer(switch.app())
    await server.start_server()
    switch.host = f"127.0.0.1:{server.port}"
    yield switch
    await server.close()


@pytest.fixture
async def entry(hass, fake):
    """Set the integration up."""
    config = MockConfigEntry(
        domain=DOMAIN,
        title="Test",
        unique_id=FakeSwitch.UNIQUE_ID,
        data={"host": fake.host, "username": USER, "password": PASSWORD},
    )
    config.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config.entry_id)
    await hass.async_block_till_done()
    yield config
    await hass.config_entries.async_unload(config.entry_id)
