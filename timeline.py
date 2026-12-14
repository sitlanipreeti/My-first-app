# -*- coding: utf-8 -*-
"""Turns a beat spec + word timings into a schedule of cutaways, overlays and captions.

Spec (JSON) -> beats[]; each beat has `spoken` text. Words are consumed in order, so beat N owns the
next len(spoken.split()) entries of the `words` list ([{w,start,end}]). Everything is timed from those.
"""
from . import sprites as sp
from .sprites import W, AMBER, WHITE, RED

def count_words(text):
    return len((text or "").split())

def beat_ranges(spec):
    r, i = [], 0
    for b in spec["beats"]:
        n = count_words(b.get("spoken", "")); r.append((i, i + n)); i += n
    return r, i

def estimate_words(spec, wps=2.5, lead=0.25, gap=0.12):
    """Rough timings when no audio has been aligned yet (used for preview only)."""
    out, t = [], lead
    for b in spec["beats"]:
        for w in (b.get("spoken") or "").split():
            d = max(0.14, min(0.7, len(w) * 0.075 + 0.06))
            out.append({"w": w, "start": round(t, 3), "end": round(t + d, 3)}); t += d + gap * (0.6 if wps > 2 else 1)
        t += 0.25
    return out

def _split_by_weight(n, weights):
    """split n words into len(weights) consecutive non-empty ranges proportional to weights"""
    k = len(weights)
    if k == 0: return []
    k = min(k, max(1, n)); weights = weights[:k] if len(weights) > k else weights
    tot = float(sum(weights)); cuts, acc = [0], 0.0
    for w in weights[:-1]:
        acc += w / tot * n; cuts.append(min(max(int(round(acc)), cuts[-1] + 1), n - (k - len(cuts))))
    cuts.append(n)
    return [(cuts[i], cuts[i + 1]) for i in range(k)]

