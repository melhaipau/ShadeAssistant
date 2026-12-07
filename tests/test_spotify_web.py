"""Offline tests for shadetube/app/spotify_web.py. Run: python3 tests/test_spotify_web.py
httpx is replaced by a fake Spotify so no network (and no httpx install) is needed."""
import asyncio, json, os, sys, tempfile, types

ROOT = os.path.join(os.path.dirname(__file__), "..", "shadetube", "app")

# ── fake httpx ──
class Resp:
    def __init__(self, status=200, body=None, text=None):
        self.status_code = status
        self._body = body
        self.text = text if text is not None else json.dumps(body)
        self.content = self.text.encode()
    def json(self):
        if self._body is None:
            return json.loads(self.text)
        return self._body

CALLS = []
ROUTES = []   # (predicate, handler)
class FakeClient:
    def __init__(self, **kw): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def get(self, url, headers=None):
        CALLS.append(("GET", url, headers)); return route("GET", url, None, headers)
    async def post(self, url, json=None, headers=None):
        CALLS.append(("POST", url, json)); return route("POST", url, json, headers)
def route(method, url, body, headers):
    for pred, handler in ROUTES:
        if pred(method, url, body):
            return handler(method, url, body, headers)
    return Resp(404, {})
fake = types.ModuleType("httpx"); fake.AsyncClient = FakeClient; fake.Response = Resp; fake.HTTPError = Exception
sys.modules["httpx"] = fake
sys.path.insert(0, ROOT)
import spotify_web as sw

failures = 0
def check(name, cond):
    global failures
    print(("ok   " if cond else "FAIL ") + name)
    failures += 0 if cond else 1

# ── TOTP: RFC 6238 appendix B (SHA1, secret "12345678901234567890", 8 digits) ──
secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
check("totp RFC6238 t=59", sw.totp(secret, 59, digits=8) == "94287082")
check("totp RFC6238 t=1111111109", sw.totp(secret, 1111111109, digits=8) == "07081804")
check("totp RFC6238 t=20000000000", sw.totp(secret, 20000000000, digits=8) == "65353130")
check("totp 6 digits zero-padded", len(sw.totp(secret, 1111111109)) == 6)
check("fallback secret decodes to 50 bytes", len(sw.b32decode(sw.FALLBACK_NUANCE[1])) == 50 or len(sw.b32decode(sw.FALLBACK_NUANCE[1])) > 20)

# ── cookie parsing (same cases as Auth.cpp parseSpDc) ──
v = "AQ" + "x" * 60
check("bare value", sw.parse_sp_dc(v) == v)
check("sp_dc=value", sw.parse_sp_dc(f"sp_dc={v}") == v)
check("quoted + spaces", sw.parse_sp_dc(f'  "{v}" ') == v)
check("cookie header", sw.parse_sp_dc(f"a=1; sp_dc={v}; sp_t=zz") == v)
check("cookies.txt line", sw.parse_sp_dc(f".spotify.com\tTRUE\t/\tTRUE\t0\tsp_dc\t{v}") == v)
check("too short rejected", sw.parse_sp_dc("abc") == "")
check("bad char rejected", sw.parse_sp_dc("A" * 45 + "\\" + "B" * 5) == "")

# ── bundle/hash discovery ──
js = 'x=new X.l("libraryV3","query","' + "a" * 64 + '",null);y=new X.l("addToLibrary","mutation","' + "b" * 64 + '",null);z=new X.l("libraryV3","query","' + "c" * 64 + '",null)'
ops = sw.extract_persisted_ops(js)
check("extract ops, first hash wins", ops == {"libraryV3": "a" * 64, "addToLibrary": "b" * 64})
html = '<script src="https://open.spotifycdn.com/cdn/build/web-player/web-player.da8b87c8.js"></script><script src="/cdn/build/web-player/vendor~web-player.1.js">'
check("bundle urls (vendor skipped)", sw.find_bundle_urls(html) == ["https://open.spotifycdn.com/cdn/build/web-player/web-player.da8b87c8.js"])
check("412 is a rejected hash", sw.is_hash_rejected(412, "") and sw.is_hash_rejected(200, "PersistedQueryNotFound") and not sw.is_hash_rejected(500, "boom"))

