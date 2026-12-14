# -*- coding: utf-8 -*-
"""Frame compositor + final mux. Talking-head clip in, finished 9:16 reel out."""
import os, json, subprocess
import numpy as np
from PIL import Image
from . import sprites as sp, timeline, audio, align
from .sprites import W, H, FPS, END_HOLD, ease_out_back, smooth

def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,duration", "-of", "json", path], capture_output=True, text=True)
    s = json.loads(r.stdout)["streams"][0]
    d = float(s.get("duration") or 0) or align.run_ffmpeg_audio_duration(path)
    return d, s["width"], s["height"]

def blend(base, spr, x0, y0, am=1.0):
    h, w = spr.shape[:2]
    X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x0 + w, W), min(y0 + h, H)
    if X1 <= X0 or Y1 <= Y0: return
    s = spr[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
    a = s[..., 3:4].astype(np.float32) * (am / 255.0)
    reg = base[Y0:Y1, X0:X1].astype(np.float32)
    base[Y0:Y1, X0:X1] = (reg * (1 - a) + s[..., :3].astype(np.float32) * a).astype(np.uint8)

class Composer:
    def __init__(self, spec, words, projdir):
        sp.HANDLE = spec.get("handle") or "yourhandle"
        self.spec, self.words, self.dir = spec, words, projdir
        self.segs, self.ov, self.caps = timeline.build(spec, words)
        self._np = {}; self.imgs = {}
        for i, (t0, t1, kind, name) in enumerate(self.segs):
            if kind == "dont": self.imgs[i] = sp.dont_bg(W, H)
            else:
                p = os.path.join(projdir, "media", name) if name else ""
                im = sp.cover(Image.open(p).convert("RGB"), W, H) if p and os.path.isfile(p) else sp.fallback_bg(i, W, H)
                self.imgs[i] = im.resize((int(W * 1.14), int(H * 1.14)), Image.LANCZOS)
        ys = np.arange(H)[:, None].astype(np.float32)
        g = np.clip((ys - 600) / 680.0, 0, 1) ** 1.4 * 0.62; top = np.clip((260 - ys) / 260.0, 0, 1) ** 1.5 * 0.30
        self.shade = np.clip(g + top, 0, 0.7)[:, :, None] * np.ones((1, W, 1), np.float32)
        yy, xx = np.mgrid[0:H, 0:W]
        self.vig = 1 - 0.28 * np.clip(np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.75)) ** 2) - 0.35, 0, 1)
        self.handle = np.asarray(sp.handle_sprite()); self.endcard = np.asarray(sp.end_card_sprite())

    def events(self, D):
        ev = []
        for (t0, t1, k, n) in self.segs: ev += [(t0, "whoosh"), (t1, "whoosh")]
        ev += [(o["t0"], o["sfx"]) for o in self.ov if o["sfx"]]
        ev = sorted((t, k) for t, k in ev if 0 <= t < D); out = []
        for t, k in ev:
            if k == "whoosh" and out and out[-1][1] == "whoosh" and abs(out[-1][0] - t) < 0.05: continue
            out.append((t, k))
        return out

    def _sprite(self, o, scale):
        key = (id(o["spr"]), round(scale, 2))
        if key not in self._np:
            im = o["spr"]
            if abs(scale - 1) > 0.004: im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BICUBIC)
            self._np[key] = np.asarray(im)
            if len(self._np) > 700: self._np.pop(next(iter(self._np)))
        return self._np[key]

    def _overlay(self, base, o, t):
        if t < o["t0"] or t > o["t1"]: return
        p = t - o["t0"]; out_a = 1.0
        if o["t1"] < 1e8: out_a = min(1.0, (o["t1"] - t) / 0.12)
        if o["anim"] == "cap": sc = 0.9 + 0.1 * ease_out_back(p / 0.14, 1.2); a = min(1, p / 0.08) * out_a
        else: sc = 0.55 + 0.45 * ease_out_back(p / 0.22); a = min(1, p / 0.10) * out_a
        sc = round(sc * 50) / 50 if p < 0.3 else 1.0
        spr = self._sprite(o, sc); h, w = spr.shape[:2]
        blend(base, spr, int(o["cx"] - w / 2), int(o["cy"] - h / 2), a)

    def frame(self, base_rgb, t, nA):
        """base_rgb: HxWx3 uint8 presenter frame. t seconds. nA: A-roll length in frames (end card after)."""
        fr = base_rgb.copy(); cur = None
        for i, (t0, t1, kind, name) in enumerate(self.segs):
            if t0 <= t < t1: cur = i; break
        if cur is not None:
            t0, t1, kind, name = self.segs[cur]; p = (t - t0) / max(0.1, t1 - t0)
            if kind == "img":
                z = 1.0 + 0.10 * p; big = self.imgs[cur]; bw, bh = big.size
                cw, ch = bw / (1.14 * z), bh / (1.14 * z); cx = bw / 2 + (p - 0.5) * 24; cy = bh / 2
                fr = np.asarray(big.resize((W, H), Image.BILINEAR, box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))).copy()
                fr = (fr.astype(np.float32) * self.vig[..., None]).astype(np.uint8)
            else:
                fr = np.asarray(self.imgs[cur]).copy()
        fi = int(round(t * FPS))
        if fi >= nA:
            k = smooth((fi - nA) / 8.0)
            fr = (fr.astype(np.float32) * (1 - 0.68 * k)).astype(np.uint8)
            blend(fr, self.endcard, int(W / 2 - self.endcard.shape[1] / 2), int(H / 2 - self.endcard.shape[0] / 2 - 30), k)
        else:
            fr = (fr.astype(np.float32) * (1 - self.shade)).astype(np.uint8)
            blend(fr, self.handle, W - self.handle.shape[1] - 14, 46, 0.9)
            for o in self.ov: self._overlay(fr, o, t)
            for o in self.caps: self._overlay(fr, o, t)
        return fr

