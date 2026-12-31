"""Offline check of the queue auto-advance (the watcher), with Home Assistant and FastAPI stubbed."""
import asyncio, os, sys, time, types

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "shadetube", "app")
sys.path.insert(0, ROOT)
os.environ.setdefault("BASE_URL", "http://x:8099")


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


for n in ("httpx", "yt_dlp", "ytmusicapi"):
    stub(n, **{"AsyncClient": _Any, "YTMusic": _Any, "HTTPError": Exception, "YoutubeDL": _Any, "Response": _Any})
stub("fastapi", FastAPI=_Any, HTTPException=HTTPException, Request=_Any)
stub("fastapi.responses", StreamingResponse=_Any, Response=_Any)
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

STATE = {"s": "playing", "pos": 0}
STARTED = []

async def fake_state(_):
    return {"state": STATE["s"], "attributes": {"media_position": STATE["pos"]}}
async def fake_start(entity, room, track):
    STARTED.append(track["title"]); room.current = track
    room.last_state, room.last_pos, room.played, room.seen, room.tick = None, 0.0, 0.0, False, time.monotonic()
async def fake_call(*a, **k): return None
real_start_track = main.start_track
main.ha_state, main.start_track, main.ha_call = fake_state, fake_start, fake_call

async def run(steps):
    """steps: list of (state, position, seconds_to_pretend_passed)"""
    room = main.Room(); room.current = {"title": "A", "duration": 200}; room.queue = [{"title": "B", "duration": 100}]
    room.tick = time.monotonic(); main.rooms.clear(); main.rooms["media_player.x"] = room; STARTED.clear()
    real_sleep, real_mono = asyncio.sleep, time.monotonic
    clock = [real_mono()]
    main.time.monotonic = lambda: clock[0]
    room.tick = room.started = clock[0]
    task = asyncio.create_task(main.watcher())
    async def fast_sleep(_): await real_sleep(0)
    main.asyncio.sleep = fast_sleep
    for state, pos, adv in steps:
        STATE["s"], STATE["pos"] = state, pos
        clock[0] += adv
        for _ in range(5): await real_sleep(0)
    task.cancel(); main.asyncio.sleep, main.time.monotonic = real_sleep, real_mono
    return list(STARTED)

async def main_():
    check("normal end: playing -> idle near the end", await run([("playing", 5, 2), ("playing", 190, 2), ("idle", 190, 2)]) == ["B"])
    check("stale position still advances (played time counts)", await run([("playing", 5, 2)] + [("playing", 5, 2)] * 98 + [("idle", 5, 2)]) == ["B"])
    check("speaker that turns off at the end", await run([("playing", 5, 2), ("playing", 195, 2), ("off", 195, 2)]) == ["B"])
    check("paused parked at the very end", await run([("playing", 150, 2), ("playing", 199, 2), ("paused", 199, 2)]) == ["B"])
    check("user stops it early: no advance", await run([("playing", 5, 2), ("playing", 20, 2), ("idle", 20, 2)]) == [])
    check("user pauses mid-song: no advance", await run([("playing", 5, 2), ("paused", 30, 2), ("paused", 30, 2)]) == [])

async def mp3_fallback():
    main.start_track = real_start_track
    main.NEEDS_MP3.clear(); main.FANOUT.clear(); main.save_flags = lambda: None
    main.BASE_URL = "http://x:8099"
    sent = []
    async def picky(service, data):
        sent.append(data["media_content_id"])
        if "/api/audio/" in data["media_content_id"]:
            raise HTTPException(502, "Home Assistant said: The command to the player failed.")
    main.ha_call = picky
    main.ha_state = fake_state   # no `entity_id` attribute: a single speaker
    room = main.Room()
    track = {"id": "abcdefghijk", "title": "T", "artist": "A"}
    await main.start_track("media_player.homepod", room, track)
    check("refused M4A -> retried as MP3", sent == ["http://x:8099/api/audio/abcdefghijk", "http://x:8099/api/mp3/abcdefghijk"])
    check("speaker remembered as needing MP3", "media_player.homepod" in main.NEEDS_MP3)
    sent.clear()
    await main.start_track("media_player.homepod", room, track)
    check("next song goes straight to MP3", sent == ["http://x:8099/api/mp3/abcdefghijk"])
    async def down(service, data): raise HTTPException(502, "Home Assistant said: unavailable")
    main.ha_call = down; main.NEEDS_MP3.clear()
    try:
        await main.start_track("media_player.dead", room, track); ok = False
    except HTTPException:
        ok = True
    check("a speaker that fails both ways reports the error and isn't remembered", ok and "media_player.dead" not in main.NEEDS_MP3)