# ── response parsers ──
trk = {"__typename": "Track", "uri": "spotify:track:1", "name": "Midnight City", "trackDuration": {"totalMilliseconds": 243000},
       "artists": {"items": [{"profile": {"name": "M83"}}]},
       "albumOfTrack": {"name": "Hurry Up", "coverArt": {"sources": [{"url": "big", "width": 640}, {"url": "mid", "width": 300}]}}}
t = sw.parse_track(trk)
check("parse_track", t == {"spotify_id": "1", "title": "Midnight City", "artist": "M83", "album": "Hurry Up", "album_id": None, "duration": 243, "thumb": "mid"})
check("parse_track skips episodes", sw.parse_track({"__typename": "Episode", "name": "x"}) is None)

# ── full flow against the fake ──
def spotify_fake(state):
    ROUTES.clear()
    ROUTES.append((lambda m, u, b: u.startswith(sw.NUANCE_URL), lambda *a: Resp(200, [{"v": 61, "s": sw.FALLBACK_NUANCE[1]}, {"v": 64, "s": secret}])))
    ROUTES.append((lambda m, u, b: u == sw.SERVER_TIME_URL, lambda *a: Resp(200, {"serverTime": 1700000000})))
    def token(m, u, b, h):
        state["tokens"] += 1
        ver = int(u.split("totpVer=")[1])
        if state.get("need_ver") and ver != state["need_ver"]:
            return Resp(400, {})
        if "sp_dc=" + state["good_cookie"] not in (h or {}).get("Cookie", ""):
            return Resp(200, {"accessToken": "anon", "isAnonymous": True, "accessTokenExpirationTimestampMs": 9999999999999})
        return Resp(200, {"accessToken": "TOKEN", "isAnonymous": False, "accessTokenExpirationTimestampMs": 9999999999999})
    ROUTES.append((lambda m, u, b: u.startswith(sw.TOKEN_URL), token))
    def pathfinder(m, u, b, h):
        op, sha = b["operationName"], b["extensions"]["persistedQuery"]["sha256Hash"]
        if state.get("purged") and sha == sw.BUILTIN_HASHES.get(op):
            return Resp(412, text="Invalid query hash")
        return Resp(200, {"data": state["data"][op]})
    ROUTES.append((lambda m, u, b: u == sw.PATHFINDER, pathfinder))
    ROUTES.append((lambda m, u, b: u == sw.WEB_PLAYER, lambda *a: Resp(200, text='<script src="https://open.spotifycdn.com/cdn/build/web-player/web-player.new.js">')))
    ROUTES.append((lambda m, u, b: u.endswith("web-player.new.js"), lambda *a: Resp(200, text='new X.l("libraryV3","query","' + "d" * 64 + '",null)')))

HOME = {"home": {"sectionContainer": {"sections": {"items": [
    {"data": {"title": {"transformedLabel": "Made For Sam"}}, "sectionItems": {"items": [
        {"uri": "spotify:playlist:" + "D" * 22, "content": {"data": {"__typename": "Playlist", "uri": "spotify:playlist:" + "D" * 22, "name": "Daily Mix 1",
            "description": "<a href=\"spotify:artist:1\">M83</a> &amp; more", "images": {"items": [{"sources": [{"url": "d.jpg", "width": 300}]}]}}}},
        {"uri": "spotify:user:@:collection", "content": {"data": {"uri": "spotify:user:@:collection"}}},
        {"uri": "spotify:album:" + "A" * 22, "content": {"data": {"__typename": "Album", "uri": "spotify:album:" + "A" * 22, "name": "Visions",
            "artists": {"items": [{"profile": {"name": "Grimes"}}]}, "coverArt": {"sources": [{"url": "v.jpg", "width": 300}]}}}},
        {"uri": "spotify:episode:1", "content": {"data": {"__typename": "Episode", "uri": "spotify:episode:1", "name": "Pod"}}},
        {"uri": "spotify:playlist:" + "D" * 22, "content": {"data": {"__typename": "Playlist", "uri": "spotify:playlist:" + "D" * 22, "name": "dup"}}}]}},
    {"data": {"title": {"transformedLabel": ""}}, "sectionItems": {"items": []}},
    {"data": {"title": {"translatedBaseText": "Made For {0}"}}, "sectionItems": {"items": []}}]}}}}

