"""Offline check of party mode's rules."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "shadetube", "app"))
import party

failures = 0
def check(name, ok):
    global failures
    print(("ok   " if ok else "FAIL ") + name)
    failures += 0 if ok else 1

path = os.path.join(tempfile.mkdtemp(), "party.json")
p = party.Party(path)
tok = p.cfg["token"]
check("a secret is made on first use and kept", len(tok) >= 12 and party.Party(path).cfg["token"] == tok)
check("token check", p.token_ok(tok) and not p.token_ok("nope") and not p.token_ok("") and not p.token_ok(None))
p.update({"enabled": True, "per_guest": 2, "window_min": 10, "token": "hack", "max_queue": 9999})
check("settings clamp and the token can't be set from outside", p.cfg["enabled"] and p.cfg["token"] == tok and p.cfg["max_queue"] == 200)
t0 = 1000.0
check("fresh guest has the full allowance", p.allowance("g1", "1.1.1.1", t0) == (2, 0))
p.record_add("g1", "Sam", "1.1.1.1", t0); p.record_add("g1", "Sam", "1.1.1.1", t0 + 5)
left, wait = p.allowance("g1", "1.1.1.1", t0 + 10)
check("limit reached, told how long to wait", left == 0 and 580 <= wait <= 600)
check("allowance returns after the window", p.allowance("g1", "1.1.1.1", t0 + 700)[0] == 2)
check("another guest on another phone is unaffected", p.allowance("g2", "2.2.2.2", t0 + 10)[0] == 2)
check("clearing the browser (new guest id) on the same phone doesn't reset it", p.allowance("g3", "1.1.1.1", t0 + 10)[0] == 2 and (p.record_add("g3", "Sam", "1.1.1.1", t0 + 11) or p.record_add("g4", "Sam", "1.1.1.1", t0 + 12) or True) and p.allowance("g5", "1.1.1.1", t0 + 13)[0] == 0)
check("search limit", all(p.search_ok("k", t0 + i) for i in range(20)) and not p.search_ok("k", t0 + 21) and p.search_ok("k", t0 + 100))
p.reset_token()
check("new code: old one stops working and guests are forgotten", not p.token_ok(tok) and p.guest_list() == [])
good = {"id": "dQw4w9WgXcQ", "title": "<b>Song</b>", "artist": "A" * 500, "duration": 99999, "thumb": "https://i.ytimg.com/vi/x/mq.jpg"}
t = party.safe_track(good, "Sam")
check("track is cleaned", t["title"] == "bSong/b" and len(t["artist"]) == 200 and t["duration"] == 3600 and t["thumb"].startswith("https://i.ytimg.com") and t["by"] == "Sam")
check("bad id rejected", party.safe_track({"id": "../etc/passwd"}, "x") is None and party.safe_track({}, "x") is None)
check("foreign picture address dropped", party.safe_track({**good, "thumb": "https://evil.example/pixel.gif"}, "x")["thumb"] is None
      and party.safe_track({**good, "thumb": "https://i.ytimg.com.evil.example/p.gif"}, "x")["thumb"] is None)
check("look-alike host dropped", party.safe_track({**good, "thumb": "https://evilytimg.com/p.gif"}, "x")["thumb"] is None)
print("\n%d failure(s)" % failures)
sys.exit(1 if failures else 0)
