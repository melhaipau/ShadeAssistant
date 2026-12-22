"""SpotTube: YouTube Music for Home Assistant speakers."""
from __future__ import annotations

from pathlib import Path

import voluptuous as vol
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CARD_URL, CONF_URL, DOMAIN

PLATFORMS = [Platform.MEDIA_PLAYER, Platform.BUTTON]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    data = hass.data.setdefault(DOMAIN, {"urls": {}, "card": False})
    data["urls"][entry.entry_id] = entry.data[CONF_URL]

    if not data["card"]:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(CARD_URL, str(Path(__file__).parent / "www" / "shadetube-card.js"), False)]
        )
        add_extra_js_url(hass, CARD_URL)
        data["card"] = True

    async def _search(call: ServiceCall) -> dict:
        urls = list(hass.data[DOMAIN]["urls"].values())
        if not urls:
            raise HomeAssistantError("SpotTube is not configured")
        session = async_get_clientsession(hass)
        try:
            async with session.get(
                f"{urls[0]}/api/search", params={"q": call.data["query"], "limit": 15}
            ) as resp:
                resp.raise_for_status()
                return {"results": (await resp.json())["songs"]}
        except Exception as err:
            raise HomeAssistantError(f"SpotTube search failed: {err}") from err

    if not hass.services.has_service(DOMAIN, "search"):
        hass.services.async_register(
            DOMAIN, "search", _search,
            schema=vol.Schema({vol.Required("query"): str}),
            supports_response=SupportsResponse.ONLY,
        )

    async def _stop_all(call: ServiceCall) -> None:
        urls = list(hass.data[DOMAIN]["urls"].values())
        if not urls:
            raise HomeAssistantError("SpotTube is not configured")
        try:
            async with async_get_clientsession(hass).post(f"{urls[0]}/api/stop_all") as resp:
                resp.raise_for_status()
        except Exception as err:
            raise HomeAssistantError(f"SpotTube couldn't stop everything: {err}") from err

    if not hass.services.has_service(DOMAIN, "stop_all"):
        hass.services.async_register(DOMAIN, "stop_all", _stop_all, schema=vol.Schema({}))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data[DOMAIN]["urls"].pop(entry.entry_id, None)
    return ok
