"""SpotTube backend: YouTube Music search, Spotify library (web-player channel, no Premium),
a per-speaker queue, and an audio proxy for Home Assistant media players."""
import asyncio
import functools
import json
import shutil
import logging
import os
import random
import re
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import httpx
import yt_dlp
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from ytmusicapi import YTMusic

from spotify_web import ApiError, AuthError, SpotifyWeb, parse_home, summarize_home


def env(name: str) -> str:
    v = os.environ.get(name, "")
    return "" if v in ("null", "None") else v.strip()


BASE_URL = env("BASE_URL").rstrip("/")
DEFAULT_PLAYER = env("DEFAULT_PLAYER")
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
HA_API = "http://supervisor/core/api"
DATA_DIR = "/data" if os.path.isdir("/data") else "/tmp"
SP_FILE = os.path.join(DATA_DIR, "spotify_web.json")
QUEUE_FILE = os.path.join(DATA_DIR, "queues.json")
CACHE_TTL = 3600
class _QuietPolling(logging.Filter):
    """The page asks for the playing state every couple of seconds; don't print each of those in the log."""
    def filter(self, record: logging.LogRecord) -> bool:
        return "/api/now" not in record.getMessage()


logging.getLogger("uvicorn.access").addFilter(_QuietPolling())

ID_RE = re.compile(r"^[\w-]{11}$")

ytm = YTMusic()
_cache: dict[str, dict] = {}
_locks: dict[str, asyncio.Lock] = {}
_match_cache: dict[str, str] = {}


# ───────────────────────── YouTube audio ─────────────────────────
# Only plain downloadable files (protocol http/https): a streaming playlist (m3u8) or DASH manifest can't be played from a single address,
# and H.264 in MP4 is what every tablet and phone browser can play. AV1 and VP9 are only a last resort.
_HTTP = "[protocol^=http][protocol!*=dash][protocol!*=m3u8]"
VIDEO_FORMAT = (f"bestvideo[height<=720][vcodec^=avc1]{_HTTP}/bestvideo[height<=720][ext=mp4][vcodec!^=av01]{_HTTP}/"
                f"best[height<=720][ext=mp4][vcodec^=avc1]{_HTTP}/bestvideo[height<=720]{_HTTP}/best[height<=720]{_HTTP}/best{_HTTP}/best")


LITE_FORMAT = (f"best[height<=480][ext=mp4][vcodec^=avc1]{_HTTP}/bestvideo[height<=480][vcodec^=avc1]{_HTTP}/"
               f"best[height<=480][ext=mp4]{_HTTP}/best[height<=480]{_HTTP}/best{_HTTP}/best")


COOKIES_SRC = "/share/spottube/cookies.txt"


_resolve_slot = threading.Semaphore(1)  # one yt-dlp lookup at a time: each can start a Node process that needs a lot of memory


def _resolve(video_id: str, video: bool | str = False) -> dict:
    opts = {
        "format": (LITE_FORMAT if video == "lite" else VIDEO_FORMAT) if video else "bestaudio[ext=m4a]/bestaudio/best",
        "quiet": True,
        "noplaylist": True,
        "skip_download": True,
        "js_runtimes": {"node": {}},
        # YouTube's "n" and signature puzzles need yt-dlp's solver script. The yt-dlp-ejs package carries it; downloading it is the fallback.
        # Without it the video links come back slow (throttled) or missing.
        "remote_components": ["ejs:github"],
    }
    # Optional: when YouTube answers "Sign in to confirm you're not a bot", a cookies.txt from a logged-in browser fixes it.
    # Put it at /share/spottube/cookies.txt (the Samba "share" folder). It is copied first so yt-dlp can't change the original.
    if os.path.isfile(COOKIES_SRC):
        try:
            shutil.copyfile(COOKIES_SRC, "/tmp/yt_cookies.txt")
            opts["cookiefile"] = "/tmp/yt_cookies.txt"
        except OSError:
            pass
    for attempt in (1, 2):
        try:
            with _resolve_slot, yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)
            break
        except Exception as e:
            if attempt == 2 or "not a bot" not in str(e):
                raise
            time.sleep(2)  # the bot check comes and goes: one more try
    headers = dict(info.get("http_headers") or {})
    headers["Accept-Encoding"] = "identity"
    if video:
        print(f"SpotTube video {video_id} ({video}): {info.get('format_id')} {info.get('ext')} {info.get('vcodec')} "
              f"{info.get('height')}p {info.get('protocol')}", flush=True)
    return {"url": info["url"], "headers": headers, "at": time.time(), "ext": info.get("ext"), "video": bool(video)}


async def get_stream(video_id: str, video: bool | str = False) -> dict:
    key = (f"v{video if video == 'lite' else ''}:" if video else "") + video_id
    hit = _cache.get(key)
    if hit and time.time() - hit["at"] < CACHE_TTL:
        return hit
    lock = _locks.setdefault(key, asyncio.Lock())
    async with lock:
        hit = _cache.get(key)
        if hit and time.time() - hit["at"] < CACHE_TTL:
            return hit
        try:
            _cache[key] = await asyncio.to_thread(_resolve, video_id, video)
        except Exception as err:
            raise HTTPException(502, f"Could not resolve {'video' if video else 'audio'}: {err}") from err
        return _cache[key]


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
        self.played = 0.0      # seconds the speaker has been seen playing this track
        self.tick = 0.0        # when the watcher last looked at this room
        self.seen = False      # has the speaker been seen playing this track
        self.last_note = ""
        self.retry_at = 0.0    # after a failed start of the next song, the watcher waits until then


rooms: dict[str, Room] = {}