def build(spec, words, *, load=lambda f: None):
    """returns segs, overlays, captions, events-ready structures"""
    ranges, total_words = beat_ranges(spec)
    if len(words) < total_words:
        raise ValueError("need %d word timings, have %d" % (total_words, len(words)))
    S = lambda i: words[min(i, len(words) - 1)]["start"]
    E = lambda i: words[min(i, len(words) - 1)]["end"]
    segs, ov, caps = [], [], []

    def add(sprite, cx, cy, t0, t1, anim="pop", sfx=None):
        if sprite is None: return
        ov.append(dict(spr=sprite, cx=cx, cy=cy, t0=t0, t1=t1, anim=anim, sfx=sfx))

    nb = len(spec["beats"])
    for bi, (b, (a, z)) in enumerate(zip(spec["beats"], ranges)):
        n = z - a
        if n <= 0: continue
        kind = b.get("kind", "topic")
        t0 = S(a) - 0.04
        nxt = S(z) - 0.06 if bi + 1 < nb and z < total_words else E(z - 1) + 0.45
        t1 = max(nxt, E(z - 1) + 0.1) if bi + 1 == nb else nxt
        at = lambda off: S(a + min(max(int(off), 0), n - 1))

        # ---------------------------------------------------------------- hook
        if kind == "hook":
            h = b.get("hook", {})
            if h.get("l1"): add(sp.text_sprite([[(h["l1"].upper(), WHITE)]], 50, stroke=6), W / 2, 720, at(0), t1, sfx="pop")
            if h.get("l2"): add(sp.text_sprite([[(h["l2"].upper(), AMBER)]], 66, stroke=7), W / 2, 805, at(n * .2), t1, sfx="pop")
            if h.get("big"): add(sp.text_sprite([[(h["big"].upper(), RED)]], 150, stroke=9), W / 2, 935, at(n * .62), t1, sfx="thud")
            if h.get("pill"): add(sp.pill_sprite(h["pill"], "info", size=30), W / 2, 1075, at(n * .85), t1, sfx="pop")

        # ---------------------------------------------------------------- don't-card
        elif kind == "dont":
            d = b.get("dont", {})
            segs.append((t0, t1, "dont", ""))
            add(sp.text_sprite([[(d.get("t1", "DON'T USE"), RED)]], 74, stroke=0), W / 2, 250, t0 + .04, t1, sfx="thud")
            add(sp.text_sprite([[(d.get("t2", "THESE"), WHITE)]], 74, stroke=0), W / 2, 335, t0 + .04, t1)
            items = d.get("items", [])
            for k, word in enumerate(items):
                spr = sp.dont_item_sprite(word)
                add(spr, W / 2, 520 + 145 * k, at(n * (k + 1) / (len(items) + 1) - 1) - 0.05, t1, sfx="thud")

        # ---------------------------------------------------------------- cta
        elif kind == "cta":
            c = b.get("cta", {})
            if c.get("a"): add(sp.text_sprite([[(c["a"], WHITE)]], 62, stroke=6), W / 2, 760, at(0), 1e9, sfx="pop")
            tb = S(a) + 0.6 * (E(z - 1) - S(a))
            if c.get("b"): add(sp.text_sprite([[(c["b"], AMBER)]], 112, stroke=8), W / 2, 880, tb, 1e9, sfx="pop")
            if c.get("c"): add(sp.text_sprite([[(c["c"], WHITE)]], 33, stroke=4), W / 2, 985, tb, 1e9)

        # ---------------------------------------------------------------- topic
        else:
            cut = b.get("cutaway") or {}
            has_cut = cut.get("mode", "none") == "image"
            share = min(max(float(cut.get("share", 1.0)), 0.25), 1.0)
            tc = t0 + (t1 - t0) * share if has_cut else t0
            if has_cut:
                segs.append((t0, tc if share < 1 else t1, "img", cut.get("file", "")))
            phases = []
            if has_cut: phases.append((t0, tc if share < 1 else t1, "cut"))
            if not has_cut or share < 1: phases.append((tc if has_cut else t0, t1, "pres"))
            def phase_of(t):
                for p in phases:
                    if p[0] - 1e-6 <= t < p[1]: return p
                return phases[-1]
            hd = b.get("header")
            if hd and hd.get("text"):
                ph = phase_of(at(0)); y = 215 if ph[2] == "cut" else 650
                add(sp.header_sprite(hd["text"], hd.get("kind", "ok")), W / 2, y, at(0), ph[1], sfx="thud" if hd.get("kind") == "no" else "chime")
            pills = b.get("pills", [])
            used = {}
            for k, pl in enumerate(pills):
                off = pl.get("at")
                off = (k + 1) * n / (len(pills) + 1) if off is None else off
                tp = at(off); ph = phase_of(tp); idx = used.get(ph, 0); used[ph] = idx + 1
                if ph[2] == "cut": y = 330 + 95 * idx
                else:
                    base = (760 if (hd and hd.get("text")) else 700) if True else 700
                    y = min(base + 95 * idx, 935)
                kd = pl.get("kind", "ok")
                add(sp.pill_sprite(pl["text"], kd), W / 2, y, tp, ph[1], sfx={"no": "thud", "ok": "chime", "warn": "pop", "info": "pop"}[kd])
            for k, ch in enumerate(b.get("stickers", [])[:2]):
                ph = phases[-1] if phases else (t0, t1, "pres")
                if ph[2] == "cut" and len(phases) == 1: continue   # full-screen cutaway: no stickers
                add(sp.emoji_sprite(ch, 150), (105, 615)[k], 520, max(ph[0], at(n * .15 + k * n * .3)), ph[1])

        # ---------------------------------------------------------------- captions (all kinds)
        chunks = [c for c in b.get("captions", []) if (c.get("text") or "").strip()]
        if chunks:
            rngs = _split_by_weight(n, [max(4, len(c["text"])) for c in chunks])
            for k, ((x, y), c) in enumerate(zip(rngs, chunks)):
                c0 = S(a + x) - 0.03
                nx = (S(a + rngs[k + 1][0]) - 0.03) if k + 1 < len(rngs) else (t1 if bi + 1 < nb else E(a + y - 1) + 0.5)
                c1 = min(max(E(a + y - 1) + 0.35, c0 + 0.9), nx)
                caps.append(dict(spr=sp.caption_sprite(c["text"], c.get("hl", [])), cx=W / 2, cy=1030, t0=c0, t1=c1, anim="cap", sfx=None))
    return segs, ov, caps