async def group_fanout():
    main.NEEDS_MP3.clear(); main.FANOUT.clear()
    sent = []
    async def group_state(entity):
        return {"state": "idle", "attributes": {"entity_id": ["media_player.a", "media_player.b"]} if entity == "media_player.group" else {}}
    async def picky(service, data):
        sent.append((data["entity_id"], data["media_content_id"].split("/api/")[1].split("/")[0]))
        if data["entity_id"] == "media_player.group":
            raise HTTPException(502, "Home Assistant said: The command to the player failed.")
    main.ha_state, main.ha_call = group_state, picky
    room = main.Room(); track = {"id": "abcdefghijk", "title": "T", "artist": "A"}
    await main.start_track("media_player.group", room, track)
    check("group refused -> each member started", {e for e, _ in sent if e != "media_player.group"} == {"media_player.a", "media_player.b"})
    check("group remembered as fan-out", "media_player.group" in main.FANOUT)
    sent.clear()
    await main.start_track("media_player.group", room, track)
    check("next song skips the group call", all(e != "media_player.group" for e, _ in sent) and len(sent) == 2)
    async def one_bad(service, data):
        if data["entity_id"] == "media_player.a": raise HTTPException(502, "x")
    main.ha_call = one_bad
    await main.start_track("media_player.group", room, track)
    check("one member failing doesn't stop the others", True)

async def foreign_and_restart():
    main.rooms.clear()
    room = main.Room(); room.current = {"title": "A", "duration": 200, "id": "abcdefghijk"}; room.queue = [{"title": "B", "duration": 100}]
    room.started = time.monotonic(); main.rooms["media_player.x"] = room
    main.save_rooms = lambda: None
    # the speaker is handed something that isn't ours (Siri, Apple Music...)
    async def foreign(_):
        return {"state": "playing", "attributes": {"media_content_id": "https://music.apple.com/x", "media_position": 3}}
    main.ha_state = foreign
    real_sleep = asyncio.sleep
    async def fast(_): await real_sleep(0)
    task = asyncio.create_task(main.watcher()); main.asyncio.sleep = fast
    for _ in range(8): await real_sleep(0)
    task.cancel(); main.asyncio.sleep = real_sleep
    check("someone else's music: SpotTube lets go and keeps quiet", room.current is None and room.queue == [])
    # after a restart nothing is "playing"
    import json, tempfile
    path = tempfile.mktemp()
    json.dump({"media_player.y": {"queue": [{"title": "Q"}], "history": [], "current": {"title": "old"}}}, open(path, "w"))
    main.rooms.clear(); main.QUEUE_FILE = path; main.load_rooms()
    check("restart: queue kept, current song not resumed", main.rooms["media_player.y"].current is None and len(main.rooms["media_player.y"].queue) == 1)

async def refused_then_ok():
    """A speaker that just finished a song refuses the next command a couple of times: the same song is retried, not skipped."""
    real_sleep = asyncio.sleep
    async def no_wait(_): await real_sleep(0)
    main.asyncio.sleep = no_wait
    calls = {"n": 0}
    async def flaky(entity, room, track):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise main.HTTPException(502, "Home Assistant said: {\"message\":\"The data provided is invalid or could not be processed.\"}")
        STARTED.append(track["title"]); room.current = track
    main.start_track = flaky
    room = main.Room(); room.current = {"title": "A"}; room.queue = [{"title": "B"}, {"title": "C"}]; STARTED.clear()
    await main.advance("media_player.x", room)
    check("refused twice then accepted: the same song plays, none skipped", STARTED == ["B"] and [t["title"] for t in room.queue] == ["C"] and calls["n"] == 3)
    check("history keeps the finished song once", [t["title"] for t in room.history] == ["A"])
    async def always(entity, room, track):
        raise main.HTTPException(502, "Home Assistant said: nope")
    main.start_track = always
    room = main.Room(); room.current = {"title": "A"}; room.queue = [{"title": "B"}, {"title": "C"}]
    try:
        await main.advance("media_player.x", room); raised = False
    except main.HTTPException:
        raised = True
    check("still refused: song kept at the front of the queue and the watcher backs off", raised and [t["title"] for t in room.queue] == ["B", "C"] and room.retry_at > 0)
    main.asyncio.sleep, main.start_track = real_sleep, fake_start

asyncio.run(main_())
asyncio.run(refused_then_ok())
asyncio.run(foreign_and_restart())
asyncio.run(mp3_fallback())
asyncio.run(group_fanout())
print("\n%d failure(s)" % failures)
sys.exit(1 if failures else 0)
