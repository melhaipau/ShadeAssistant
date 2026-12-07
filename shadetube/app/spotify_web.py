"""Spotify through the web player's own channel: no developer app, no Premium.

A Python port of the approach in ShadeTube's src/spotify (Auth.cpp, Totp.cpp, HashRegistry.cpp, SpotifyApi.cpp):

  sp_dc cookie  ->  TOTP-signed request to open.spotify.com/api/token  ->  web-player Bearer token
  Bearer token  ->  Pathfinder GraphQL (api-partner.spotify.com) using persisted-query hashes

Spotify does not offer this publicly. It can change without notice, and it is against Spotify's terms.
The sp_dc cookie is a login for your account: it is stored only in the app's private /data folder.
"""
import asyncio
import hashlib
import hmac
import html as html_lib
import json
import os
import re
import struct
import time

import httpx

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/137.0.0.0 Safari/537.36")
# The TOTP secret rotates. ShadeTube reads the current one from its maintainer's gist and keeps this as a fallback.
NUANCE_URL = "https://gist.githubusercontent.com/raw/22ed9c6ba463899e933427f7de1f0eef/nuances.json"
FALLBACK_NUANCE = (61, "GM3TMMJTGYZTQNZVGM4DINJZHA4TGOBYGMZTCMRTGEYDSMJRHE4TEOBUG4YTCMRUGQ4DQOJUGQYTAMRRGA2TCMJSHE3TCMBY")
SERVER_TIME_URL = "https://open.spotify.com/api/server-time"
TOKEN_URL = "https://open.spotify.com/api/token"
PATHFINDER = "https://api-partner.spotify.com/pathfinder/v2/query"
WEB_PLAYER = "https://open.spotify.com/"
COMMUNITY_REGISTRY = "https://raw.githubusercontent.com/Jigen-Ohtsusuki/spotify-gql-registry/main/hashes.json"

# Persisted-query hashes ShadeTube 0.12 was verified with. Spotify retires them now and then; query() learns new ones.
BUILTIN_HASHES = {
    "profileAttributes": "08ffb4730af3746e04a8301396f20875dbbce10c75243803091a9274eacc8ac0",
    "libraryV3": "390c78e5b951029bad359785e69b07b536a509c581cbcd0aded5e5067f187455",
    "fetchPlaylist": "243c0ba2736f16da721e3a227004bbcdb8df6c846f198bd478172e00aa1faf42",
    "fetchLibraryTracks": "087278b20b743578a6262c2b0b4bcd20d879c503cc359a2285baf083ef944240",
    "getAlbum": "6a74b456cd1735c9193d9e8ec8cc5184cad7ce13572210315229db3975964361",
    "home": "76243c78b0e20ecdbe41b794dec8cbe73f75e585b0a7201b8d2e84578412847a",
}
HEAL_INTERVAL = 600  # seconds between web-player scans for the same operation


class AuthError(Exception):
    """No token could be had. `refused`: Spotify turned the cookie down (sign in again)."""

    def __init__(self, msg: str, refused: bool = False, status: int = 0):
        super().__init__(msg)
        self.refused, self.status = refused, status


class ApiError(Exception):
    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status = status


# ───────────────────────── pure helpers ─────────────────────────
def parse_sp_dc(pasted: str) -> str:
    """The sp_dc value in what the user pasted: bare value, 'sp_dc=<v>', a Cookie header or a cookies.txt line."""
    v = pasted.lstrip(" \t\r\n\"'").rstrip(" \t\r\n\"';")
    i = v.find("sp_dc")
    if i != -1:
        v = v[i + 5:].lstrip(" \t\r\n\"'=")
        v = re.match(r"[^\s\"';,]*", v).group(0)
    if len(v) < 40:
        return ""
    if any(ord(c) <= 0x20 or ord(c) >= 0x7F or c in "\"',;\\" for c in v):
        return ""
    return v


def b32decode(s: str) -> bytes:
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
    out, buf, bits = bytearray(), 0, 0
    for c in s.upper():
        idx = alphabet.find(c)
        if idx < 0:
            continue
        buf = (buf << 5) | idx
        bits += 5
        if bits >= 8:
            bits -= 8
            out.append((buf >> bits) & 0xFF)
            buf &= (1 << bits) - 1
    return bytes(out)


