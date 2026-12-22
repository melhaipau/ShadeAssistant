"""A button that stops every speaker playing SpotTube and clears all queues."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    add([StopAllButton(hass, entry)])


class StopAllButton(ButtonEntity):
    _attr_has_entity_name = True
    _attr_name = "Stop and clear all speakers"
    _attr_icon = "mdi:stop-circle"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self._attr_unique_id = f"{entry.entry_id}_stop_all"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name="SpotTube", manufacturer="SpotTube")

    async def async_press(self) -> None:
        await self.hass.services.async_call(DOMAIN, "stop_all", {}, blocking=True)
