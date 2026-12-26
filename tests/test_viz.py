"""Offline check of the equaliser analysis."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "shadetube", "app"))
import viz

failures = 0
def check(name, ok):
    global failures
    print(("ok   " if ok else "FAIL ") + name)
    failures += 0 if ok else 1

t = np.arange(viz.SR * 12) / viz.SR
low = np.sin(2 * np.pi * 100 * t)            # first 6 s: 100 Hz, then 3 kHz
sig = np.where(t < 6, low, np.sin(2 * np.pi * 3000 * t)).astype(np.float32)
lv = viz.analyse(sig)
check("20 frames a second, 32 bands", lv.shape[1] == 32 and abs(lv.shape[0] - 12 * 20) <= 3)
a, b = lv[20:100].mean(axis=0), lv[140:220].mean(axis=0)
check("100 Hz lights a low band", int(a.argmax()) < 8)
check("3 kHz lights a high band", int(b.argmax()) > 20)
check("silence is flat and low", viz.analyse(np.zeros(viz.SR * 5, dtype=np.float32)).max() < 60)
check("too short gives nothing", len(viz.analyse(np.zeros(100, dtype=np.float32))) == 0)
print("\n%d failure(s)" % failures)
sys.exit(1 if failures else 0)
