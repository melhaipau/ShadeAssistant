"""Offline check of the audio alignment with synthetic songs."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "shadetube", "app"))
import align

SR = align.SR
failures = 0
def check(name, ok):
    global failures
    print(("ok   " if ok else "FAIL ") + name)
    failures += 0 if ok else 1

def song(seed, seconds=200):
    """Irregular hits of noise in different bands, so every few seconds look different."""
    r = np.random.default_rng(seed)
    x = np.zeros(seconds * SR, dtype=np.float32)
    t = 0.0
    while t < seconds - 1:
        n = int(r.uniform(0.03, 0.2) * SR)
        i = int(t * SR)
        burst = r.standard_normal(n).astype(np.float32)
        k = r.integers(1, 6)                       # colour the burst: a cheap low/high-pass
        for _ in range(k):
            burst = np.convolve(burst, [1, -0.9 if r.random() < .5 else 0.9], mode="same")
        x[i:i + n] += burst * np.hanning(n).astype(np.float32) * r.uniform(0.3, 1.0)
        t += r.choice([0.25, 0.25, 0.5, 0.375, 0.125, 0.75])
    return x

def video_of(s, offset, gain=0.6, noise=0.02, seed=9, insert=None):
    r = np.random.default_rng(seed)
    lead = song(seed + 100, int(offset) + 2)[: int(offset * SR)] if offset > 0 else np.zeros(0, np.float32)
    body = s.copy()
    if insert:
        at, secs = insert
        body = np.concatenate([body[: at * SR], song(seed + 200, secs + 1)[: int(secs * SR)], body[at * SR:]])
    v = np.concatenate([lead, body]) * gain + noise * r.standard_normal(len(lead) + len(body)).astype(np.float32)
    return v[: 300 * SR]

s = song(1)
for off in (9.43, 14.08, 51.61, 0.0):
    res = align.align(s, video_of(s, off))
    got = res.get("offset", None)
    check(f"offset {off}s found ({got if got is None else round(got, 3)})", res["ok"] and abs(got - off) < 0.03)

res = align.align(s, video_of(s, 12.0, insert=(100, 3)))
segs = res.get("segments", [])
check("edit with a 3 s insert: two offsets", res["ok"] and len(segs) >= 2 and abs(segs[0]["offset"] - 12.0) < 0.03 and abs(segs[-1]["offset"] - 15.0) < 0.03)
check("unrelated song is declined", not align.align(s, song(77)[: 250 * SR])["ok"])
check("silence is declined", not align.align(s, np.zeros(250 * SR, np.float32))["ok"])
print("\n%d failure(s)" % failures)
sys.exit(1 if failures else 0)
