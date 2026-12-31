"""Party mode: lets guests add songs to the queue from their own phones by scanning a QR code.

Guests only ever reach a few things (see the /api/guest endpoints in main.py): search, see what's playing and next, and add a song.
This module holds the settings, the secret in the QR code and the rules that stop one person filling the queue."""
from __future__ import annotations

import json
import re
import secrets
import time

DEFAULTS = {
    "enabled": False,
    "token": "",
    "entity_id": "",     # the speaker guests' songs go to
    "per_guest": 3,      # songs one guest may add ...
    "window_min": 10,    # ... in this many minutes
    "max_queue": 30,     # guests can't add when the queue is this long
    "max_minutes": 10,   # longest song a guest may add (0 = no limit)
}
LIMITS = {"per_guest": (1, 50), "window_min": (1, 240), "max_queue": (1, 200), "max_minutes": (0, 60)}
THUMB_HOSTS = ("ytimg.com", "googleusercontent.com", "ggpht.com")
ID_OK = re.compile(r"^[\w-]{11}$")


def clean_text(value, n: int) -> str:
    return re.sub(r"[\x00-\x1f\x7f<>]", "", str(value or "")).strip()[:n]


class Party:
    def __init__(self, path: str):
        self.path = path
        self.cfg = dict(DEFAULTS)
        self.guests: dict[str, dict] = {}   # guest id -> {"name", "adds": [times]}
        self.ips: dict[str, list[float]] = {}
        self.searches: dict[str, list[float]] = {}
        self.load()

    # ---- settings ----
    def load(self) -> None:
        try:
            with open(self.path) as f:
                self.cfg.update({k: v for k, v in json.load(f).items() if k in DEFAULTS})
        except Exception:
            pass
        if not self.cfg["token"]:
            self.cfg["token"] = secrets.token_urlsafe(12)
            self.save()

    def save(self) -> None:
        try:
            with open(self.path, "w") as f:
                json.dump(self.cfg, f)
        except OSError:
            pass

    def update(self, changes: dict) -> None:
        for k, v in changes.items():
            if k not in DEFAULTS or k == "token" or v is None:
                continue
            if k == "enabled":
                self.cfg[k] = bool(v)
            elif k == "entity_id":
                self.cfg[k] = str(v)
            else:
                lo, hi = LIMITS[k]
                self.cfg[k] = max(lo, min(hi, int(v)))
        self.save()

    def reset_token(self) -> None:
        self.cfg["token"] = secrets.token_urlsafe(12)
        self.guests.clear(); self.ips.clear()
        self.save()

    def token_ok(self, t: str | None) -> bool:
        return bool(t) and secrets.compare_digest(str(t), self.cfg["token"])

    # ---- rules ----
    @staticmethod
    def _recent(times: list[float], window: float, now: float) -> list[float]:
        return [x for x in times if now - x < window]

    def allowance(self, gid: str, ip: str, now: float | None = None) -> tuple[int, int]:
        """(songs this guest may still add, seconds until they may add another if none left)"""
        now = time.time() if now is None else now
        win = self.cfg["window_min"] * 60
        mine = self._recent(self.guests.get(gid, {}).get("adds", []), win, now)
        theirs = self._recent(self.ips.get(ip, []), win, now)
        left = min(self.cfg["per_guest"] - len(mine), self.cfg["per_guest"] * 2 - len(theirs))  # a shared address gets double
        if left > 0:
            return left, 0
        oldest = min((mine[0] if len(mine) >= self.cfg["per_guest"] else now), (theirs[0] if theirs and len(theirs) >= self.cfg["per_guest"] * 2 else now))
        return 0, max(1, int(win - (now - oldest)))

    def record_add(self, gid: str, name: str, ip: str, now: float | None = None) -> None:
        now = time.time() if now is None else now
        g = self.guests.setdefault(gid, {"name": name, "adds": []})
        g["name"] = name
        g["adds"] = self._recent(g["adds"], 3600 * 4, now) + [now]
        self.ips[ip] = self._recent(self.ips.get(ip, []), 3600 * 4, now) + [now]
        if len(self.guests) > 500:
            self.guests.pop(next(iter(self.guests)))

    def search_ok(self, key: str, now: float | None = None) -> bool:
        """At most 20 searches a minute per guest."""
        now = time.time() if now is None else now
        recent = self._recent(self.searches.get(key, []), 60, now)
        if len(recent) >= 20:
            self.searches[key] = recent
            return False
        self.searches[key] = recent + [now]
        return True

    def guest_list(self) -> list[dict]:
        return sorted(({"name": g["name"], "adds": len(g["adds"])} for g in self.guests.values()), key=lambda x: -x["adds"])


def safe_track(raw: dict, by: str) -> dict | None:
    """Rebuild a track from what a guest's phone sent, keeping only what we trust."""
    vid = str((raw or {}).get("id") or "")
    if not ID_OK.match(vid):
        return None
    thumb = str(raw.get("thumb") or "")
    host = thumb.split("/")[2].lower() if thumb.startswith("https://") and thumb.count("/") >= 3 else ""
    if not any(host == h or host.endswith("." + h) for h in THUMB_HOSTS):
        thumb = None
    try:
        dur = int(raw.get("duration")) if raw.get("duration") is not None else None
    except (TypeError, ValueError):
        dur = None
    if dur is not None:
        dur = max(10, min(3600, dur))
    return {"id": vid, "title": clean_text(raw.get("title"), 200) or "Unknown", "artist": clean_text(raw.get("artist"), 200),
            "album": clean_text(raw.get("album"), 200) or None, "duration": dur, "thumb": thumb, "by": by}