def save_rooms() -> None:
    """Keep queues across restarts (what is playing is not resumed, only the lists)."""
    try:
        data = {e: {"queue": r.queue, "history": r.history[-20:], "current": r.current} for e, r in rooms.items()}
        with open(QUEUE_FILE, "w") as f:
            json.dump(data, f)
    except OSError:
        pass


FLAGS_FILE = "/data/speaker_flags.json"
NEEDS_MP3: set[str] = set()   # speakers that only take MP3
FANOUT: set[str] = set()      # groups that are started member by member
try:
    with open(FLAGS_FILE) as _f:
        _d = json.load(_f)
        NEEDS_MP3.update(_d.get("mp3", []))
        FANOUT.update(_d.get("fanout", []))
except (OSError, ValueError, AttributeError):
    pass


def save_flags() -> None:
    try:
        with open(FLAGS_FILE, "w") as f:
            json.dump({"mp3": sorted(NEEDS_MP3), "fanout": sorted(FANOUT)}, f)
    except OSError:
        pass


async def group_members(entity_id: str) -> list[str]:
    """The speakers inside a media player group (its `entity_id` attribute), or [] for a single speaker."""
    try:
        st = await ha_state(entity_id)
    except Exception:
        return []
    ids = ((st or {}).get("attributes") or {}).get("entity_id")
    if isinstance(ids, list):
        return [i for i in ids if isinstance(i, str) and i.startswith("media_player.") and i != entity_id]
    return []


def load_rooms() -> None:
    try:
        with open(QUEUE_FILE) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return
    for e, d in data.items():
        r = Room()
        r.queue, r.history, r.current = d.get("queue", []), d.get("history", []), None  # nothing is playing after a restart
        rooms[e] = r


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
    title = str(track.get("title") or "Unknown")
    extra = {"title": title}
    if track.get("thumb"):
        extra["thumb"] = track["thumb"]
        meta = {"metadataType": 3, "title": title, "images": [{"url": track["thumb"]}]}
        # leave out anything missing: some speakers refuse a command that carries an empty artist or album
        if track.get("artist"):
            meta["artist"] = str(track["artist"])
        if track.get("album"):
            meta["albumName"] = str(track["album"])
        extra["metadata"] = meta
    async def send(target: str, path: str) -> None:
        await ha_call("play_media", {
            "entity_id": target,
            "media_content_id": f"{BASE_URL}{path}/{track['id']}",
            "media_content_type": "music",
            "extra": extra,
        })

    async def play_on(target: str) -> None:
        # HomePods / AirPlay speakers can't decode the M4A that YouTube serves, only MP3 and the like. A speaker that
        # refuses the original is sent MP3 (converted on the fly) and remembered as one that needs it.
        if target in NEEDS_MP3:
            await send(target, "/api/mp3")
            return
        try:
            await send(target, "/api/audio")
        except HTTPException as first:
            if first.status_code != 502:  # 502 = Home Assistant refused the command
                raise
            print(f"SpotTube: {target} refused the audio ({first.detail}); trying MP3", flush=True)
            await send(target, "/api/mp3")
            NEEDS_MP3.add(target)
            save_flags()

    async def play_members(members: list[str]) -> None:
        results = await asyncio.gather(*(play_on(x) for x in members), return_exceptions=True)
        bad = [(x, r) for x, r in zip(members, results) if isinstance(r, Exception)]
        for x, r in bad:
            print(f"SpotTube: couldn't start {x}: {getattr(r, 'detail', r)}", flush=True)
        if len(bad) == len(members):
            raise bad[0][1]

    # A group of speakers (Home Assistant's media player group): ask the group first, which keeps the members in step.
    # If the group refuses (some groups of AirPlay speakers do), start every member itself instead and remember that.
    members = await group_members(entity_id)
    if members and entity_id in FANOUT:
        await play_members(members)
    else:
        try:
            await play_on(entity_id)
        except HTTPException as err:
            if not members or err.status_code != 502:
                raise
            print(f"SpotTube: group {entity_id} refused ({err.detail}); starting its {len(members)} speakers one by one", flush=True)
            await play_members(members)
            FANOUT.add(entity_id)
            save_flags()
    room.current = track
    room.started = time.monotonic()
    room.last_state, room.last_pos = None, 0.0
    room.played, room.tick, room.seen = 0.0, time.monotonic(), False


async def start_with_retry(entity_id: str, room: Room, track: dict, tries: int = 4) -> None:
    """start_track, but if Home Assistant refuses (a speaker that has only just stopped or finished often does for a few seconds)
    try the same song again shortly instead of failing."""
    for attempt in range(1, tries + 1):
        try:
            await start_track(entity_id, room, track)
            return
        except HTTPException as e:
            if e.status_code != 502 or "Home Assistant said" not in str(e.detail) or attempt == tries:
                raise
            _log(f"{entity_id}: the speaker refused '{track.get('title')}' ({str(e.detail)[:80]}); trying again in 3s ({attempt}/{tries - 1})")
            await asyncio.sleep(3)


async def ha_call_retry(service: str, data: dict, tries: int = 3) -> None:
    for attempt in range(1, tries + 1):
        try:
            await ha_call(service, data)
            return
        except HTTPException as e:
            if attempt == tries:
                raise
            await asyncio.sleep(2)


async def advance(entity_id: str, room: Room) -> None:
    if room.current and (not room.history or room.history[-1] != room.current):
        room.history.append(room.current)
        room.history = room.history[-50:]
    if room.queue:
        track = room.queue.pop(0)
        try:
            await start_with_retry(entity_id, room, track)
        except HTTPException as e:
            if e.status_code == 502 and "Home Assistant said" in str(e.detail):
                room.queue.insert(0, track)  # keep the song and let the watcher try again after a pause
                room.retry_at = time.monotonic() + 15
            raise
    else:
        room.current = None
        await ha_call("media_stop", {"entity_id": entity_id})


