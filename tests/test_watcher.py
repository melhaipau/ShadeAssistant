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
stub("fastapi.responses", StreamingResponse=_Any)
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
main.ha_state, main.start_track, main.ha_call = fake_state, fake_start, fake_call

async def run(steps):
    """steps: list of (state, position, seconds_to_pretend_passed)"""
    room = main.Room(); room.current = {"title": "A", "duration": 200}; room.queue = [{"title": "B", "duration": 100}]
    room.tick = time.monotonic(); main.rooms.clear(); main.rooms["media_player.x"] = room; STARTED.clear()
    real_sleep, real_mono = asyncio.sleep, time.monotonic
    clock = [real_mono()]
    main.time.monotonic = lambda: clock[0]
    room.tick = clock[0]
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

asyncio.run(main_())
print("\n%d failure(s)" % failures)
sys.exit(1 if failures else 0)
