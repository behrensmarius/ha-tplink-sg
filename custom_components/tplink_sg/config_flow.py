"""Setup dialog."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import SwitchClient
from .const import (
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .models import SwitchAuthError, SwitchData, SwitchError

_PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
_LOGIN = {
    vol.Required(CONF_USERNAME): TextSelector(),
    vol.Required(CONF_PASSWORD): _PASSWORD,
}


class SwitchConfigFlow(ConfigFlow, domain=DOMAIN):
    """Asks for address and login."""

    VERSION = 1

    async def _read(
        self, data: Mapping[str, Any], errors: dict[str, str]
    ) -> SwitchData | None:
        client = SwitchClient(
            data[CONF_HOST], data[CONF_USERNAME], data[CONF_PASSWORD]
        )
        try:
            return await client.fetch(vlans=False)
        except SwitchAuthError:
            errors["base"] = "invalid_auth"
        except SwitchError:
            errors["base"] = "cannot_connect"
        finally:
            await client.close()
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a switch."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_HOST] = _host(user_input[CONF_HOST])
            if data := await self._read(user_input, errors):
                await self.async_set_unique_id(data.unique_id)
                self._abort_if_unique_id_configured({CONF_HOST: user_input[CONF_HOST]})
                return self.async_create_entry(
                    title=data.name or data.model, data=user_input
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_HOST): TextSelector(), **_LOGIN}),
                user_input,
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change address or login."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_HOST] = _host(user_input[CONF_HOST])
            if data := await self._read(user_input, errors):
                await self.async_set_unique_id(data.unique_id)
                self._abort_if_unique_id_mismatch(reason="wrong_device")
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_HOST): TextSelector(), **_LOGIN}),
                user_input
                or {key: entry.data[key] for key in (CONF_HOST, CONF_USERNAME)},
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle a rejected login."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the login again."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            if data := await self._read({**entry.data, **user_input}, errors):
                await self.async_set_unique_id(data.unique_id)
                self._abort_if_unique_id_mismatch(reason="wrong_device")
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(_LOGIN), {CONF_USERNAME: entry.data[CONF_USERNAME]}
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options dialog."""
        return SwitchOptionsFlow()


class SwitchOptionsFlow(OptionsFlow):
    """Polling interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options."""
        if user_input is not None:
            user_input[CONF_SCAN_INTERVAL] = int(user_input[CONF_SCAN_INTERVAL])
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=15,
                            max=600,
                            step=5,
                            unit_of_measurement="s",
                            mode=NumberSelectorMode.BOX,
                        )
                    ),
                }
            ),
        )


def _host(value: str) -> str:
    return value.strip().removeprefix("http://").rstrip("/")