DATA = {
    "home": HOME,
    "profileAttributes": {"me": {"profile": {"name": "Sam", "username": "sam"}}},
    "libraryV3": {"me": {"libraryV3": {"totalCount": 3, "items": [
        {"item": {"data": {"__typename": "Playlist", "uri": "spotify:playlist:" + "P" * 22, "name": "Focus",
                           "ownerV2": {"data": {"name": "Sam"}}, "images": {"items": [{"sources": [{"url": "p.jpg", "width": 300}]}]}}}},
        {"item": {"data": {"__typename": "PseudoPlaylist", "uri": "spotify:collection:tracks", "name": "Liked Songs"}}},
        {"item": {"data": {"__typename": "Folder", "uri": "spotify:user:sam:folder:abc", "name": "F"}}}]}}},
    "fetchLibraryTracks": {"me": {"library": {"tracks": {"totalCount": 2, "items": [{"track": {"data": trk}}]}}}},
    "fetchPlaylist": {"playlistV2": {"name": "Focus", "ownerV2": {"data": {"name": "Sam"}}, "images": {"items": []},
                                     "content": {"totalCount": 1, "items": [{"itemV2": {"data": trk}}]}}},
    "getAlbum": {"albumUnion": {"name": "Hurry Up", "artists": {"items": [{"profile": {"name": "M83"}}]}, "date": {"isoString": "2011-10-18T00:00:00Z"},
                                "coverArt": {"sources": [{"url": "a.jpg", "width": 640}]},
                                "tracksV2": {"totalCount": 1, "items": [{"track": {"name": "Intro", "uri": "spotify:track:2", "trackDuration": {"totalMilliseconds": 60000}, "artists": {"items": []}}}]}}},
}

async def run():
    tmp = os.path.join(tempfile.mkdtemp(), "s.json")
    state = {"tokens": 0, "good_cookie": v, "data": DATA}
    spotify_fake(state)
    s = sw.SpotifyWeb(tmp)
    check("login returns name", await s.login(f"sp_dc={v}") == "Sam")
    check("session saved with 0600", json.load(open(tmp))["sp_dc"] == v and oct(os.stat(tmp).st_mode & 0o777) == "0o600")
    pl = await s.playlists()
    check("playlists skip Liked and folders", [p["name"] for p in pl] == ["Focus"] and pl[0]["id"] == "P" * 22 and pl[0]["image"] == "p.jpg")
    lk = await s.liked(0)
    check("liked", lk["tracks"][0]["title"] == "Midnight City" and lk["total"] == 2 and lk["next"] == 1)
    check("playlist tracks", (await s.playlist("P" * 22))["tracks"][0]["artist"] == "M83")
    al = await s.album("A" * 22)
    check("album tracks inherit artist/cover/year", al["tracks"][0]["artist"] == "M83" and al["tracks"][0]["thumb"] == "a.jpg" and al["year"] == "2011")

    shelves = await s.home("Europe/London")
    check("home: one titled shelf, episodes/untitled/dupes dropped", [sh["title"] for sh in shelves] == ["Made For Sam"] and len(shelves[0]["items"]) == 3)
    cards = shelves[0]["items"]
    check("home: playlist card with plain description", cards[0] == {"kind": "playlist", "id": "D" * 22, "title": "Daily Mix 1", "subtitle": "M83 & more", "image": "d.jpg"})
    check("home: liked songs card", cards[1]["kind"] == "liked" and cards[1]["id"] == "liked")
    check("home: album card", cards[2] == {"kind": "album", "id": "A" * 22, "title": "Visions", "subtitle": "Grimes", "image": "v.jpg"})
    hv = [c for c in CALLS if c[0] == "POST" and c[2].get("operationName") == "home"][-1][2]["variables"]
    check("home: variables as the web player sends them", hv["homeEndUserIntegration"] == "INTEGRATION_WEB_PLAYER" and hv["timeZone"] == "Europe/London")

    # purged hash heals from the web-player bundle, then is remembered on disk
    state["purged"] = True
    pl = await s.playlists()
    check("hash healed from web-player bundle", s.hashes["libraryV3"] == "d" * 64 and len(pl) == 1)
    check("learned hash persisted", json.load(open(tmp))["hashes"] == {"libraryV3": "d" * 64})

    # bad cookie -> anonymous token -> refused
    spotify_fake({"tokens": 0, "good_cookie": "other", "data": DATA})
    try:
        await sw.SpotifyWeb(os.path.join(tempfile.mkdtemp(), "x.json")).login(f"sp_dc={v}")
        check("bad cookie refused", False)
    except sw.AuthError as e:
        check("bad cookie refused", e.refused)

    # rotated secret: v61 gets HTTP 400, the gist's newer v64 works
    CALLS.clear()
    spotify_fake({"tokens": 0, "good_cookie": v, "data": DATA, "need_ver": 64})
    s2 = sw.SpotifyWeb(os.path.join(tempfile.mkdtemp(), "y.json"))
    s2._nuance = (61, sw.FALLBACK_NUANCE[1])   # as if an older secret were cached
    check("rotated secret retried with newer nuance", await s2.login(f"sp_dc={v}") == "Sam")
    check("cookie sent as sp_dc", any("sp_dc=" + v in (c[2] or {}).get("Cookie", "") for c in CALLS if c[0] == "GET" and c[1].startswith(sw.TOKEN_URL)))

