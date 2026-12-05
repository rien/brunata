"""Config flow for Brunata."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import BrunataAuthError, BrunataClient, BrunataError
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): TextSelector(
            TextSelectorConfig(type=TextSelectorType.TEXT, autocomplete="username")
        ),
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(
                type=TextSelectorType.PASSWORD, autocomplete="current-password"
            )
        ),
    }
)


class BrunataConfigFlow(ConfigFlow, domain=DOMAIN):
    """Log in to Brunata Online."""

    VERSION = 1

    async def _validate(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> str | None:
        """Log in and return the consumer id, or fill errors."""
        client = BrunataClient(
            async_get_clientsession(self.hass),
            user_input[CONF_USERNAME],
            user_input[CONF_PASSWORD],
        )
        try:
            await client.login()
            user = await client.get_user()
        except BrunataAuthError as err:
            _LOGGER.debug("Login refused: %s", err)
            errors["base"] = "invalid_auth"
        except BrunataError:
            _LOGGER.exception("Cannot connect to Brunata")
            errors["base"] = "cannot_connect"
        else:
            return str(user["consumerId"])
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the Brunata Online credentials."""
        errors: dict[str, str] = {}
        if user_input is not None:
            consumer_id = await self._validate(user_input, errors)
            if consumer_id is not None:
                await self.async_set_unique_id(consumer_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user_input[CONF_USERNAME], data=user_input
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start a new login after Brunata refused the stored credentials."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the Brunata Online credentials again."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            consumer_id = await self._validate(user_input, errors)
            if consumer_id is not None:
                await self.async_set_unique_id(consumer_id)
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(entry, data=user_input)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(
                USER_SCHEMA, user_input or {CONF_USERNAME: entry.data[CONF_USERNAME]}
            ),
            errors=errors,
        )
