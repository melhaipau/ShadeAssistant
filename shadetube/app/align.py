"""Lines a song's audio up with the soundtrack of its music video (a simplified take on ShadeTube's video/AudioAlign).

Both soundtracks become "onset strength" curves in five frequency bands (100 values a second). The song is cut into
windows; each window is correlated with the video's curve at every position (FFT), which gives the offset at which the
window sits in the video. Windows that agree make a segment; videos with an edited intro or an inserted part give
several segments, each with its own offset.

video_time = song_time + offset
"""
from __future__ import annotations

import numpy as np

SR = 12000          # sample rate the audio is decoded at
HOP = SR // 100     # 10 ms
NFFT = 512
EDGES_HZ = (60, 250, 800, 2000, 4500, 5900)
WINDOW = 1500       # frames (15 s) per window
MIN_R = 0.25        # a window's correlation worth believing
MIN_LEAD = 0.04     # ...and it must beat the next best position by this much
SAME = 0.06         # seconds: windows closer than this agree on one offset


def features(pcm: np.ndarray) -> np.ndarray:
    """(bands, frames) onset strength, each band standardised."""
    pcm = np.asarray(pcm, dtype=np.float32)
    n = (len(pcm) - NFFT) // HOP + 1
    if n < 200:
        return np.zeros((len(EDGES_HZ) - 1, 0), dtype=np.float32)
    freqs = np.fft.rfftfreq(NFFT, 1 / SR)
    masks = [(freqs >= lo) & (freqs < hi) for lo, hi in zip(EDGES_HZ[:-1], EDGES_HZ[1:])]
    win = np.hanning(NFFT).astype(np.float32)
    bands = np.zeros((len(masks), n), dtype=np.float32)
    CH = 1500  # frames per block: keeps memory small on a Raspberry Pi
    for s0 in range(0, n, CH):
        k = min(CH, n - s0)
        idx = np.arange(NFFT)[None, :] + HOP * (s0 + np.arange(k))[:, None]
        power = (np.abs(np.fft.rfft(pcm[idx] * win, axis=1)) ** 2).astype(np.float32)
        for i, mk in enumerate(masks):
            bands[i, s0: s0 + k] = power[:, mk].sum(axis=1)
    out = []
    for band in bands:
        db = 10 * np.log10(band.astype(np.float64) + 1e-9)
        db -= np.median(db)                       # a louder master of the same mix gives the same curve
        flux = np.maximum(0.0, np.diff(db, prepend=db[0]))
        flux = np.minimum(flux, 20.0)
        out.append((flux - flux.mean()) / (flux.std() + 1e-6))
    return np.stack(out).astype(np.float32)


def _corr(win: np.ndarray, vid: np.ndarray) -> np.ndarray:
    """Correlation of `win` placed at every start position 0..len(vid)-len(win) of `vid` (sum over bands, per frame)."""
    n, m = win.shape[1], vid.shape[1]
    size = 1 << int(np.ceil(np.log2(n + m)))
    acc = np.zeros(m - n + 1, dtype=np.float64)
    for b in range(win.shape[0]):
        fw = np.fft.rfft(win[b], size)
        fv = np.fft.rfft(vid[b], size)
        full = np.fft.irfft(fv * np.conj(fw), size)
        acc += full[: m - n + 1]
    # a Pearson-like value per band: both curves are standardised, so divide by the overlap and the band count
    return acc / (n * win.shape[0])


def _peak(c: np.ndarray) -> tuple[float, float, float]:
    """(position in frames with a parabolic refinement, its value, lead over the best peak elsewhere)."""
    i = int(np.argmax(c))
    v = float(c[i])
    pos = float(i)
    if 0 < i < len(c) - 1:
        a, b, d = c[i - 1], c[i], c[i + 1]
        den = a - 2 * b + d
        if den < 0:
            pos = i + 0.5 * (a - d) / den
    far = np.ones(len(c), dtype=bool)
    far[max(0, i - 40): i + 41] = False        # a 0.4 s zone around the peak is the peak itself
    second = float(c[far].max()) if far.any() else 0.0
    return pos, v, v - second


def align(song: np.ndarray, video: np.ndarray, max_seconds: int = 200) -> dict:
    """Offsets of the song inside the video. Returns {"ok", "offset", "score", "segments": [{"from", "offset", "score"}]}."""
    a, v = features(song)[:, : max_seconds * 100], features(video)
    if a.shape[1] < WINDOW or v.shape[1] < WINDOW:
        return {"ok": False, "reason": "too little audio"}
    wins = []
    step = WINDOW
    for s in range(0, a.shape[1] - WINDOW + 1, step):
        w = a[:, s: s + WINDOW]
        if w.std() < 1e-3 or float(np.abs(w).mean()) < 0.2:
            continue
        # the window may sit anywhere in the video, but not before its start by more than a second or two
        c = _corr(w, v)
        pos, val, lead = _peak(c)
        wins.append({"from": s / 100.0, "offset": (pos - s) / 100.0, "score": val, "lead": lead})
    good = [w for w in wins if w["score"] >= MIN_R and w["lead"] >= MIN_LEAD]
    if not good:
        return {"ok": False, "reason": "no confident match", "best": max((w["score"] for w in wins), default=0.0)}
    # group windows that agree on one offset
    groups: list[list[dict]] = []
    for w in sorted(good, key=lambda w: w["from"]):
        for g in groups:
            if abs(np.median([x["offset"] for x in g]) - w["offset"]) < SAME:
                g.append(w)
                break
        else:
            groups.append([w])
    main = max(groups, key=lambda g: (len(g), sum(x["score"] for x in g)))
    main_off = float(np.median([x["offset"] for x in main]))
    segs = []
    for g in groups:
        if len(g) >= 2 or g is main:
            segs.append({"from": g[0]["from"], "offset": float(np.median([x["offset"] for x in g])),
                         "score": float(np.mean([x["score"] for x in g]))})
    segs.sort(key=lambda s: s["from"])
    if segs:
        segs[0]["from"] = 0.0     # the first segment also reaches over the song's quiet start
    coverage = len(good) / max(1, len(wins))
    return {"ok": coverage >= 0.5, "offset": main_off, "score": float(np.mean([x["score"] for x in main])),
            "coverage": round(coverage, 2), "segments": segs}
