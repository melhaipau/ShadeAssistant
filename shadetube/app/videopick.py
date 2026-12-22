"""Choosing the real music video for a song out of what YouTube Music offers (not a lyric video, visualiser or cover)."""
from __future__ import annotations

import re

OMV = "MUSIC_VIDEO_TYPE_OMV"          # an official music video
# Things that are not the music video. Each is allowed again when the song's own title has the word.
BAD_WORDS = ("lyric", "lyrics", "visuali", "official audio", "audio only", "karaoke", "reaction", "cover", "slowed", "sped up",
             "nightcore", "8d", "instrumental", "remix", "tutorial", "lesson", "live", "performance", "acoustic", "mashup",
             "reverb", "bass boosted", "behind the scenes", "making of", "teaser", "trailer", "snippet", "preview", "shorts", "fan made")


def norm(text: str) -> str:
    return re.sub(r"[^\w]+", "", (text or "").lower())


def views(text) -> int:
    """'1.2B views' / '345M' / '12,345 views' / 52000 -> a number (0 if unknown)."""
    if isinstance(text, (int, float)):
        return int(text)
    m = re.match(r"\s*([\d.,]+)\s*([kKmMbB]?)", str(text or ""))
    if not m:
        return 0
    num = m.group(1).replace(",", "")
    try:
        x = float(num)
    except ValueError:
        return 0
    return int(x * {"": 1, "k": 1e3, "m": 1e6, "b": 1e9}[m.group(2).lower()])


LYRIC_WORDS = ("lyric", "lyrics", "visuali", "official audio", "audio only")  # fine as a last resort


def is_bad(video_title: str, song_title: str, allow: tuple = ()) -> bool:
    low, own = (video_title or "").lower(), (song_title or "").lower()
    # a word that starts here ("lyrics" for "lyric") but not inside another one ("alive" for "live")
    return any(re.search(r"\b" + re.escape(w), low) and not re.search(r"\b" + re.escape(w), own) for w in BAD_WORDS if w not in allow)


def pick(cands: list[dict], title: str, artist: str, duration: int | None, allow: tuple = ()) -> dict | None:
    """cands: dicts with videoId, title, artists [{name}], views, duration_seconds, videoType, trusted (YouTube Music's own link).
    Official music videos first, then the most viewed; lyric videos and the like are left out."""
    want, first_artist = norm(title), norm(artist.split(",")[0])
    best, best_key = None, None
    for c in cands:
        vid = c.get("videoId")
        if not vid:
            continue
        vt = c.get("title") or ""
        names = norm(" ".join(a.get("name", "") for a in c.get("artists") or []))
        n = norm(vt)
        if is_bad(vt, title, allow):
            continue
        if want and want not in n and not c.get("trusted"):
            continue                                     # another song
        if first_artist and first_artist not in n and first_artist not in names and not c.get("trusted"):
            continue                                     # another artist's song with the same name
        d = c.get("duration_seconds")
        if d and duration and abs(d - duration) > 45 and not c.get("trusted"):
            continue                                     # a different cut (extended, edit, medley)
        omv = c.get("videoType") == OMV
        v = views(c.get("views"))
        if c.get("trusted") and omv:
            v = max(v, 10**12)                           # YouTube Music itself links this one as the song's video
        key = (omv, v)
        if best_key is None or key > best_key:
            best, best_key = c, key
    return best


def pick_best(cands: list[dict], title: str, artist: str, duration: int | None) -> dict | None:
    """A real music video if there is one; failing that the most viewed lyric video / visualiser / official audio."""
    return pick(cands, title, artist, duration) or pick(cands, title, artist, duration, allow=LYRIC_WORDS)