def _is_ours(content_id: str) -> bool:
    return "/api/audio/" in content_id or "/api/mp3/" in content_id


LIVE = ("playing", "buffering")
STOPPED = ("idle", "off", "standby")
END_SLACK = 25  # a song counts as finished when it got within this many seconds of its length


def _log(msg: str) -> None:
    print(f"SpotTube watcher: {msg}", flush=True)


async def watcher() -> None:
    """Move to the next queued track when a speaker finishes a song."""
    while True:
        await asyncio.sleep(2)
        for entity_id, room in list(rooms.items()):
            if (not room.current and room.queue and room.queue[0].get("by") and party.cfg["enabled"]
                    and entity_id == party.cfg["entity_id"] and time.monotonic() >= room.retry_at):
                try:  # a guest's song is waiting and nothing is playing (the speaker refused earlier): try again
                    await advance(entity_id, room)
                    save_rooms()
                except Exception as e:
                    _log(f"{entity_id}: couldn't start a guest's song yet: {getattr(e, 'detail', e)}")
                    room.retry_at = time.monotonic() + 15
                continue
            if not room.current:
                continue
            try:
                st = await ha_state(entity_id)
                if not st:
                    continue
                state = st["state"]
                now = time.monotonic()
                if now < room.retry_at:
                    continue
                # Is the speaker still on OUR song? If it was handed something else (Siri, AirPlay, another app, an
                # automation) the old queue must not take it back over when that ends.
                cid = (st.get("attributes") or {}).get("media_content_id")
                if state in LIVE and isinstance(cid, str) and cid and not _is_ours(cid):
                    _log(f"{entity_id}: now playing something else ({cid[:60]}); letting go of the SpotTube queue")
                    room.current, room.queue = None, []
                    save_rooms()
                    continue
                if not room.seen and now - room.started > 120:
                    _log(f"{entity_id}: the speaker never started the song; dropping it")
                    room.current = None
                    save_rooms()
                    continue
                dt = min(now - room.tick, 6.0) if room.tick else 0.0
                room.tick = now
                dur = room.current.get("duration")
                if state in LIVE:
                    room.seen = True
                    room.played += dt
                    p = _position(st)
                    if p is not None:
                        room.last_pos = p
                elif state == "paused":
                    room.seen = True
                if state != room.last_state:
                    _log(f"{entity_id}: {room.last_state} -> {state} (pos {room.last_pos:.0f}s, played {room.played:.0f}s, length {dur}s)")
                # Finished: the speaker went idle/off after playing, or sits paused right at the end.
                stopped = state in STOPPED and room.seen
                parked = state == "paused" and dur and room.last_pos >= dur - 2
                if stopped or parked:
                    progress = max(room.last_pos, room.played)
                    ended = progress >= dur - END_SLACK if dur else room.played > 20
                    if ended:
                        _log(f"{entity_id}: song finished ({progress:.0f}s of {dur}s), moving on")
                        room.last_state = state
                        await advance(entity_id, room)
                        save_rooms()
                        continue
                    if room.last_state != state:
                        _log(f"{entity_id}: stopped at {progress:.0f}s of {dur}s, not the end, so not moving on")
                room.last_state = state
            except HTTPException as e:
                _log(f"{entity_id}: couldn't start the next song: {e.detail}")
                save_rooms()
            except Exception as e:
                _log(f"{entity_id}: error {e!r}")


@asynccontextmanager
async def lifespan(_: FastAPI):
    load_rooms()
    task = asyncio.create_task(watcher())
    yield
    task.cancel()


app = FastAPI(title="SpotTube for Home Assistant", lifespan=lifespan)


# ───────────────────────── Basic API ─────────────────────────
@app.get("/api/health")
async def health():
    return {"ok": True, "version": os.environ.get("APP_VERSION", ""), "base_url": BASE_URL, "default_player": DEFAULT_PLAYER}


@app.get("/api/debug/rooms")
async def debug_rooms():
    """What the watcher sees, for working out why a queue didn't move on."""
    return {e: {"current": (r.current or {}).get("title"), "duration": (r.current or {}).get("duration"), "state": r.last_state,
                "last_pos": round(r.last_pos), "played": round(r.played), "seen_playing": r.seen, "queued": len(r.queue)}
            for e, r in rooms.items()}


@app.get("/api/players")
async def players():
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{HA_API}/states", headers=_ha_headers())
    r.raise_for_status()
    return [
        {"entity_id": s["entity_id"], "name": s["attributes"].get("friendly_name", s["entity_id"])}
        for s in r.json()
        if s["entity_id"].startswith("media_player.") and not s["attributes"].get("target_player")
    ]


def _thumb(r: dict) -> str | None:
    t = r.get("thumbnails") or []
    return t[-1]["url"] if t else None


def _names(r: dict) -> str:
    return ", ".join(a["name"] for a in r.get("artists") or [] if a.get("name"))