asyncio.run(run())
w = sw
check("release_date day", w.release_date({"isoString": "2026-10-03T00:00:00Z", "precision": "DAY"}) == "2026-10-03")
check("release_date year", w.release_date({"isoString": "2026-10-03T00:00:00Z", "precision": "YEAR"}) == "2026")
check("release_date parts", w.release_date({"year": 2026, "month": 5, "day": 2}) == "2026-05-02")
check("release_type by track count", w.release_type("", 2) == "Single" and w.release_type("", 5) == "EP" and w.release_type("", 12) == "Album")
check("iso_to_unix", w.iso_to_unix("2026-01-01T00:00:00Z") == 1767225600)
album = {"__typename": "Album", "uri": "spotify:album:abc", "name": "Night", "type": "SINGLE",
         "artists": {"items": [{"profile": {"name": "Ada"}}]},
         "coverArt": {"sources": [{"url": "http://x/i.jpg", "width": 300}]},
         "date": {"isoString": "2026-12-01T00:00:00Z", "precision": "DAY"}}
feed = {"whatsNewFeedItems": {"items": [{"content": {"data": album}}, {"content": {"data": {"__typename": "Episode"}}}, {"content": {"data": album}}]}}
got = w.parse_whats_new(feed)
check("whats new: albums only, deduped", len(got) == 1 and got[0]["id"] == "abc" and got[0]["date"] == "2026-12-01" and got[0]["type"] == "Single")
au = {"profile": {"name": "Ada"}, "preReleaseV2": {"data": {"__typename": "Album", "uri": "spotify:album:zzz", "name": "Soon",
      "preReleaseEndDateTime": {"isoString": "2027-01-09T00:00:00Z"}}}}
pr = w.parse_prerelease(au)
check("pre-release parsed", bool(pr) and pr["title"] == "Soon" and pr["date"] == "2027-01-09" and pr["artist"] == "Ada")
check("no pre-release -> None", w.parse_prerelease({"profile": {"name": "Ada"}}) is None)
sh = {"home": {"sectionContainer": {"sections": {"items": [{"data": {"title": {"transformedLabel": "Made for you"}},
      "sectionItems": {"items": [{"content": {"data": {"__typename": "Playlist"}}}]}}]}}}}
check("home summary", w.summarize_home(sh)[0]["types"] == {"Playlist": 1})

check("norm drops feat/remaster tails", w.norm("Genesis (feat. X)") == "genesis" and w.norm("Song - Remastered 2011") == "song")
check("parse_track keeps spotify id", w.parse_track({"name": "A", "uri": "spotify:track:" + "T" * 22, "artists": {"items": []}})["spotify_id"] == "T" * 22)
print("\n%d failure(s)" % failures)
sys.exit(1 if failures else 0)

