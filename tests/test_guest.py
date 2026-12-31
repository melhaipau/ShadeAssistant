"""Offline check of the guest endpoints (party mode), with Home Assistant and FastAPI stubbed."""
import asyncio, os, sys, tempfile, types

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "shadetube", "app")
sys.path.insert(0, ROOT)
os.environ["BASE_URL"] = "http://192.168.1.11:8099"


def stub(name, **attrs):
    mod = types.ModuleType(name)
    mod.__dict__.update(attrs)
    sys.modules[name] = mod
    return mod


class _Any:
    def __init__(self, *a, **k): pass
    def __call__(self, *a, **k): return lambda f: f
    def __getattr__(self, n): return _Any()


class HTTPException(Exception):
    def __init__(self, status_code, detail=""): self.status_code, self.detail = status_code, detail


class _Req:
    def __init__(self, host="192.168.1.50"): self.client = types.SimpleNamespace(host=host)


for n in ("httpx", "yt_dlp", "ytmusicapi"):
    stub(n, **{"AsyncClient": _Any, "YTMusic": _Any, "HTTPError": Exception, "YoutubeDL": _Any, "Response": _Any})
stub("fastapi", FastAPI=_Any, HTTPException=HTTPException, Request=_Any)
stub("fastapi.responses", StreamingResponse=_Any, Response=_Any, HTMLResponse=_Any, PlainTextResponse=_Any)
stub("fastapi.staticfiles", StaticFiles=_Any)
class _Model:
    def __init__(self, **k): self.__dict__.update(k)
stub("pydantic", BaseModel=_Model)
import main  # noqa: E402

failures = 0
def check(name, ok):
    global failures
    print(("ok   " if ok else "FAIL ") + name)
    failures += 0 if ok else 1

ENT = "media_player.kitchen_homepods"
main.party = main.Party(os.path.join(tempfile.mkdtemp(), "party.json"))
STARTED = []
async def fake_state(_): return {"state": "playing", "attributes": {}}
async def fake_advance(entity, room):
    room.current = room.queue.pop(0); STARTED.append(room.current["title"])
main.ha_state, main.advance = fake_state, fake_advance
main.save_rooms = lambda: None
main.rooms.clear()

def song(i, **k):
    return {"id": "abcdefghij" + str(i % 10), "title": f"Song {i}", "artist": "Band", "duration": 200, "thumb": "https://i.ytimg.com/vi/x/mq.jpg", **k}
def add(gid, track, name="Sam", ip="192.168.1.50", t=None):
    return main.guest_add(_Req(ip), main._Model(gid=gid, name=name, track=track) if hasattr(main, "_Model") else _Model(gid=gid, name=name, track=track), t=t if t is not None else main.party.cfg["token"])
def run(c):
    try: return asyncio.run(c), None
    except HTTPException as e: return None, e

tok = main.party.cfg["token"]
_, e = run(add("g1", song(1)))
check("party off: guests are turned away", e is not None and e.status_code == 403)
main.party.update({"enabled": True, "entity_id": ENT, "per_guest": 2, "max_queue": 3, "max_minutes": 5})
_, e = run(add("g1", song(1), t="wrong"))
check("wrong code is refused", e is not None and e.status_code == 403)
r, e = run(add("g1", song(1)))
check("first song starts playing straight away, named after the guest", e is None and STARTED == ["Song 1"] and main.rooms[ENT].current["by"] == "Sam")
r, e = run(add("g1", song(2)))
check("second song is queued", e is None and [x["title"] for x in main.rooms[ENT].queue] == ["Song 2"] and r["left"] == 0)
_, e = run(add("g1", song(3)))
check("over the guest's limit: told to wait", e is not None and e.status_code == 429 and "another" in e.detail)
_, e = run(add("g2", song(2), ip="192.168.1.51"))
check("same song again is refused", e is not None and e.status_code == 409)
_, e = run(add("g2", song(1), ip="192.168.1.51"))
check("the song that is playing is refused too", e is not None and e.status_code == 409)
_, e = run(add("g2", song(4, duration=900), ip="192.168.1.51"))
check("too long is refused", e is not None and e.status_code == 400)
r, e = run(add("g2", song(5), name="<b>Alex</b>", ip="192.168.1.51"))
check("names are cleaned", e is None and main.rooms[ENT].queue[-1]["by"] == "bAlex/b")
r, e = run(add("g3", song(6), name="Kim", ip="192.168.1.52"))
_, e = run(add("g4", song(7), name="Lee", ip="192.168.1.53"))
check("full of guest songs is refused", e is not None and e.status_code == 429 and "full" in e.detail)
_, e = run(add("g5", {"id": "../../etc", "title": "x"}, ip="192.168.1.54"))
check("rubbish track is refused", e is not None and e.status_code == 400)
st, e = run(main.guest_state(_Req(), t=tok, gid="g1"))
check("state shows now playing, queue and allowance", e is None and st["current"]["title"] == "Song 1" and len(st["queue"]) == 3 and st["left"] == 0 and "id" not in st["current"])
_, e = run(main.guest_state(_Req(), t="nope", gid="g1"))
check("state needs the code", e is not None and e.status_code == 403)
main.party.reset_token()
_, e = run(main.guest_state(_Req(), t=tok, gid="g1"))
check("a new code kills the old one", e is not None and e.status_code == 403)
p, _ = run(main.party_get())
check("admin view has the link and no secret field", p["url"].startswith("http://192.168.1.11:8099/guest?t=") and "token" not in p)
async def through(path, host):
    called = []
    async def nxt(_): called.append(1); return "ok"
    req = types.SimpleNamespace(url=types.SimpleNamespace(path=path), client=types.SimpleNamespace(host=host))
    await main.lock_admin_to_ha(req, nxt)
    return bool(called)
main.LOCK_ADMIN = False
check("lock off: everything reachable", asyncio.run(through("/api/stop_all", "192.168.1.60")))
main.LOCK_ADMIN = True
check("lock on: a phone on the Wi-Fi can't use the controls", not asyncio.run(through("/api/stop_all", "192.168.1.60")) and not asyncio.run(through("/", "192.168.1.60")))
check("lock on: Home Assistant (ingress and the host) still can", asyncio.run(through("/api/stop_all", "172.30.32.2")) and asyncio.run(through("/api/stop_all", "127.0.0.1")))
check("lock on: the machine itself (its base_url address) can too", asyncio.run(through("/api/stop_all", "192.168.1.11")))
check("lock on: the guest page, guest API and speaker audio stay open", all(asyncio.run(through(x, "192.168.1.60")) for x in ("/guest", "/guest.js", "/api/guest/add", "/api/audio/abc", "/api/mp3/abc")))
main.LOCK_ADMIN = False
# ordering: guest songs go after the owner's next song
main.party.update({"per_guest": 10, "max_queue": 50})
main.rooms[ENT].queue = [{"id": "ownerAAAAA1", "title": "Own1"}, {"id": "ownerAAAAA2", "title": "Own2"}]
run(add("o1", song(21, id="newsong21ab"), name="A", ip="10.1.1.1")); run(add("o2", song(22, id="newsong22ab"), name="B", ip="10.1.1.2"))
check("guest songs go after my next song, in order", [x["title"] for x in main.rooms[ENT].queue] == ["Own1", "Song 21", "Song 22", "Own2"])
r, e = run(add("o3", song(23, id="newsong23ab"), name="C", ip="10.1.1.3"))
check("reported position is right", r["position"] == 4)

print("\n%d failure(s)" % failures)
sys.exit(1 if failures else 0)