@app.get("/api/search")
async def search(q: str, limit: int = 20):
    """Songs, albums and playlists from YouTube Music."""
    if not q.strip():
        return {"songs": [], "albums": [], "playlists": []}
    n = min(limit, 40)
    songs_raw, albums_raw, feat_raw, comm_raw = await asyncio.gather(
        asyncio.to_thread(ytm.search, q, filter="songs", limit=n),
        asyncio.to_thread(ytm.search, q, filter="albums", limit=12),
        asyncio.to_thread(ytm.search, q, filter="featured_playlists", limit=10),
        asyncio.to_thread(ytm.search, q, filter="community_playlists", limit=10),
        return_exceptions=True,
    )
    if isinstance(songs_raw, Exception):
        raise songs_raw
    songs = [{
        "id": r["videoId"], "title": r.get("title"), "artist": _names(r),
        "album": (r.get("album") or {}).get("name"), "album_id": (r.get("album") or {}).get("id"),
        "duration": r.get("duration_seconds"), "thumb": _thumb(r),
    } for r in songs_raw if r.get("videoId")]
    albums = []
    if not isinstance(albums_raw, Exception):  # albums are a bonus: songs still show if this fails
        albums = [{"id": r["browseId"], "title": r.get("title"), "artist": _names(r), "year": r.get("year"),
                   "type": r.get("type") or "Album", "image": _thumb(r)} for r in albums_raw if r.get("browseId")]
    playlists, seen = [], set()
    for raw in (feat_raw, comm_raw):  # playlists are a bonus too; YouTube Music's own come first
        if isinstance(raw, Exception):
            continue
        for r in raw:
            pid = str(r.get("browseId") or "")
            pid = pid[2:] if pid.startswith("VL") else pid
            if not PLAYLIST_RE.fullmatch(pid) or pid in seen:
                continue
            seen.add(pid)
            by = r.get("author")
            by = ", ".join(a.get("name", "") for a in by) if isinstance(by, list) else (by or "")
            playlists.append({"id": pid, "title": r.get("title"), "by": by, "count": r.get("itemCount"), "image": _thumb(r)})
    return {"songs": songs, "albums": albums, "playlists": playlists[:12]}


PLAYLIST_RE = re.compile(r"[\w-]{10,64}")
SAVED_PL_FILE = os.path.join(DATA_DIR, "saved_playlists.json")


def _saved_pl() -> list[dict]:
    try:
        with open(SAVED_PL_FILE) as f:
            return json.load(f)
    except Exception:
        return []


class SavedPlaylist(BaseModel):
    id: str
    title: str = ""
    by: str = ""
    count: int | None = None
    image: str | None = None


@app.get("/api/saved_playlists")
async def saved_playlists_get():
    return _saved_pl()


@app.post("/api/saved_playlists")
async def saved_playlists_add(p: SavedPlaylist):
    pid = p.id[2:] if p.id.startswith("VL") else p.id
    if not PLAYLIST_RE.fullmatch(pid):
        raise HTTPException(400, "Bad playlist id")
    items = [x for x in _saved_pl() if x.get("id") != pid]
    items.insert(0, {**p.model_dump(), "id": pid})
    with open(SAVED_PL_FILE, "w") as f:
        json.dump(items, f)
    return {"saved": True}


@app.delete("/api/saved_playlists/{pid}")
async def saved_playlists_del(pid: str):
    items = [x for x in _saved_pl() if x.get("id") != pid]
    with open(SAVED_PL_FILE, "w") as f:
        json.dump(items, f)
    return {"saved": False}


@app.get("/api/ytm/playlist/{pid}")
async def ytm_playlist(pid: str):
    pid = pid[2:] if pid.startswith("VL") else pid
    if not PLAYLIST_RE.fullmatch(pid):
        raise HTTPException(400, "Bad playlist id")
    try:
        pl = await asyncio.to_thread(ytm.get_playlist, pid, limit=200)
    except Exception as e:
        raise HTTPException(502, f"YouTube Music playlist lookup failed: {e}")
    a = pl.get("author")
    owner = ", ".join(x.get("name", "") for x in a) if isinstance(a, list) else (a or {}).get("name", "") if isinstance(a, dict) else (a or "")
    tracks = [{
        "id": t["videoId"], "title": t.get("title"), "artist": _names(t), "album": (t.get("album") or {}).get("name"),
        "album_id": (t.get("album") or {}).get("id"), "duration": t.get("duration_seconds"), "thumb": _thumb(t),
    } for t in pl.get("tracks") or [] if t.get("videoId")]
    return {"name": pl.get("title"), "owner": owner, "image": _thumb(pl), "tracks": tracks}


@app.get("/api/ytm/album/{bid}")
async def ytm_album(bid: str):
    if not re.fullmatch(r"MPREb_[\w-]{6,20}", bid):
        raise HTTPException(400, "Bad album id")
    try:
        a = await asyncio.to_thread(ytm.get_album, bid)
    except Exception as e:
        raise HTTPException(502, f"YouTube Music album lookup failed: {e}")
    img = _thumb(a)
    owner = _names(a)
    tracks = [{
        "id": t["videoId"], "title": t.get("title"), "artist": _names(t) or owner, "album": a.get("title"),
        "album_id": bid, "duration": t.get("duration_seconds"), "thumb": img,
    } for t in a.get("tracks") or [] if t.get("videoId")]
    return {"name": a.get("title"), "owner": owner, "year": a.get("year"), "image": img, "tracks": tracks}


async def proxy_stream(video_id: str, request: Request, video: bool | str = False):
    if not ID_RE.match(video_id):
        raise HTTPException(400, "Bad video id")
    key = (f"v{video if video == 'lite' else ''}:" if video else "") + video_id
    for attempt in (1, 2):
        try:
            s = await get_stream(video_id, video)
        except HTTPException:
            if video != "lite":
                raise
            s = await get_stream(video_id, True)  # no smaller picture available: the normal one is better than an error
        headers = dict(s["headers"])
        if "range" in request.headers:
            headers["Range"] = request.headers["range"]
        client = httpx.AsyncClient(follow_redirects=True, timeout=30)
        r = await client.send(client.build_request(request.method, s["url"], headers=headers), stream=True)
        if r.status_code < 400:
            break
        await r.aclose()
        await client.aclose()
        _cache.pop(key, None)
        if attempt == 2:
            raise HTTPException(502, f"Upstream returned {r.status_code}")
    keep = ("content-type", "content-length", "content-range", "accept-ranges")
    out = {k: v for k, v in r.headers.items() if k.lower() in keep}
    if video and s.get("ext") in ("mp4", "webm") and not out.get("content-type", "").startswith("video/"):
        out = {k: v for k, v in out.items() if k.lower() != "content-type"}
        out["content-type"] = "video/" + s["ext"]  # a wrong or generic type makes some browsers refuse the video

    async def body():
        try:
            async for chunk in r.aiter_raw():
                yield chunk
        finally:
            await r.aclose()
            await client.aclose()

    return StreamingResponse(body(), status_code=r.status_code, headers=out)


