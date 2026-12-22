"""A queue-aware media player that plays YouTube Music on another media_player."""
from __future__ import annotations

import time
from typing import Any

from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import CONF_PLAYER, CONF_URL, DOMAIN

FEATURES = (
    MediaPlayerEntityFeature.PLAY
    | MediaPlayerEntityFeature.PAUSE
    | MediaPlayerEntityFeature.STOP
    | MediaPlayerEntityFeature.NEXT_TRACK
    | MediaPlayerEntityFeature.PREVIOUS_TRACK
    | MediaPlayerEntityFeature.VOLUME_SET
    | MediaPlayerEntityFeature.VOLUME_MUTE
    | MediaPlayerEntityFeature.PLAY_MEDIA
)
STATE_MAP = {
    "playing": MediaPlayerState.PLAYING,
    "paused": MediaPlayerState.PAUSED,
    "idle": MediaPlayerState.IDLE,
    "buffering": MediaPlayerState.BUFFERING,
    "on": MediaPlayerState.ON,
    "off": MediaPlayerState.OFF,
    "standby": MediaPlayerState.STANDBY,
}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    add([ShadeTubePlayer(hass, entry)])


class ShadeTubePlayer(MediaPlayerEntity):
    _attr_has_entity_name = True
    _attr_name = None  # the entity takes the device's name, "SpotTube"
    _attr_should_poll = False
    _attr_supported_features = FEATURES

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name="SpotTube", manufacturer="SpotTube")
        self._url = entry.data[CONF_URL]
        self._target = entry.data[CONF_PLAYER]
        self._queue: list[dict] = []
        self._history: list[dict] = []
        self._current: dict | None = None
        self._started = 0.0

    # ---- wiring ----
    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_track_state_change_event(self.hass, [self._target], self._target_changed)
        )

    def _tgt(self):
        return self.hass.states.get(self._target)

    @callback
    def _target_changed(self, event) -> None:
        old, new = event.data.get("old_state"), event.data.get("new_state")
        if (
            self._current and old and new
            and old.state == "playing" and new.state in ("idle", "off")
            and self._near_end(old)
        ):
            self.hass.async_create_task(self.async_media_next_track())
        self.async_write_ha_state()

    def _near_end(self, old) -> bool:
        dur = self._current.get("duration") or old.attributes.get("media_duration")
        if not dur:
            return False
        pos = old.attributes.get("media_position")
        upd = old.attributes.get("media_position_updated_at")
        if isinstance(upd, str):
            upd = dt_util.parse_datetime(upd)
        if pos is not None and upd is not None:
            pos += (dt_util.utcnow() - upd).total_seconds()
        else:
            pos = time.monotonic() - self._started
        return pos >= dur - 10

    # ---- state mirrored from the speaker ----
    @property
    def available(self) -> bool:
        s = self._tgt()
        return s is not None and s.state != "unavailable"

    @property
    def state(self):
        s = self._tgt()
        return STATE_MAP.get(s.state) if s else None

    @property
    def volume_level(self):
        s = self._tgt()
        return s.attributes.get("volume_level") if s else None

    @property
    def is_volume_muted(self):
        s = self._tgt()
        return s.attributes.get("is_volume_muted") if s else None

    @property
    def media_position(self):
        s = self._tgt()
        return s.attributes.get("media_position") if s else None

    @property
    def media_position_updated_at(self):
        s = self._tgt()
        return s.attributes.get("media_position_updated_at") if s else None

    # ---- what we are playing ----
    @property
    def media_title(self):
        return self._current and self._current.get("title")

    @property
    def media_artist(self):
        return self._current and self._current.get("artist")

    @property
    def media_album_name(self):
        return self._current and self._current.get("album")

    @property
    def media_duration(self):
        return self._current and self._current.get("duration")

    @property
    def media_image_url(self):
        return self._current and self._current.get("thumb")

    @property
    def media_image_remotely_accessible(self) -> bool:
        return True

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "target_player": self._target,
            "queue": [f"{t.get('artist','')} – {t.get('title','')}" for t in self._queue],
        }

    # ---- helpers ----
    async def _call(self, service: str, **data) -> None:
        await self.hass.services.async_call(
            "media_player", service, {"entity_id": self._target, **data}, blocking=True
        )

    async def _search(self, query: str) -> list[dict]:
        try:
            async with async_get_clientsession(self.hass).get(
                f"{self._url}/api/search", params={"q": query, "limit": 5}
            ) as resp:
                resp.raise_for_status()
                return (await resp.json())["songs"]
        except Exception as err:
            raise HomeAssistantError(f"SpotTube search failed: {err}") from err

    async def _play(self, track: dict) -> None:
        self._current = track
        self._started = time.monotonic()
        extra: dict[str, Any] = {"title": track.get("title")}
        if track.get("thumb"):
            extra["thumb"] = track["thumb"]
            extra["metadata"] = {
                "metadataType": 3,
                "title": track.get("title"),
                "artist": track.get("artist"),
                "albumName": track.get("album"),
                "images": [{"url": track["thumb"]}],
            }
        await self._call(
            "play_media",
            media_content_id=f"{self._url}/api/audio/{track['id']}",
            media_content_type="music",
            extra=extra,
        )
        self.async_write_ha_state()

    # ---- entity commands ----
    async def async_play_media(self, media_type: str, media_id: str, **kwargs: Any) -> None:
        extra = kwargs.get("extra") or {}
        if media_id.startswith("ytm:"):
            vid = media_id[4:]
            track = {
                "id": vid,
                "title": extra.get("title") or vid,
                "artist": extra.get("artist"),
                "album": extra.get("album"),
                "duration": extra.get("duration"),
                "thumb": extra.get("thumb"),
            }
        else:
            found = await self._search(media_id)
            if not found:
                raise HomeAssistantError(f"No results for '{media_id}'")
            track = found[0]

        mode = kwargs.get("enqueue")
        if mode == "add":
            self._queue.append(track)
            if not self._current:
                await self.async_media_next_track()
            else:
                self.async_write_ha_state()
        elif mode == "next":
            self._queue.insert(0, track)
            self.async_write_ha_state()
        else:
            if self._current:
                self._history.append(self._current)
            await self._play(track)

    async def async_media_next_track(self) -> None:
        if self._current:
            self._history.append(self._current)
        if self._queue:
            await self._play(self._queue.pop(0))
        else:
            self._current = None
            await self._call("media_stop")
            self.async_write_ha_state()

    async def async_media_previous_track(self) -> None:
        if not self._history:
            return
        if self._current:
            self._queue.insert(0, self._current)
        await self._play(self._history.pop())

    async def async_media_play(self) -> None:
        await self._call("media_play")

    async def async_media_pause(self) -> None:
        await self._call("media_pause")

    async def async_media_stop(self) -> None:
        self._current = None
        self._queue.clear()
        await self._call("media_stop")
        self.async_write_ha_state()

    async def async_set_volume_level(self, volume: float) -> None:
        await self._call("volume_set", volume_level=volume)

    async def async_mute_volume(self, mute: bool) -> None:
        await self._call("volume_mute", is_volume_muted=mute)
