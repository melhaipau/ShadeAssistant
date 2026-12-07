from __future__ import annotations

import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_PLAYER, CONF_URL, DOMAIN


class ShadeTubeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            url = user_input[CONF_URL].rstrip("/")
            try:
                async with async_get_clientsession(self.hass).get(
                    f"{url}/api/health", timeout=aiohttp.ClientTimeout(total=8)
                ) as resp:
                    resp.raise_for_status()
            except Exception:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="ShadeTube", data={CONF_URL: url, CONF_PLAYER: user_input[CONF_PLAYER]}
                )
        schema = vol.Schema({
            vol.Required(CONF_URL, default="http://homeassistant.local:8099"): str,
            vol.Required(CONF_PLAYER): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="media_player")
            ),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