@app.api_route("/api/mp3/{video_id}", methods=["GET", "HEAD"])
async def mp3(video_id: str, request: Request):
    """The same audio as MP3, converted while it streams (for AirPlay / HomePod speakers)."""
    if not ID_RE.match(video_id):
        raise HTTPException(400, "Bad video id")
    headers = {"Content-Type": "audio/mpeg", "Cache-Control": "no-store", "Accept-Ranges": "none"}
    if request.method == "HEAD":
        return Response(status_code=200, headers=headers)
    await get_stream(video_id)  # fail early (502) if YouTube won't give the audio
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-loglevel", "error", "-nostdin", "-i", f"http://127.0.0.1:8099/api/audio/{video_id}",
        "-vn", "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", "-ac", "2", "-f", "mp3", "pipe:1",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)

    async def body():
        try:
            while True:
                chunk = await proc.stdout.read(65536)
                if not chunk:
                    break
                yield chunk
        finally:
            if proc.returncode is None:
                proc.kill()
            await proc.wait()

    return StreamingResponse(body(), media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.api_route("/api/audio/{video_id}", methods=["GET", "HEAD"])
async def audio(video_id: str, request: Request):
    return await proxy_stream(video_id, request)


# ───────────────────────── Music video (shown muted in the web UI, in step with the speaker) ─────────────────────────
_video_cache: dict[str, dict] = {}


def _find_video(video_id: str, title: str, artist: str, duration: int | None) -> dict:
    """The official music video for a song: official videos first, then the most viewed one that isn't a lyric video etc."""
    from videopick import OMV, pick_best
    def pack(vid, how, d=None, v=None):
        return {"video_id": vid, "how": how, "duration": d, "views": v}
    cands: list[dict] = []
    try:
        w = ytm.get_watch_playlist(videoId=video_id, limit=1)
        t = (w.get("tracks") or [{}])[0]
        if t.get("videoType") == OMV:
            return pack(video_id, "own")  # the song already is the official video
        cp = t.get("counterpart") or {}
        if cp.get("videoId"):
            cands.append({**cp, "trusted": True})
    except Exception:
        pass
    for q in (f"{artist} {title}".strip(), f"{title} {artist} official music video".strip()):
        try:
            cands += ytm.search(q, filter="videos", limit=15)
        except Exception:
            pass
    best = pick_best(cands, title, artist, duration)
    if not best:
        return pack(None, "none")
    from videopick import views
    return pack(best["videoId"], "official" if best.get("videoType") == OMV else "best", best.get("duration_seconds"), views(best.get("views")))


@app.get("/api/video/info")
async def video_info(id: str, title: str = "", artist: str = "", duration: int | None = None):
    if not ID_RE.match(id):
        raise HTTPException(400, "Bad video id")
    if id not in _video_cache:
        _video_cache[id] = await asyncio.to_thread(_find_video, id, title, artist, duration)
    vid = _video_cache[id].get("video_id")
    if vid and ID_RE.match(vid):
        async def warm():  # look up the stream address now, so the video starts as soon as the page asks for it
            try:
                await get_stream(vid, True)
            except Exception:
                pass
        asyncio.create_task(warm())
    return _video_cache[id]


SYNC_FILE = "/data/video_sync.json"
_sync_cache: dict[str, dict] = {}
_sync_lock = asyncio.Lock()
try:
    with open(SYNC_FILE) as _f:
        _sync_cache.update(json.load(_f))
except (OSError, ValueError):
    pass


async def _pcm(video_id: str, seconds: int):
    """The first minutes of a video's soundtrack as mono floats (decoded by ffmpeg from our own audio stream)."""
    import numpy as np
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-loglevel", "error", "-nostdin", "-i", f"http://127.0.0.1:8099/api/audio/{video_id}",
        "-t", str(seconds), "-vn", "-ac", "1", "-ar", "12000", "-f", "f32le", "pipe:1",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        data, _ = await asyncio.wait_for(proc.communicate(), timeout=120)
    except asyncio.TimeoutError:
        proc.kill()
        raise HTTPException(504, "Timed out reading the audio")
    return np.frombuffer(data, dtype=np.float32)


@app.get("/api/video/sync")
async def video_sync(song: str, video: str):
    """Where the song sits in the music video's soundtrack: video time = song time + offset (see align.py)."""
    if not ID_RE.match(song) or not ID_RE.match(video):
        raise HTTPException(400, "Bad video id")
    if song == video:
        return {"ok": True, "offset": 0.0, "segments": [{"from": 0.0, "offset": 0.0}], "same": True}
    key = f"{song}|{video}"
    if key in _sync_cache:
        return _sync_cache[key]
    try:
        import align  # needs numpy
    except ImportError:
        return {"ok": False, "reason": "numpy isn't installed in this app"}
    async with _sync_lock:  # one analysis at a time: it is the heaviest thing the app does
        if key in _sync_cache:
            return _sync_cache[key]
        a, v = await asyncio.gather(_pcm(song, 180), _pcm(video, 260))
        res = await asyncio.to_thread(align.align, a, v)
        _log_sync = {k: (round(x, 3) if isinstance(x, float) else x) for k, x in res.items() if k != "segments"}
        print(f"SpotTube sync {key}: {_log_sync} segments={[(round(s['from']), round(s['offset'], 2)) for s in res.get('segments', [])]}", flush=True)
        _sync_cache[key] = res
        try:
            with open(SYNC_FILE, "w") as f:
                json.dump(_sync_cache, f)
        except OSError:
            pass
        return res


_viz_cache: dict[str, dict] = {}


@app.get("/api/viz/{song_id}")
async def viz(song_id: str):
    """Equaliser levels for a song (see viz.py): {fps, bands, data: base64 of frames x bands bytes}."""
    if not ID_RE.match(song_id):
        raise HTTPException(400, "Bad video id")
    if song_id in _viz_cache:
        return _viz_cache[song_id]
    try:
        import viz as vz  # needs numpy
    except ImportError:
        raise HTTPException(501, "numpy isn't installed in this app")
    async with _sync_lock:  # shares the one-heavy-job-at-a-time lock with the video sync
        if song_id in _viz_cache:
            return _viz_cache[song_id]
        pcm = await _pcm(song_id, 600)
        levels = await asyncio.to_thread(vz.analyse, pcm)
        if not len(levels):
            raise HTTPException(502, "Couldn't read the song's audio")
        import base64
        res = {"fps": vz.FPS, "bands": vz.BANDS, "data": base64.b64encode(levels.tobytes()).decode()}
        if len(_viz_cache) >= 12:
            _viz_cache.pop(next(iter(_viz_cache)))
        _viz_cache[song_id] = res
        return res


@app.api_route("/api/video/{video_id}", methods=["GET", "HEAD"])
async def video_stream(video_id: str, request: Request, lite: bool = False):
    """lite=1: a smaller (480p, H.264) picture for devices that can't play the 720p one."""
    return await proxy_stream(video_id, request, video="lite" if lite else True)


# ───────────────────────── Playback API ─────────────────────────
class Track(BaseModel):
    id: str | None = None
    title: str
    artist: str = ""
    album: str | None = None
    album_id: str | None = None
    spotify_id: str | None = None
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
        await start_with_retry(req.entity_id, room, tracks[0])
    save_rooms()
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
        await ha_call_retry("media_play", {"entity_id": ent})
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
    save_rooms()
    return {"ok": True}


@app.post("/api/stop_all")
async def stop_all():
    """Stop every speaker that is playing SpotTube and empty every queue (also for speakers that started by themselves)."""
    stopped: list[str] = []
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(f"{HA_API}/states", headers=_ha_headers())
    states = r.json() if r.status_code == 200 else []
    for s in states:
        eid = s.get("entity_id", "")
        if not eid.startswith("media_player.") or s.get("state") in ("off", "unavailable", "unknown", "standby"):
            continue
        cid = (s.get("attributes") or {}).get("media_content_id")
        room = rooms.get(eid)
        ours = (isinstance(cid, str) and _is_ours(cid)) or (room is not None and room.current is not None and s.get("state") in LIVE + ("paused",))
        if ours:
            try:
                await ha_call("media_stop", {"entity_id": eid})
                stopped.append(eid)
            except HTTPException as e:
                _log(f"stop all: couldn't stop {eid}: {e.detail}")
    for room in rooms.values():
        room.current, room.queue, room.history = None, [], []
    save_rooms()
    _log(f"stop all: stopped {stopped or 'nothing'} and emptied every queue")
    return {"stopped": stopped}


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
        "queue": (room.queue[:100] if room else []),
        "queue_total": len(room.queue) if room else 0,
        "can_prev": bool(room and room.history),
    }


