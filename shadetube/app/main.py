"""ShadeTube backend: YouTube Music search, Spotify library (official API, PKCE),
a per-speaker queue, and an audio proxy for Home Assistant media players."""
import asyncio
import base64
import hashlib
import json
import os
import random
import re
import secrets
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlencode, urlparse

import httpx
import yt_dlp
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from ytmusicapi import YTMusic


def env(name: str) -> str:
    v = os.environ.get(name, "")
    return "" if v in ("null", "None") else v.strip()


BASE_URL = env("BASE_URL").rstrip("/")
DEFAULT_PLAYER = env("DEFAULT_PLAYER")
CLIENT_ID = env("SPOTIFY_CLIENT_ID")
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
HA_API = "http://supervisor/core/api"
REDIRECT_URI = "http://127.0.0.1:8099/callback"
SCOPES = "playlist-read-private playlist-read-collaborative user-library-read"
DATA_DIR = "/data" if os.path.isdir("/data") else "/tmp"
SP_FILE = os.path.join(DATA_DIR, "spotify.json")
CACHE_TTL = 3600
ID_RE = re.compile(r"^[\w-]{11}$")

ytm = YTMusic()
_cache: dict[str, dict] = {}
_locks: dict[str, asyncio.Lock] = {}
_match_cache: dict[str, str] = {}


# ───────────────────────── YouTube audio ─────────────────────────
def _resolve(video_id: str) -> dict:
    opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "quiet": True,
        "noplaylist": True,
        "skip_download": True,
        "js_runtimes": {"node": {}},
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)
    headers = dict(info.get("http_headers") or {})
    headers["Accept-Encoding"] = "identity"
    return {"url": info["url"], "headers": headers, "at": time.time()}


async def get_stream(video_id: str) -> dict:
    hit = _cache.get(video_id)
    if hit and time.time() - hit["at"] < CACHE_TTL:
        return hit
    lock = _locks.setdefault(video_id, asyncio.Lock())
    async with lock:
        hit = _cache.get(video_id)
        if hit and time.time() - hit["at"] < CACHE_TTL:
            return hit
        try:
            _cache[video_id] = await asyncio.to_thread(_resolve, video_id)
        except Exception as err:
            raise HTTPException(502, f"Could not resolve audio: {err}") from err
        return _cache[video_id]


def _match(artist: str, title: str, duration: int | None) -> str | None:
    """Find the YouTube Music recording that best matches a Spotify track."""
    key = f"{artist}|{title}|{duration}"
    if key in _match_cache:
        return _match_cache[key]
    results = ytm.search(f"{artist} {title}".strip(), filter="songs", limit=6)
    best, best_diff = None, 10**9
    for r in results:
        if not r.get("videoId"):
            continue
        d = r.get("duration_seconds")
        diff = abs(d - duration) if (d and duration) else 500
        if diff < best_diff:
            best, best_diff = r["videoId"], diff
        if diff <= 2:
            break
    if best:
        _match_cache[key] = best
    return best


# ───────────────────────── Home Assistant ─────────────────────────
def _ha_headers():
    return {"Authorization": f"Bearer {SUPERVISOR_TOKEN}"}


async def ha_call(service: str, data: dict) -> None:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(f"{HA_API}/services/media_player/{service}", json=data, headers=_ha_headers())
    if r.status_code >= 400:
        raise HTTPException(502, f"Home Assistant said: {r.text[:200]}")


async def ha_state(entity_id: str) -> dict | None:
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{HA_API}/states/{entity_id}", headers=_ha_headers())
    return r.json() if r.status_code == 200 else None


def _position(st: dict | None) -> float | None:
    if not st:
        return None
    a = st.get("attributes", {})
    pos, upd = a.get("media_position"), a.get("media_position_updated_at")
    if pos is None:
        return None
    if st.get("state") == "playing" and upd:
        try:
            t = datetime.fromisoformat(upd.replace("Z", "+00:00"))
            pos += (datetime.now(timezone.utc) - t).total_seconds()
        except ValueError:
            pass
    return pos