# ---------------------------------------------------------------------------- presenter frames
def placeholder_presenter():
    ys = np.linspace(0, 1, H)[:, None, None]; a = np.array((70, 78, 96), np.float32); b = np.array((28, 32, 46), np.float32)
    img = Image.fromarray(((a * (1 - ys) + b * ys) * np.ones((1, W, 1), np.float32)).astype(np.uint8))
    from PIL import ImageDraw
    g = ImageDraw.Draw(img); f = sp.F("Medium", 26)
    for i, line in enumerate(["Your talking-head clip", "appears here"]):
        g.text((W / 2 - f.getlength(line) / 2, 330 + i * 40), line, font=f, fill=(190, 198, 215))
    g.ellipse([W / 2 - 110, 430, W / 2 + 110, 650], outline=(110, 120, 145), width=4)
    g.rounded_rectangle([W / 2 - 190, 690, W / 2 + 190, 1100], radius=120, outline=(110, 120, 145), width=4)
    return np.asarray(img)

def grab_frame(path, t):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % max(t, 0), "-i", path, "-frames:v", "1",
                        "-vf", "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d" % (W, H, W, H), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if len(r.stdout) != W * H * 3: return None
    return np.frombuffer(r.stdout, np.uint8).reshape(H, W, 3)

def preview(spec, words, projdir, aroll, t, comp=None):
    comp = comp or Composer(spec, words, projdir)
    if aroll and os.path.isfile(aroll):
        D, _, _ = probe(aroll); nA = int(round(D * FPS)); base = grab_frame(aroll, min(t, D - 0.05))
        if base is None: base = placeholder_presenter()
    else:
        nA = int((words[-1]["end"] + 0.8) * FPS) if words else 600; base = placeholder_presenter()
    return Image.fromarray(comp.frame(base, t, nA))

# ---------------------------------------------------------------------------- full render
def render(spec, words, projdir, aroll, out, voice=None, progress=lambda f, m="": None, work=None):
    work = work or os.path.join(projdir, "work"); os.makedirs(work, exist_ok=True)
    D, sw, sh = probe(aroll)
    nA = int(round(D * FPS)); N = nA + int(END_HOLD * FPS); total = N / FPS
    comp = Composer(spec, words, projdir)
    aopt = spec.get("audio", {})
    audio.make_audio(comp.events(D), total, work)
    rd = subprocess.Popen(["ffmpeg", "-v", "error", "-i", aroll, "-vf", "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,fps=%d" % (W, H, W, H, FPS),
                           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    vid = os.path.join(work, "noaudio.mp4")
    wr = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", vid], stdin=subprocess.PIPE)
    fsz = W * H * 3; last = None
    for fi in range(N):
        if fi < nA:
            buf = rd.stdout.read(fsz)
            if len(buf) < fsz: buf = last if last is not None else bytes(fsz)
            last = buf
        else: buf = last
        base = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        wr.stdin.write(comp.frame(base, fi / FPS, nA).tobytes())
        if fi % 15 == 0: progress(fi / N * 0.92, "Compositing frame %d / %d" % (fi, N))
    rd.stdout.close(); wr.stdin.close(); wr.wait(); rd.wait()
    progress(0.93, "Mixing audio")
    ins = ["-i", vid, "-i", voice or aroll]; labels = ["[1:a]aresample=44100,apad[v]"]; mix = ["[v]"]
    k = 2
    if aopt.get("music", True): ins += ["-i", os.path.join(work, "music.wav")]; labels.append("[%d:a]aresample=44100[m]" % k); mix.append("[m]"); k += 1
    if aopt.get("sfx", True): ins += ["-i", os.path.join(work, "sfx.wav")]; labels.append("[%d:a]aresample=44100[s]" % k); mix.append("[s]"); k += 1
    fc = ";".join(labels) + ";" + "".join(mix) + "amix=inputs=%d:normalize=0:duration=longest,loudnorm=I=-14:TP=-1.5:LRA=11[a]" % len(mix)
    subprocess.check_call(["ffmpeg", "-y", "-v", "error"] + ins + ["-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-t", "%.3f" % total,
                           "-vf", "scale=1080:1920:flags=lanczos", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    progress(1.0, "Done"); return total