class QueueOp(BaseModel):
    entity_id: str
    index: int


@app.post("/api/queue/remove")
async def queue_remove(req: QueueOp):
    room = room_for(req.entity_id)
    if not 0 <= req.index < len(room.queue):
        raise HTTPException(404, "That song is no longer in the queue")
    room.queue.pop(req.index)
    save_rooms()
    return {"ok": True}


@app.post("/api/queue/jump")
async def queue_jump(req: QueueOp):
    """Play a queued song now; the songs before it count as played."""
    room = room_for(req.entity_id)
    if not 0 <= req.index < len(room.queue):
        raise HTTPException(404, "That song is no longer in the queue")
    skipped, room.queue = room.queue[:req.index], room.queue[req.index:]
    if room.current:
        room.history.append(room.current)
    room.history.extend(skipped)
    await start_track(req.entity_id, room, room.queue.pop(0))
    save_rooms()
    return {"ok": True}


# ───────────────────────── Spotify (web-player channel, sp_dc cookie) ─────────────────────────
sp = SpotifyWeb(SP_FILE)


def sp_guard(fn):
    """Turn Spotify client errors into HTTP errors the UI can show."""
    @functools.wraps(fn)
    async def wrapper(*a, **kw):
        if not sp.connected:
            raise HTTPException(401, "Spotify is not connected")
        try:
            return await fn(*a, **kw)
        except AuthError as err:
            raise HTTPException(401, str(err)) from err
        except ApiError as err:
            raise HTTPException(err.status if err.status in (404, 429) else 502, str(err)) from err
        except httpx.HTTPError as err:
            raise HTTPException(502, f"Couldn't reach Spotify: {err}") from err
    return wrapper


@app.get("/api/spotify/status")
async def sp_status():
    return {"connected": sp.connected, "name": sp.name}


class LoginReq(BaseModel):
    cookie: str


@app.post("/api/spotify/login")
async def sp_login(req: LoginReq):
    try:
        name = await sp.login(req.cookie)
    except AuthError as err:
        raise HTTPException(400 if err.refused else 502, str(err)) from err
    except ApiError as err:
        raise HTTPException(502, str(err)) from err
    except httpx.HTTPError as err:
        raise HTTPException(502, f"Couldn't reach Spotify: {err}") from err
    return {"ok": True, "name": name}


@app.post("/api/spotify/logout")
async def sp_logout():
    sp.logout()
    return {"ok": True}