# ───────────────────────── Queue per speaker ─────────────────────────
class Room:
    def __init__(self):
        self.queue: list[dict] = []
        self.history: list[dict] = []
        self.current: dict | None = None
        self.started = 0.0
        self.last_state: str | None = None
        self.last_pos = 0.0


rooms: dict[str, Room] = {}


def room_for(entity_id: str) -> Room:
    return rooms.setdefault(entity_id, Room())


async def ensure_id(track: dict) -> None:
    if track.get("id"):
        return
    vid = await asyncio.to_thread(_match, track.get("artist", ""), track["title"], track.get("duration"))
    if not vid:
        raise HTTPException(404, f"No YouTube match for {track['title']}")
    track["id"] = vid


async def start_track(entity_id: str, room: Room, track: dict) -> None:
    """Start a track; skip ahead through the queue if one can't be matched."""
    while True:
        try:
            await ensure_id(track)
            break
        except HTTPException:
            if not room.queue:
                room.current = None
                raise
            track = room.queue.pop(0)
    if not BASE_URL:
        raise HTTPException(400, "Set base_url in the app configuration, e.g. http://192.168.1.11:8099")
    extra = {"title": track["title"]}
    if track.get("thumb"):
        extra["thumb"] = track["thumb"]
        extra["metadata"] = {
            "metadataType": 3,
            "title": track["title"],
            "artist": track.get("artist"),
            "albumName": track.get("album"),
            "images": [{"url": track["thumb"]}],
        }
    await ha_call("play_media", {
        "entity_id": entity_id,
        "media_content_id": f"{BASE_URL}/api/audio/{track['id']}",
        "media_content_type": "music",
        "extra": extra,
    })
    room.current = track
    room.started = time.monotonic()
    room.last_state, room.last_pos = None, 0.0


async def advance(entity_id: str, room: Room) -> None:
    if room.current:
        room.history.append(room.current)
        room.history = room.history[-50:]
    if room.queue:
        await start_track(entity_id, room, room.queue.pop(0))
    else:
        room.current = None
        await ha_call("media_stop", {"entity_id": entity_id})


async def watcher() -> None:
    """Move to the next queued track when a speaker finishes a song."""
    while True:
        await asyncio.sleep(2)
        for entity_id, room in list(rooms.items()):
            if not room.current:
                continue
            try:
                st = await ha_state(entity_id)
                if not st:
                    continue
                state = st["state"]
                if state == "playing":
                    p = _position(st)
                    room.last_pos = p if p is not None else time.monotonic() - room.started
                elif room.last_state == "playing" and state in ("idle", "off", "standby"):
                    dur = room.current.get("duration")
                    ended = room.last_pos >= dur - 12 if dur else time.monotonic() - room.started > 30
                    if ended:
                        await advance(entity_id, room)
                room.last_state = state
            except Exception:
                continue


@asynccontextmanager
async def lifespan(_: FastAPI):
    _load_spotify()
    task = asyncio.create_task(watcher())
    yield
    task.cancel()


app = FastAPI(title="ShadeTube for Home Assistant", lifespan=lifespan)


# ───────────────────────── Basic API ─────────────────────────
@app.get("/api/health")
async def health():
    return {"ok": True, "base_url": BASE_URL, "default_player": DEFAULT_PLAYER}


@app.get("/api/players")
async def players():
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{HA_API}/states", headers=_ha_headers())
    r.raise_for_status()
    return [
        {"entity_id": s["entity_id"], "name": s["attributes"].get("friendly_name", s["entity_id"])}
        for s in r.json()
        if s["entity_id"].startswith("media_player.") and s["entity_id"] != "media_player.shadetube"
    ]


@app.get("/api/search")
async def search(q: str, limit: int = 20):
    if not q.strip():
        return []
    raw = await asyncio.to_thread(ytm.search, q, filter="songs", limit=min(limit, 40))
    out = []
    for r in raw:
        if not r.get("videoId"):
            continue
        thumbs = r.get("thumbnails") or []
        out.append({
            "id": r["videoId"],
            "title": r.get("title"),
            "artist": ", ".join(a["name"] for a in r.get("artists") or []),
            "album": (r.get("album") or {}).get("name"),
            "duration": r.get("duration_seconds"),
            "thumb": thumbs[-1]["url"] if thumbs else None,
        })
    return out