def totp(secret_b32: str, unix_seconds: int, digits: int = 6, period: int = 30) -> str:
    """RFC 6238 (HMAC-SHA1). `unix_seconds` must be Spotify's server time."""
    mac = hmac.new(b32decode(secret_b32), struct.pack(">Q", int(unix_seconds) // period), hashlib.sha1).digest()
    off = mac[-1] & 0x0F
    code = (struct.unpack(">I", mac[off:off + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


def extract_persisted_ops(js: str) -> dict[str, str]:
    """Every `"<op>","query"|"mutation","<sha256>"` in a web-player bundle. The first hash for a name wins."""
    out: dict[str, str] = {}
    for m in re.finditer(r'"([A-Za-z0-9_]+)","(?:query|mutation)","([0-9a-f]{64})"', js):
        out.setdefault(m.group(1), m.group(2))
    return out


def find_bundle_urls(html: str) -> list[str]:
    urls: list[str] = []
    for m in re.finditer(r'(https://open\.spotifycdn\.com)?/cdn/build/web-player/(web-player\.[\w.~-]+\.js)', html):
        u = f"https://open.spotifycdn.com/cdn/build/web-player/{m.group(2)}"
        if u not in urls:
            urls.append(u)
    return urls


def is_hash_rejected(status: int, body: str) -> bool:
    b = body.lower()
    return status == 412 or "invalid query hash" in b or "persistedquerynotfound" in b or "persisted query not found" in b


def pick_image(sources, target: int = 300) -> str | None:
    imgs = [s for s in (sources or []) if isinstance(s, dict) and s.get("url")]
    if not imgs:
        return None
    return min(imgs, key=lambda s: abs((s.get("width") or 640) - target))["url"]


def _artists(node) -> str:
    items = node.get("items") if isinstance(node, dict) else node
    names = []
    for a in items or []:
        d = (a.get("data") if isinstance(a, dict) and isinstance(a.get("data"), dict) else a) or {}
        n = (d.get("profile") or {}).get("name") or d.get("name")
        if n:
            names.append(n)
    return ", ".join(names)


def parse_track(d: dict | None, album_name: str | None = None, album_img: str | None = None) -> dict | None:
    if not isinstance(d, dict) or not d.get("name"):
        return None
    if d.get("__typename") not in (None, "Track"):
        return None  # episodes, unavailable items
    dur = (d.get("trackDuration") or d.get("duration") or {}).get("totalMilliseconds")
    alb = d.get("albumOfTrack") or {}
    return {
        "title": d["name"],
        "artist": _artists(d.get("artists")) or _artists(alb.get("artists")),
        "album": alb.get("name") or album_name,
        "duration": int(dur // 1000) if dur else None,
        "thumb": pick_image((alb.get("coverArt") or {}).get("sources")) or album_img,
    }


def last_segment(uri: str) -> str:
    return uri.rsplit(":", 1)[-1]


def plain_text(markup: str) -> str:
    """Playlist descriptions carry HTML; cards want one plain line."""
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]*>", "", markup or ""))).strip()


def label_text(j) -> str:
    """{transformedLabel | text | translatedBaseText} or a plain string. A template-only text ("Made For {0}") is useless."""
    if isinstance(j, str):
        return j
    if not isinstance(j, dict):
        return ""
    s = j.get("transformedLabel") or j.get("text") or ""
    if not s:
        s = j.get("translatedBaseText") or ""
        if "{" in s:
            s = ""
    return s


def is_liked_uri(uri: str) -> bool:
    # Liked Songs shows up in the home feed as an untyped "spotify:user:<name|@>:collection" entry.
    return uri == "spotify:collection:tracks" or (uri.startswith("spotify:user:") and uri.endswith(":collection"))


def home_card(item: dict) -> dict | None:
    """One shelf item -> a playlist/album card. Podcasts, episodes, artists, tracks etc. are skipped."""
    content = item.get("content") or {}
    d = content.get("data")
    uri = item.get("uri") or content.get("uri") or ""
    if is_liked_uri(uri) or (isinstance(d, dict) and is_liked_uri(d.get("uri") or "")):
        img = pick_image((((d or {}).get("image")) or {}).get("sources"))
        return {"kind": "liked", "id": "liked", "title": "Liked Songs", "subtitle": "Playlist", "image": img}
    if not isinstance(d, dict):
        return None
    tn = d.get("__typename") or (content.get("__typename") or "").replace("ResponseWrapper", "")
    uri = d.get("uri") or uri
    if not uri.startswith("spotify:") or not d.get("name"):
        return None
    if tn == "Playlist":
        srcs = (((d.get("images") or {}).get("items") or [{}])[0]).get("sources")
        owner = ((d.get("ownerV2") or {}).get("data") or {}).get("name")
        return {"kind": "playlist", "id": last_segment(uri), "title": d["name"],
                "subtitle": plain_text(d.get("description") or "") or owner or "Playlist", "image": pick_image(srcs)}
    if tn == "Album":
        return {"kind": "album", "id": last_segment(uri), "title": d["name"], "subtitle": _artists(d.get("artists")),
                "image": pick_image((d.get("coverArt") or {}).get("sources"))}
    return None


def parse_home(data: dict) -> list[dict]:
    sections = ((((data.get("home") or {}).get("sectionContainer") or {}).get("sections") or {}).get("items")) or []
    out = []
    for sec in sections:
        title = label_text((sec.get("data") or {}).get("title"))
        if not title:
            continue  # the untitled "shorts" grid only repeats other shelves
        items, seen = [], set()
        for it in ((sec.get("sectionItems") or {}).get("items")) or []:
            card = home_card(it)
            if card and (card["kind"], card["id"]) not in seen:
                seen.add((card["kind"], card["id"]))
                items.append(card)
        if items:
            out.append({"title": title, "items": items})
    return out


def library_variables(kind: str, offset: int = 0, flatten: bool = False) -> dict:
    return {
        "order": None, "textFilter": "",
        "features": ["LIKED_SONGS", "YOUR_EPISODES_V2", "PRERELEASES", "PRERELEASES_V2", "EVENTS"],
        "filters": [kind], "limit": 50, "offset": offset, "flatten": flatten,
        "expandedFolders": [], "folderUri": None, "includeFoldersWhenFlattening": True,
    }


# ───────────────────────── client ─────────────────────────
class SpotifyWeb:
    def __init__(self, path: str):
        self.path = path
        self.sp_dc = ""
        self.name = ""
        self.token = ""
        self.expires_ms = 0
        self.hashes = dict(BUILTIN_HASHES)
        self._nuance: tuple[int, str] | None = None
        self._token_lock = asyncio.Lock()
        self._heal_lock = asyncio.Lock()
        self._last_heal: dict[str, float] = {}
        self._load()

    # --- storage ---
    def _load(self) -> None:
        try:
            with open(self.path) as f:
                j = json.load(f)
        except (OSError, ValueError):
            return
        self.sp_dc, self.name = j.get("sp_dc", ""), j.get("name", "")
        self.hashes.update({k: v for k, v in (j.get("hashes") or {}).items() if k in BUILTIN_HASHES})

    def _save(self) -> None:
        learned = {k: v for k, v in self.hashes.items() if BUILTIN_HASHES.get(k) != v}
        with open(self.path, "w") as f:
            json.dump({"sp_dc": self.sp_dc, "name": self.name, "hashes": learned}, f)
        os.chmod(self.path, 0o600)

    @property
    def connected(self) -> bool:
        return bool(self.sp_dc)

    async def login(self, pasted: str) -> str:
        cookie = parse_sp_dc(pasted)
        if not cookie:
            raise AuthError("That doesn't look like an sp_dc cookie. It's a long value of letters and digits, at least 40 characters.", True)
        self.sp_dc, self.token, self.expires_ms = cookie, "", 0
        try:
            await self.ensure_token()
            await self.me()
        except Exception:
            self.sp_dc = ""
            raise
        self._save()
        return self.name

    def logout(self) -> None:
        self.sp_dc, self.name, self.token, self.expires_ms = "", "", "", 0
        self._save()

    # --- http ---
    @staticmethod
    def _headers() -> dict:
        return {"User-Agent": UA, "Accept": "application/json", "Referer": WEB_PLAYER, "App-Platform": "WebPlayer"}

    async def _get(self, url: str, headers: dict | None = None) -> httpx.Response:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as c:
            return await c.get(url, headers=headers or self._headers())

    # --- token ---
    async def nuance(self, bust: bool = False) -> tuple[int, str]:
        if self._nuance and not bust:
            return self._nuance
        best = FALLBACK_NUANCE
        try:
            url = NUANCE_URL + (f"?t={int(time.time() * 1000)}" if bust else "")
            r = await self._get(url, {"User-Agent": UA, "Accept": "application/json"})
            if r.status_code == 200:
                top = -1
                for e in r.json():
                    v, s = e.get("v", -1), e.get("s", "")
                    if isinstance(v, int) and v > top and s:
                        top, best = v, (v, s)
        except Exception:
            pass  # keep the built-in secret
        self._nuance = best
        return best

    async def server_time(self) -> int:
        try:
            r = await self._get(SERVER_TIME_URL)
            if r.status_code == 200:
                return int(r.json()["serverTime"])
        except Exception:
            pass
        return int(time.time())

    async def _request_token(self, nuance: tuple[int, str]) -> dict:
        ver, secret = nuance
        code = totp(secret, await self.server_time())
        url = f"{TOKEN_URL}?reason=transport&productType=web-player&totp={code}&totpServer={code}&totpVer={ver}"
        headers = self._headers() | {"Cookie": f"sp_dc={self.sp_dc};"}
        try:
            r = await self._get(url, headers)
        except Exception as err:
            raise AuthError(f"token request failed: {err}", False, 0) from err
        if r.status_code != 200:
            raise AuthError(f"token endpoint HTTP {r.status_code}", False, r.status_code)
        j = r.json()
        if not j.get("accessToken"):
            raise AuthError("token response had no accessToken", False, r.status_code)
        return j

    async def _fetch_token(self) -> dict:
        if not self.sp_dc:
            raise AuthError("Spotify isn't connected", True)
        first = await self.nuance()
        why, status = "anonymous token", 200
        try:
            j = await self._request_token(first)
            if not j.get("isAnonymous"):
                return j
        except AuthError as e:
            if e.status in (0, 408, 429) or e.status >= 500:
                raise  # another secret changes nothing
            why, status = str(e), e.status
        fresh = await self.nuance(bust=True)
        if fresh == first:
            if status in (200, 401):
                raise AuthError(f"Spotify rejected the cookie ({why}). Sign in to Spotify again and paste a fresh sp_dc.", True, status)
            raise AuthError(why, False, status)
        try:
            j = await self._request_token(fresh)
        except AuthError as e:
            if e.status == 401:
                raise AuthError("Spotify rejected the cookie (HTTP 401). Sign in to Spotify again and paste a fresh sp_dc.", True, 401) from e
            raise
        if j.get("isAnonymous"):
            raise AuthError("Spotify rejected the cookie (anonymous token). Sign in to Spotify again and paste a fresh sp_dc.", True, 200)
        return j

    async def ensure_token(self, force: bool = False) -> str:
        async with self._token_lock:
            if force or not self.token or time.time() * 1000 >= self.expires_ms - 60_000:
                j = await self._fetch_token()
                self.token = j["accessToken"]
                self.expires_ms = int(j.get("accessTokenExpirationTimestampMs") or 0)
            return self.token

    # --- hashes (self-healing) ---
    async def _discover(self) -> dict[str, str]:
        found: dict[str, str] = {}
        try:
            html = (await self._get(WEB_PLAYER, {"User-Agent": UA, "Accept": "text/html"})).text
            for url in find_bundle_urls(html):
                r = await self._get(url, {"User-Agent": UA, "Accept": "*/*"})
                if r.status_code == 200:
                    for k, v in extract_persisted_ops(r.text).items():
                        found.setdefault(k, v)
        except Exception:
            pass
        if any(op not in found for op in BUILTIN_HASHES):
            try:  # last resort: a community-maintained list of common queries
                r = await self._get(COMMUNITY_REGISTRY, {"User-Agent": UA})
                if r.status_code == 200 and len(r.content) < (1 << 20):
                    for op, info in (r.json().get("operations") or {}).items():
                        h = info.get("hash") if isinstance(info, dict) else None
                        if h and re.fullmatch(r"[0-9a-f]{64}", h):
                            found.setdefault(op, h)
            except Exception:
                pass
        return found

    async def _heal(self, op: str, rejected: str) -> str:
        async with self._heal_lock:
            if time.time() - self._last_heal.get(op, 0) < HEAL_INTERVAL:
                cur = self.hashes.get(op, "")
                return cur if cur != rejected else ""
            self._last_heal[op] = time.time()
            h = (await self._discover()).get(op, "")
            if h and h != rejected:
                self.hashes[op] = h
                self._save()
                return h
            return ""

    # --- Pathfinder ---
    async def query(self, op: str, variables: dict, accept_language: str | None = None) -> dict:
        token = await self.ensure_token()
        h = self.hashes.get(op, "")
        if not h:
            raise ApiError(0, f"No query hash known for {op}")
        healed = renewed = False
        while True:
            body = {"variables": variables, "operationName": op,
                    "extensions": {"persistedQuery": {"version": 1, "sha256Hash": h}}}
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json",
                       "User-Agent": UA, "App-Platform": "WebPlayer", "Cookie": f"sp_dc={self.sp_dc};"}
            if accept_language:
                headers["Accept-Language"] = accept_language
            async with httpx.AsyncClient(timeout=30) as c:
                r = await c.post(PATHFINDER, json=body, headers=headers)
            if r.status_code == 401 and not renewed:
                renewed = True
                fresh = await self.ensure_token(force=True)
                if fresh != token:
                    token = fresh
                    continue
            j = None
            if r.status_code == 200:
                try:
                    j = r.json()
                except ValueError:
                    j = None
            errors = j.get("errors") if isinstance(j, dict) else None
            if r.status_code == 200 and isinstance(j, dict) and not errors and isinstance(j.get("data"), dict):
                return j["data"]
            detail = json.dumps(errors) if errors else r.text
            if is_hash_rejected(r.status_code, detail) and not healed:
                healed = True
                fresh_hash = await self._heal(op, h)
                if fresh_hash and fresh_hash != h:
                    h = fresh_hash
                    continue
            if r.status_code == 429:
                raise ApiError(429, "Spotify is limiting requests. Try again in a minute.")
            if r.status_code == 401:
                raise AuthError("Spotify no longer accepts this login. Paste a fresh sp_dc cookie.", True, 401)
            msg = (errors[0].get("message") if errors and isinstance(errors[0], dict) else None) or f"HTTP {r.status_code}"
            raise ApiError(r.status_code, f"Spotify {op}: {msg}")

    # --- library ---
    async def me(self) -> str:
        data = await self.query("profileAttributes", {})
        p = (data.get("me") or {}).get("profile") or {}
        self.name = p.get("name") or p.get("username") or self.name
        return self.name

    async def _library(self, kind: str, flatten: bool = False) -> list[dict]:
        """Walk libraryV3 pages (50 each, at most 20) -> the `item.data` objects."""
        out, offset = [], 0
        for _ in range(20):
            data = await self.query("libraryV3", library_variables(kind, offset, flatten))
            lib = (data.get("me") or {}).get("libraryV3") or {}
            items = lib.get("items") or []
            if not items:
                break
            for e in items:
                wrap = e.get("item") or {}
                d = wrap.get("data")
                if isinstance(d, dict):
                    out.append(d)
            offset += len(items)
            if offset >= (lib.get("totalCount") or 0):
                break
        return out

    async def playlists(self) -> list[dict]:
        out, seen = [], set()
        for d in await self._library("Playlists", flatten=True):
            if d.get("__typename") != "Playlist" or not d.get("uri"):
                continue  # folders and Liked Songs are handled elsewhere
            pid = last_segment(d["uri"])
            if pid in seen:
                continue
            seen.add(pid)
            srcs = ((d.get("images") or {}).get("items") or [{}])[0].get("sources")
            owner = ((d.get("ownerV2") or {}).get("data") or {}).get("name")
            out.append({"id": pid, "name": d.get("name") or "Untitled", "owner": owner,
                        "image": pick_image(srcs), "count": None})
        return out

    async def albums(self) -> list[dict]:
        out, seen = [], set()
        for d in await self._library("Albums"):
            if not d.get("uri"):
                continue
            aid = last_segment(d["uri"])
            if aid in seen:
                continue
            seen.add(aid)
            date = d.get("date") or {}
            year = (date.get("isoString") or "")[:4] or (str(date["year"]) if date.get("year") else "")
            out.append({"id": aid, "name": d.get("name") or "Untitled", "artist": _artists(d.get("artists")),
                        "image": pick_image((d.get("coverArt") or {}).get("sources")), "year": year, "count": None})
        return out

    async def liked(self, offset: int = 0) -> dict:
        data = await self.query("fetchLibraryTracks", {"offset": offset, "limit": 50, "order": None})
        node = ((data.get("me") or {}).get("library") or {}).get("tracks") or {}
        items = node.get("items") or []
        tracks = []
        for it in items:
            t = parse_track(((it.get("track") or {}).get("data")))
            if t:
                tracks.append(t)
        total = node.get("totalCount") or 0
        nxt = offset + len(items)
        return {"tracks": tracks, "total": total, "next": nxt if items and nxt < total else None}

    async def playlist(self, pid: str) -> dict:
        uri, offset, meta, tracks = f"spotify:playlist:{pid}", 0, {}, []
        for _ in range(5):  # 100 a page, up to 500 songs
            data = await self.query("fetchPlaylist", {"uri": uri, "offset": offset, "limit": 100,
                                                      "enableWatchFeedEntrypoint": False})
            pv2 = data.get("playlistV2")
            if not isinstance(pv2, dict):
                raise ApiError(404, "Playlist not found")
            if not meta:
                srcs = (((pv2.get("images") or {}).get("items") or [{}])[0]).get("sources")
                owner = ((pv2.get("ownerV2") or {}).get("data") or {}).get("name")
                meta = {"name": pv2.get("name"), "owner": owner, "image": pick_image(srcs, 400)}
            content = pv2.get("content") or {}
            items = content.get("items") or []
            for it in items:
                t = parse_track(((it.get("itemV2") or {}).get("data")))
                if t:
                    tracks.append(t)
            offset += len(items)  # skipped rows still take an offset
            if not items or offset >= (content.get("totalCount") or 0):
                break
        return {**meta, "tracks": tracks}

    async def album(self, aid: str) -> dict:
        uri, offset, meta, tracks = f"spotify:album:{aid}", 0, {}, []
        for _ in range(8):  # 50 a page
            data = await self.query("getAlbum", {"uri": uri, "offset": offset, "limit": 50})
            a = data.get("albumUnion")
            if not isinstance(a, dict):
                raise ApiError(404, "Album not found")
            if not meta:
                date = a.get("date") or {}
                year = (date.get("isoString") or "")[:4] or (str(date["year"]) if date.get("year") else "")
                meta = {"name": a.get("name"), "owner": _artists(a.get("artists")), "year": year,
                        "image": pick_image((a.get("coverArt") or {}).get("sources"), 400)}
            tv2 = a.get("tracksV2") or {}
            items = tv2.get("items") or []
            for it in items:
                t = parse_track(it.get("track"), meta["name"], meta["image"])
                if t:
                    if not t["artist"]:
                        t["artist"] = meta["owner"]
                    tracks.append(t)
            offset += len(items)
            if not items or offset >= (tv2.get("totalCount") or 0):
                break
        return {**meta, "tracks": tracks}

    async def home(self, time_zone: str = "UTC") -> list[dict]:
        """The personalised home feed (Made For You, Jump back in, Recently played, Daily Mixes...)."""
        data = await self.query("home", {
            "homeEndUserIntegration": "INTEGRATION_WEB_PLAYER", "timeZone": time_zone, "sp_t": "", "facet": "",
            "sectionItemsLimit": 10, "includeEpisodeContentRatingsV2": False,
        }, accept_language="en,en;q=0.8")
        return parse_home(data)