_tz_cache = {"v": ""}


async def ha_timezone() -> str:
    if not _tz_cache["v"]:
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                r = await c.get(f"{HA_API}/config", headers=_ha_headers())
            _tz_cache["v"] = r.json().get("time_zone") or "UTC"
        except Exception:
            return "UTC"
    return _tz_cache["v"]


_home_logged = {"done": False}


@app.get("/api/spotify/home")
@sp_guard
async def sp_home(debug: bool = False):
    data = await sp.home_data(await ha_timezone())
    summary = summarize_home(data)
    if debug:
        return summary
    if not _home_logged["done"]:  # once per start: what Spotify's home feed held, for diagnosing missing shelves
        _home_logged["done"] = True
        print("SpotTube: Spotify home feed sections:", json.dumps(summary), flush=True)
    return parse_home(data)


@app.get("/api/spotify/new-releases")
@sp_guard
async def sp_new_releases():
    return await sp.whats_new()


@app.get("/api/spotify/upcoming")
@sp_guard
async def sp_upcoming():
    return await sp.upcoming()


@app.get("/api/spotify/playlists")
@sp_guard
async def sp_playlists():
    return await sp.playlists()


@app.get("/api/spotify/albums")
@sp_guard
async def sp_albums():
    return await sp.albums()


@app.get("/api/spotify/liked")
@sp_guard
async def sp_liked(offset: int = 0):
    return await sp.liked(offset)


@app.get("/api/spotify/playlist/{pid}")
@sp_guard
async def sp_playlist(pid: str):
    if not re.fullmatch(r"[A-Za-z0-9]{22}", pid):
        raise HTTPException(400, "Bad playlist id")
    return await sp.playlist(pid)


@app.get("/api/spotify/album/{aid}")
@sp_guard
async def sp_album(aid: str):
    if not re.fullmatch(r"[A-Za-z0-9]{22}", aid):
        raise HTTPException(400, "Bad album id")
    return await sp.album(aid)


class SaveReq(BaseModel):
    kind: str  # track | album
    id: str | None = None  # a Spotify id, when we have one
    title: str = ""
    artist: str = ""
    duration: int | None = None
    saved: bool = True


async def spotify_target(kind: str, sid: str | None, title: str, artist: str, duration: int | None) -> str | None:
    if sid and re.fullmatch(r"[A-Za-z0-9]{22}", sid):
        return sid
    return await sp.find(kind, title, artist, duration) if title else None


@app.post("/api/spotify/save")
@sp_guard
async def sp_save(req: SaveReq):
    """Like / unlike a song, or save / remove an album. Works for YouTube Music items by matching them on Spotify."""
    if req.kind not in ("track", "album"):
        raise HTTPException(400, "kind must be track or album")
    sid = await spotify_target(req.kind, req.id, req.title, req.artist, req.duration)
    if not sid:
        raise HTTPException(404, "Couldn't find this on Spotify, so it can't be added to your library.")
    await sp.set_saved(req.kind, [sid], req.saved)
    return {"id": sid, "saved": req.saved}


class SavedReq(BaseModel):
    kind: str
    ids: list[str]


@app.post("/api/spotify/saved")
@sp_guard
async def sp_saved(req: SavedReq):
    if req.kind not in ("track", "album"):
        raise HTTPException(400, "kind must be track or album")
    ids = [i for i in req.ids if re.fullmatch(r"[A-Za-z0-9]{22}", i)][:50]
    return await sp.are_saved(req.kind, ids)


@app.post("/api/spotify/lookup")
@sp_guard
async def sp_lookup(req: SaveReq):
    """The Spotify id (and saved state) for a YouTube Music song or album, for the heart / save buttons."""
    sid = await spotify_target(req.kind, req.id, req.title, req.artist, req.duration)
    if not sid:
        return {"id": None, "saved": False}
    return {"id": sid, "saved": (await sp.are_saved(req.kind, [sid])).get(sid, False)}


# ───────── party mode: guests add songs from their phones (see party.py) ─────────
import ipaddress
from party import Party, clean_text, safe_track

party = Party(os.path.join(DATA_DIR, "party.json"))
LOCK_ADMIN = os.environ.get("LOCK_ADMIN", "").lower() in ("1", "true", "yes")
_BASE_HOST = (BASE_URL.split("//")[-1].split("/")[0].split(":")[0]) if BASE_URL else ""
_guest_state_cache: dict[str, tuple[float, dict]] = {}


def _guest_ok(t: str | None) -> None:
    if not party.cfg["enabled"]:
        raise HTTPException(403, "Party mode is switched off right now.")
    if not party.token_ok(t):
        raise HTTPException(403, "This QR code isn't valid any more. Ask the host for a new one.")


def party_url() -> str:
    return f"{BASE_URL.rstrip('/')}/guest?t={party.cfg['token']}" if BASE_URL else ""


class PartyReq(BaseModel):
    enabled: bool | None = None
    entity_id: str | None = None
    per_guest: int | None = None
    window_min: int | None = None
    max_queue: int | None = None
    max_minutes: int | None = None


@app.get("/api/party")
async def party_get():
    return {**{k: v for k, v in party.cfg.items() if k != "token"}, "url": party_url(), "guests": party.guest_list(),
            "base_url_set": bool(BASE_URL), "locked": LOCK_ADMIN}


@app.post("/api/party")
async def party_set(req: PartyReq):
    party.update(req.model_dump())
    return await party_get()


@app.post("/api/party/reset")
async def party_reset():
    party.reset_token()
    return await party_get()


