"""Procedural music bed + SFX (no sample files needed)."""
import math, os, wave
import numpy as np

def make_audio(events, total, wd):
    sr = 44100; n = int(total * sr); rng = np.random.RandomState(7)
    def lp(x, fc):
        a = 1 - math.exp(-2 * math.pi * fc / sr); y = np.zeros_like(x); s = 0.0
        for i in range(len(x)): s += a * (x[i] - s); y[i] = s
        return y
    # --- music bed
    bpm = 84; beat = 60 / bpm; bar = 4 * beat; t = np.arange(n) / sr; pad = np.zeros(n)
    chords = [[60, 64, 67, 71], [57, 60, 64, 67], [53, 57, 60, 64], [55, 59, 62, 64]]
    for bi in range(int(total / bar) + 2):
        t0 = bi * bar - 0.5; t1 = bi * bar + bar + 0.5; i0 = max(0, int(t0 * sr)); i1 = min(n, int(t1 * sr))
        if i1 <= i0: continue
        tt = t[i0:i1] - t0; L = t1 - t0
        env = np.minimum(1, tt / 1.0) * np.minimum(1, (L - tt) / 1.0)
        for note in chords[bi % 4]:
            f = 440 * 2 ** ((note - 12 - 69) / 12)
            for det in (-0.5, 0.0, 0.5):
                pad[i0:i1] += env * (np.sin(2 * np.pi * (f + det) * tt) + 0.25 * np.sin(2 * np.pi * 2 * f * tt)) * 0.06
    pat = [0, 1, 2, 3, 2, 1, 2, 3]
    for k in range(int(total / (beat / 2))):
        ts = k * beat / 2; ch = chords[(int(ts / bar)) % 4]; f = 440 * 2 ** ((ch[pat[k % 8]] + 12 - 69) / 12)
        i0 = int(ts * sr); L = int(0.9 * sr); i1 = min(n, i0 + L)
        if i1 <= i0: continue
        tt = np.arange(i1 - i0) / sr
        pad[i0:i1] += (np.sin(2 * np.pi * f * tt) + 0.2 * np.sin(2 * np.pi * 2 * f * tt)) * np.exp(-tt * 5.5) * 0.05 * (1.0 if k % 2 == 0 else 0.7)
    mus = lp(pad, 2800)
    mus *= (10 ** (-30 / 20)) / (np.sqrt(np.mean(mus ** 2)) + 1e-9)
    mus *= np.minimum(1, t / 1.2) * np.minimum(1, (total - t) / 1.6)
    # --- sfx
    sfx = np.zeros(n)
    def put(sig, at, g):
        i0 = int(at * sr)
        if i0 < 0: sig = sig[-i0:]; i0 = 0
        i1 = min(n, i0 + len(sig))
        if i1 > i0: sfx[i0:i1] += sig[:i1 - i0] * g
    def whoosh(dur=0.42):
        m = int(dur * sr); x = rng.randn(m); tt = np.arange(m) / m
        fc = 250 * (7000 / 250) ** (tt ** 1.2); y = np.zeros(m); s = 0.0
        for i in range(m):
            a = 1 - math.exp(-2 * math.pi * fc[i] / sr); s += a * (x[i] - s); y[i] = s
        env = np.sin(np.pi * np.clip(tt, 0, 1)) ** 1.6
        return y * env * 3.2
    def pop():
        m = int(0.12 * sr); tt = np.arange(m) / sr; f = 520 + 380 * np.exp(-tt * 40)
        return np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-tt * 32) * 0.9
    def thud():
        m = int(0.22 * sr); tt = np.arange(m) / sr; f = 55 + 70 * np.exp(-tt * 28)
        y = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-tt * 14); y[:int(0.004 * sr)] *= np.linspace(0, 1, int(0.004 * sr)); return y * 1.3
    def chime():
        m = int(0.55 * sr); tt = np.arange(m) / sr
        return (np.sin(2 * np.pi * 1318.5 * tt) + 0.6 * np.sin(2 * np.pi * 1760 * tt)) * np.exp(-tt * 7.5) * 0.5
    W_ = whoosh(); P_ = pop(); T_ = thud(); C_ = chime()
    for at, kind in events:
        if kind == "whoosh": put(W_, at - 0.30, 0.5)
        elif kind == "pop": put(P_, at, 0.35)
        elif kind == "thud": put(T_, at, 0.45)
        elif kind == "chime": put(C_, at, 0.28)
    def w16(path, x):
        x = np.clip(x, -1, 1); d = (x * 32767).astype(np.int16)
        with wave.open(path, "wb") as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr); f.writeframes(d.tobytes())
    w16(os.path.join(wd, "music.wav"), mus); w16(os.path.join(wd, "sfx.wav"), sfx)

