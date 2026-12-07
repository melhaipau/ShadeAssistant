"""ShadeTube backend: YouTube Music search + audio proxy for Home Assistant speakers."""
import asyncio
import os
import re
import time

import httpx
import yt_dlp
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from ytmusicapi import YTMusic

BASE_URL = os.environ.get("BASE_URL", "").rstrip("/")
DEFAULT_PLAYER = os.environ.get("DEFAULT_PLAYER", "")
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
HA_API = "http://supervisor/core/api"
CACHE_TTL = 3600  # resolved stream URLs live ~6h; refresh hourly to be safe
ID_RE = re.compile(r"^[\w-]{11}$")

app = FastAPI(title="ShadeTube for Home Assistant")
ytm = YTMusic()
_cache: dict[str, dict] = {}
_locks: dict[str, asyncio.Lock] = {}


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
        except Exception as err:  # yt-dlp raises many types
            raise HTTPException(502, f"Could not resolve audio: {err}") from err
        return _cache[video_id]


@app.get("/api/health")
async def health():
    return {"ok": True, "base_url": BASE_URL, "default_player": DEFAULT_PLAYER}


@app.get("/api/search")
async def search(q: str, limit: int = 20):
    if not q.strip():
        return []
    raw = await asyncio.to_thread(ytm.search, q, filter="songs", limit=min(limit, 40))
    out = []
    for r in raw:
        vid = r.get("videoId")
        if not vid:
            continue
        thumbs = r.get("thumbnails") or []
        out.append({
            "id": vid,
            "title": r.get("title"),
            "artist": ", ".join(a["name"] for a in r.get("artists") or []),
            "album": (r.get("album") or {}).get("name"),
            "duration": r.get("duration_seconds"),
            "thumb": thumbs[-1]["url"] if thumbs else None,
        })
    return out


@app.api_route("/api/audio/{video_id}", methods=["GET", "HEAD"])
async def audio(video_id: str, request: Request):
    """Proxy the audio so the speaker only needs to reach this add-on."""
    if not ID_RE.match(video_id):
        raise HTTPException(400, "Bad video id")
    for attempt in (1, 2):
        s = await get_stream(video_id)
        headers = dict(s["headers"])
        if "range" in request.headers:
            headers["Range"] = request.headers["range"]
        client = httpx.AsyncClient(follow_redirects=True, timeout=30)
        r = await client.send(
            client.build_request(request.method, s["url"], headers=headers), stream=True
        )
        if r.status_code < 400:
            break
        await r.aclose()
        await client.aclose()
        _cache.pop(video_id, None)  # stale URL: re-resolve once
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


def _ha_headers():
    return {"Authorization": f"Bearer {SUPERVISOR_TOKEN}"}


@app.get("/api/players")
async def players():
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{HA_API}/states", headers=_ha_headers())
    r.raise_for_status()
    return [
        {"entity_id": s["entity_id"], "name": s["attributes"].get("friendly_name", s["entity_id"])}
        for s in r.json()
        if s["entity_id"].startswith("media_player.")
    ]


class PlayReq(BaseModel):
    entity_id: str
    video_id: str
    title: str | None = None
    artist: str | None = None
    thumb: str | None = None


@app.post("/api/play")
async def play(req: PlayReq):
    if not BASE_URL:
        raise HTTPException(400, "Set 'base_url' in the add-on configuration (e.g. http://192.168.1.10:8099)")
    if not ID_RE.match(req.video_id):
        raise HTTPException(400, "Bad video id")
    extra = {"title": req.title, "thumb": req.thumb}
    payload = {
        "entity_id": req.entity_id,
        "media_content_id": f"{BASE_URL}/api/audio/{req.video_id}",
        "media_content_type": "music",
        "extra": {k: v for k, v in extra.items() if v},
    }
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(f"{HA_API}/services/media_player/play_media", json=payload, headers=_ha_headers())
    if r.status_code >= 400:
        raise HTTPException(502, r.text)
    return {"ok": True}


app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static"), html=True), name="ui")