@app.api_route("/api/audio/{video_id}", methods=["GET", "HEAD"])
async def audio(video_id: str, request: Request):
    if not ID_RE.match(video_id):
        raise HTTPException(400, "Bad video id")
    for attempt in (1, 2):
        s = await get_stream(video_id)
        headers = dict(s["headers"])
        if "range" in request.headers:
            headers["Range"] = request.headers["range"]
        client = httpx.AsyncClient(follow_redirects=True, timeout=30)
        r = await client.send(client.build_request(request.method, s["url"], headers=headers), stream=True)
        if r.status_code < 400:
            break
        await r.aclose()
        await client.aclose()
        _cache.pop(video_id, None)
        if attempt == 2:
            raise HTTPException(502, f"Upstream returned {r.status_code}")
    keep = ("content-type", "content-length", "content-range", "accept-ranges")
    out = {k: v for k, v in r.headers.items() if k.lower() in keep}

    async def body():
        try:
            async for chunk in r.aiter_raw():
                yield chunk
        finally:
            await r.aclose()
            await client.aclose()

    return StreamingResponse(body(), status_code=r.status_code, headers=out)


# ───────────────────────── Playback API ─────────────────────────
class Track(BaseModel):
    id: str | None = None
    title: str
    artist: str = ""
    album: str | None = None
    duration: int | None = None
    thumb: str | None = None


class PlayReq(BaseModel):
    entity_id: str
    tracks: list[Track]
    mode: str = "play"  # play | next | add
    shuffle: bool = False


@app.post("/api/play")
async def play(req: PlayReq):
    if not req.tracks:
        raise HTTPException(400, "No tracks")
    room = room_for(req.entity_id)
    tracks = [t.model_dump() for t in req.tracks]
    if req.shuffle:
        random.shuffle(tracks)
    if req.mode == "add":
        room.queue.extend(tracks)
        if not room.current:
            await advance(req.entity_id, room)
    elif req.mode == "next":
        room.queue[0:0] = tracks
        if not room.current:
            await advance(req.entity_id, room)
    else:
        if room.current:
            room.history.append(room.current)
        room.queue = tracks[1:]
        await start_track(req.entity_id, room, tracks[0])
    return {"ok": True, "queued": len(room.queue)}


class ControlReq(BaseModel):
    entity_id: str
    action: str  # next | prev | play | pause | stop | volume | clear
    value: float | None = None


@app.post("/api/control")
async def control(req: ControlReq):
    room, ent = room_for(req.entity_id), req.entity_id
    if req.action == "next":
        await advance(ent, room)
    elif req.action == "prev":
        if room.history:
            if room.current:
                room.queue.insert(0, room.current)
            await start_track(ent, room, room.history.pop())
    elif req.action == "play":
        await ha_call("media_play", {"entity_id": ent})
    elif req.action == "pause":
        await ha_call("media_pause", {"entity_id": ent})
    elif req.action == "stop":
        room.current, room.queue = None, []
        await ha_call("media_stop", {"entity_id": ent})
    elif req.action == "volume" and req.value is not None:
        await ha_call("volume_set", {"entity_id": ent, "volume_level": max(0.0, min(1.0, req.value))})
    elif req.action == "clear":
        room.queue = []
    else:
        raise HTTPException(400, "Unknown action")
    return {"ok": True}


@app.get("/api/now")
async def now(entity_id: str):
    room = rooms.get(entity_id)
    st = await ha_state(entity_id)
    a = (st or {}).get("attributes", {})
    return {
        "state": st["state"] if st else None,
        "volume": a.get("volume_level"),
        "position": _position(st),
        "current": room.current if room else None,
        "queue": (room.queue[:50] if room else []),
        "queue_total": len(room.queue) if room else 0,
        "can_prev": bool(room and room.history),
    }


