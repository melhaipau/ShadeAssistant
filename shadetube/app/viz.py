"""Equaliser data for a song: how loud each of 32 frequency bands is, 20 times a second (0-255).

The song plays on a speaker, so the page can't listen to it. Instead the audio is analysed here once and the page draws the
bars from the song's position, which is what the speaker is playing.
"""
from __future__ import annotations

import numpy as np

SR = 12000
FPS = 20
HOP = SR // FPS      # 600 samples
NFFT = 1024
BANDS = 32
LO_HZ, HI_HZ = 40.0, 5600.0


def band_edges() -> np.ndarray:
    """Log-spaced band edges as FFT bin numbers (at least one bin wide)."""
    hz = np.geomspace(LO_HZ, HI_HZ, BANDS + 1)
    bins = np.round(hz * NFFT / SR).astype(int)
    for i in range(1, len(bins)):
        bins[i] = max(bins[i], bins[i - 1] + 1)
    return bins


def analyse(pcm: np.ndarray) -> np.ndarray:
    """(frames, BANDS) uint8. Each band is scaled on its own (quiet to loud of that band), so highs move as much as bass."""
    pcm = np.asarray(pcm, dtype=np.float32)
    n = (len(pcm) - NFFT) // HOP + 1
    if n < FPS:
        return np.zeros((0, BANDS), dtype=np.uint8)
    edges = band_edges()
    win = np.hanning(NFFT).astype(np.float32)
    out = np.zeros((n, BANDS), dtype=np.float32)
    CH = 800  # frames per block: keeps memory small on a Raspberry Pi
    for s0 in range(0, n, CH):
        k = min(CH, n - s0)
        idx = np.arange(NFFT)[None, :] + HOP * (s0 + np.arange(k))[:, None]
        power = (np.abs(np.fft.rfft(pcm[idx] * win, axis=1)) ** 2).astype(np.float32)
        for b in range(BANDS):
            out[s0: s0 + k, b] = power[:, edges[b]: edges[b + 1]].mean(axis=1)
    db = 10 * np.log10(out + 1e-10)
    lo = np.percentile(db, 15, axis=0)
    hi = np.percentile(db, 99, axis=0)
    scaled = np.clip((db - lo) / np.maximum(hi - lo, 6.0), 0, 1)
    return (scaled ** 1.3 * 255).astype(np.uint8)