@app.get("/guest")
async def guest_page():
    from fastapi.responses import HTMLResponse
    html = open(os.path.join(os.path.dirname(__file__), "static", "guest.html"), encoding="utf-8").read()
    ver = os.environ.get("APP_VERSION") or "dev"
    html = html.replace('href="guest.css"', f'href="guest.css?v={ver}"').replace('src="guest.js"', f'src="guest.js?v={ver}"')
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.get("/api/guest/state")
async def guest_state(request: Request, t: str = "", gid: str = ""):
    _guest_ok(t)
    ent = party.cfg["entity_id"]
    room = rooms.get(ent)
    cached = _guest_state_cache.get(ent)
    if cached and time.monotonic() - cached[0] < 3:
        playing = cached[1]
    else:
        st = await ha_state(ent) if ent else None
        playing = {"state": st["state"] if st else None}
        _guest_state_cache[ent] = (time.monotonic(), playing)
    pick = lambda x: {k: x.get(k) for k in ("title", "artist", "thumb", "by", "duration")}
    left, wait = party.allowance(gid[:64], request.client.host if request.client else "?")
    return {"state": playing["state"], "current": pick(room.current) if room and room.current else None,
            "queue": [pick(x) for x in (room.queue[:30] if room else [])], "queue_total": len(room.queue) if room else 0,
            "left": left, "wait": wait, "per_guest": party.cfg["per_guest"], "window_min": party.cfg["window_min"]}


@app.get("/api/guest/search")
async def guest_search(request: Request, t: str = "", q: str = "", gid: str = ""):
    _guest_ok(t)
    q = q.strip()[:100]
    if not q:
        return {"songs": []}
    if not party.search_ok((gid[:64] or "?") + "|" + (request.client.host if request.client else "?")):
        raise HTTPException(429, "Slow down a little. Try again in a few seconds.")
    raw = await asyncio.to_thread(ytm.search, q, filter="songs", limit=15)
    return {"songs": [{
        "id": r["videoId"], "title": r.get("title"), "artist": _names(r), "album": (r.get("album") or {}).get("name"),
        "duration": r.get("duration_seconds"), "thumb": _thumb(r),
    } for r in raw if r.get("videoId")]}


class GuestAdd(BaseModel):
    gid: str
    name: str = ""
    track: dict


@app.post("/api/guest/add")
async def guest_add(request: Request, body: GuestAdd, t: str = ""):
    _guest_ok(t)
    ent = party.cfg["entity_id"]
    if not ent:
        raise HTTPException(409, "The host hasn't picked a speaker yet.")
    gid, name = body.gid[:64], clean_text(body.name, 24) or "Guest"
    ip = request.client.host if request.client else "?"
    track = safe_track(body.track, name)
    if not track:
        raise HTTPException(400, "That song couldn't be added.")
    room = room_for(ent)
    if any(x.get("id") == track["id"] for x in room.queue) or (room.current and room.current.get("id") == track["id"]):
        raise HTTPException(409, "That song is already playing or in the queue.")
    if sum(1 for t in room.queue if t.get("by")) >= party.cfg["max_queue"]:  # only guest songs count, not your own queue
        raise HTTPException(429, "The queue is full right now. Try again after a few songs have played.")
    mx = party.cfg["max_minutes"]
    if mx and (track.get("duration") or 0) > mx * 60:
        raise HTTPException(400, f"That one is too long (the limit is {mx} minutes).")
    left, wait = party.allowance(gid, ip)
    if left <= 0:
        raise HTTPException(429, f"You've added {party.cfg['per_guest']} songs. You can add another in {max(1, round(wait / 60))} min.")
    # Guest songs go in after YOUR next song (and after guest songs already waiting there), so you stay in charge of what's next
    i = 0
    while i < len(room.queue) and room.queue[i].get("by"):
        i += 1
    if i < len(room.queue):
        i += 1
    while i < len(room.queue) and room.queue[i].get("by"):
        i += 1
    room.queue.insert(i, track)
    party.record_add(gid, name, ip)
    if not room.current:
        try:
            await advance(ent, room)  # nothing playing: start it. If the speaker refuses, the watcher keeps trying
        except HTTPException:
            pass
    save_rooms()
    left, wait = party.allowance(gid, ip)
    return {"ok": True, "left": left, "wait": wait, "position": i + 1}


@app.middleware("http")
async def lock_admin_to_ha(request: Request, call_next):
    """Optional (the lock_admin setting): only Home Assistant itself may use the controls; guests and speakers keep their own doors."""
    if LOCK_ADMIN:
        p = request.url.path
        host = request.client.host if request.client else ""
        try:
            ip = ipaddress.ip_address(host)
            # Home Assistant itself shows up as a Docker address, or as the machine's own address (the one in base_url)
            inside = ip.is_loopback or ip in ipaddress.ip_network("172.16.0.0/12") or host == _BASE_HOST
        except ValueError:
            inside = False
        if not inside and not p.startswith(("/guest", "/api/guest/", "/api/audio/", "/api/mp3/", "/api/health")):
            from fastapi.responses import PlainTextResponse
            return PlainTextResponse("SpotTube's controls are locked to Home Assistant. Open SpotTube from the sidebar in Home Assistant.", status_code=403)
    return await call_next(request)


@app.middleware("http")
async def no_stale_pages(request: Request, call_next):
    """Make browsers (and the Home Assistant app's web view) re-check the page files, so an update shows up straight away."""
    resp = await call_next(request)
    if not request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/")
@app.get("/index.html")
async def index_page():
    """The page itself, never cached, with the script and style addresses carrying the version so an update can't show old files."""
    from fastapi.responses import HTMLResponse
    ver = os.environ.get("APP_VERSION") or "dev"
    html = open(os.path.join(os.path.dirname(__file__), "static", "index.html"), encoding="utf-8").read()
    html = html.replace('href="app.css"', f'href="app.css?v={ver}"').replace('src="app.js"', f'src="app.js?v={ver}"')
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static"), html=True), name="ui")