# ───────────────────────── Spotify (official API, PKCE) ─────────────────────────
SP = {"access": "", "expires": 0.0, "refresh": "", "name": ""}
PENDING: dict[str, str] = {}


def _load_spotify() -> None:
    try:
        with open(SP_FILE) as f:
            SP.update(json.load(f))
    except (OSError, ValueError):
        pass


def _save_spotify() -> None:
    with open(SP_FILE, "w") as f:
        json.dump(SP, f)
    os.chmod(SP_FILE, 0o600)


async def _token_request(data: dict) -> None:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post("https://accounts.spotify.com/api/token", data=data)
    if r.status_code >= 400:
        raise HTTPException(400, f"Spotify rejected the login: {r.text[:200]}")
    j = r.json()
    SP["access"] = j["access_token"]
    SP["expires"] = time.time() + j.get("expires_in", 3600) - 60
    if j.get("refresh_token"):
        SP["refresh"] = j["refresh_token"]
    _save_spotify()


async def sp_get(path: str, **params) -> dict:
    if not CLIENT_ID:
        raise HTTPException(400, "Add your Spotify Client ID in the app configuration first")
    if not SP["refresh"]:
        raise HTTPException(401, "Spotify is not connected")
    for attempt in (1, 2):
        if time.time() >= SP["expires"]:
            await _token_request({"grant_type": "refresh_token", "refresh_token": SP["refresh"], "client_id": CLIENT_ID})
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f"https://api.spotify.com/v1{path}", params=params,
                            headers={"Authorization": f"Bearer {SP['access']}"})
        if r.status_code == 401 and attempt == 1:
            SP["expires"] = 0
            continue
        break
    if r.status_code == 403:
        raise HTTPException(403, "Spotify won't share this. In development mode it only shares playlists you own or "
                                 "collaborate on, and your account must be listed under User Management in the Spotify dashboard.")
    if r.status_code == 429:
        raise HTTPException(429, "Spotify is limiting requests. Try again in a minute.")
    if r.status_code >= 400:
        raise HTTPException(502, f"Spotify error {r.status_code}: {r.text[:160]}")
    return r.json()


async def sp_all(path: str, limit: int = 50, cap: int = 400, **params) -> list:
    items, offset = [], 0
    while offset < cap:
        j = await sp_get(path, limit=limit, offset=offset, **params)
        items += j.get("items", [])
        if not j.get("next"):
            break
        offset += limit
    return items


def pick_img(images: list | None, target: int = 300) -> str | None:
    if not images:
        return None
    return min(images, key=lambda i: abs((i.get("width") or 640) - target))["url"]


def norm_track(t: dict | None, album_img: str | None = None, album_name: str | None = None) -> dict | None:
    if not t or t.get("type", "track") != "track" or not t.get("name"):
        return None
    alb = t.get("album") or {}
    return {
        "title": t["name"],
        "artist": ", ".join(a["name"] for a in t.get("artists", [])),
        "album": alb.get("name") or album_name,
        "duration": (t.get("duration_ms") or 0) // 1000 or None,
        "thumb": pick_img(alb.get("images")) or album_img,
    }


@app.get("/api/spotify/status")
async def sp_status():
    return {"configured": bool(CLIENT_ID), "connected": bool(SP["refresh"]), "name": SP["name"],
            "redirect_uri": REDIRECT_URI}


@app.post("/api/spotify/login")
async def sp_login():
    if not CLIENT_ID:
        raise HTTPException(400, "Add your Spotify Client ID in the app configuration first")
    verifier = secrets.token_urlsafe(64)
    state = secrets.token_urlsafe(16)
    PENDING.clear()
    PENDING.update({"verifier": verifier, "state": state})
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    q = urlencode({
        "response_type": "code", "client_id": CLIENT_ID, "scope": SCOPES, "redirect_uri": REDIRECT_URI,
        "code_challenge_method": "S256", "code_challenge": challenge, "state": state,
    })
    return {"url": f"https://accounts.spotify.com/authorize?{q}"}


class FinishReq(BaseModel):
    url: str


@app.post("/api/spotify/finish")
async def sp_finish(req: FinishReq):
    if not PENDING:
        raise HTTPException(400, "Start again with Connect Spotify")
    qs = parse_qs(urlparse(req.url.strip()).query)
    if qs.get("error"):
        raise HTTPException(400, f"Spotify said: {qs['error'][0]}")
    if qs.get("state", [""])[0] != PENDING["state"] or not qs.get("code"):
        raise HTTPException(400, "That address isn't from this login. Copy the full address from the browser's address bar.")
    await _token_request({
        "grant_type": "authorization_code", "code": qs["code"][0], "redirect_uri": REDIRECT_URI,
        "client_id": CLIENT_ID, "code_verifier": PENDING["verifier"],
    })
    PENDING.clear()
    try:
        me = await sp_get("/me")
        SP["name"] = me.get("display_name") or me.get("id") or ""
        _save_spotify()
    except HTTPException:
        pass
    return {"ok": True, "name": SP["name"]}


@app.post("/api/spotify/logout")
async def sp_logout():
    SP.update({"access": "", "expires": 0.0, "refresh": "", "name": ""})
    _save_spotify()
    return {"ok": True}


@app.get("/api/spotify/playlists")
async def sp_playlists():
    out = []
    for p in await sp_all("/me/playlists"):
        if not p:
            continue
        cnt = (p.get("items") or p.get("tracks") or {}).get("total")
        out.append({"id": p["id"], "name": p["name"], "owner": (p.get("owner") or {}).get("display_name"),
                    "image": pick_img(p.get("images")), "count": cnt})
    return out


@app.get("/api/spotify/albums")
async def sp_albums():
    out = []
    for it in await sp_all("/me/albums"):
        a = it.get("album") or {}
        if not a.get("id"):
            continue
        out.append({"id": a["id"], "name": a["name"], "artist": ", ".join(x["name"] for x in a.get("artists", [])),
                    "image": pick_img(a.get("images")), "year": (a.get("release_date") or "")[:4],
                    "count": a.get("total_tracks")})
    return out


@app.get("/api/spotify/liked")
async def sp_liked(offset: int = 0):
    j = await sp_get("/me/tracks", limit=50, offset=offset)
    tracks = [t for t in (norm_track(i.get("track")) for i in j.get("items", [])) if t]
    return {"tracks": tracks, "total": j.get("total", 0), "next": offset + 50 if j.get("next") else None}


@app.get("/api/spotify/playlist/{pid}")
async def sp_playlist(pid: str):
    meta = await sp_get(f"/playlists/{pid}", fields="name,owner(display_name),images")
    items = await sp_all(f"/playlists/{pid}/items", limit=100, cap=500)
    tracks = [t for t in (norm_track(i.get("item") or i.get("track")) for i in items if i) if t]
    return {"name": meta.get("name"), "owner": (meta.get("owner") or {}).get("display_name"),
            "image": pick_img(meta.get("images"), 400), "tracks": tracks}


@app.get("/api/spotify/album/{aid}")
async def sp_album(aid: str):
    a = await sp_get(f"/albums/{aid}")
    img = pick_img(a.get("images"), 400)
    items = (a.get("tracks") or {}).get("items", [])
    nxt = (a.get("tracks") or {}).get("next")
    pages = 0
    while nxt and pages < 4:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(nxt, headers={"Authorization": f"Bearer {SP['access']}"})
        if r.status_code >= 400:
            break
        j = r.json()
        items += j.get("items", [])
        nxt, pages = j.get("next"), pages + 1
    tracks = [t for t in (norm_track({**i, "type": "track"}, img, a.get("name")) for i in items) if t]
    return {"name": a.get("name"), "owner": ", ".join(x["name"] for x in a.get("artists", [])),
            "image": img, "year": (a.get("release_date") or "")[:4], "tracks": tracks}


app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static"), html=True), name="ui")
