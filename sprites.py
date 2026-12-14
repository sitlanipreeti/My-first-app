# -*- coding: utf-8 -*-
"""Sprite builders (captions, pills, badges, stickers, end card). Pure Pillow/NumPy."""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 720, 1280, 30
AMBER = (255, 194, 26); WHITE = (255, 255, 255); RED = (255, 59, 59); GREEN = (34, 197, 94)
NAVY = (22, 26, 44); WARN = (255, 170, 0)
HANDLE = "skindoc.preeti"
END_HOLD = 1.4

# ------------------------------------------------------------------ fonts
_HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIRS = [os.environ.get("FONTDIR", ""), os.path.join(_HERE, "..", "fonts"),
             "/usr/share/fonts/truetype/google-fonts", "/usr/share/fonts/truetype/poppins", "."]
FALLBACKS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
             "/System/Library/Fonts/Helvetica.ttc", "C:/Windows/Fonts/arialbd.ttf"]
_fc = {}
def F(weight, size):
    """Poppins if found (drop Poppins-Bold.ttf / Poppins-Medium.ttf into ./fonts), else a system bold font."""
    key = (weight, int(size))
    if key not in _fc:
        for d in FONT_DIRS:
            p = os.path.join(d, "Poppins-%s.ttf" % weight)
            if d and os.path.exists(p):
                _fc[key] = ImageFont.truetype(p, int(size)); break
        else:
            for p in FALLBACKS:
                if os.path.exists(p):
                    _fc[key] = ImageFont.truetype(p, int(size)); break
            else:
                _fc[key] = ImageFont.load_default()
    return _fc[key]

# ------------------------------------------------------------------ helpers
def ease_out_back(x, k=1.9):
    x = min(max(x, 0.0), 1.0) - 1.0
    return 1 + (k + 1) * x ** 3 + k * x ** 2
def smooth(x):
    x = min(max(x, 0.0), 1.0); return x * x * (3 - 2 * x)

def ss_canvas(w, h, f=4):
    return Image.new("RGBA", (w * f, h * f), (0, 0, 0, 0))

def badge(kind, d):
    """circular icon badge, supersampled. kind: ok / no / warn / info"""
    f = 4; im = Image.new("RGBA", (d * f, d * f), (0, 0, 0, 0)); g = ImageDraw.Draw(im)
    col = {"ok": GREEN, "no": RED, "warn": WARN, "info": (59, 130, 246)}[kind]
    g.ellipse([0, 0, d * f - 1, d * f - 1], fill=col + (255,))
    s = d * f; lw = int(s * 0.12)
    if kind == "no":
        a, b = s * 0.30, s * 0.70
        g.line([a, a, b, b], fill=WHITE, width=lw); g.line([a, b, b, a], fill=WHITE, width=lw)
        for p in ((a, a), (b, b), (a, b), (b, a)): g.ellipse([p[0] - lw / 2, p[1] - lw / 2, p[0] + lw / 2, p[1] + lw / 2], fill=WHITE)
    elif kind == "ok":
        pts = [(s * 0.27, s * 0.53), (s * 0.43, s * 0.69), (s * 0.74, s * 0.34)]
        g.line(pts, fill=WHITE, width=lw, joint="curve")
        for p in (pts[0], pts[2]): g.ellipse([p[0] - lw / 2, p[1] - lw / 2, p[0] + lw / 2, p[1] + lw / 2], fill=WHITE)
    elif kind == "warn":
        g.rounded_rectangle([s * 0.45, s * 0.20, s * 0.55, s * 0.60], radius=lw // 2, fill=WHITE)
        g.ellipse([s * 0.44, s * 0.68, s * 0.56, s * 0.80], fill=WHITE)
    else:
        g.ellipse([s * 0.44, s * 0.20, s * 0.56, s * 0.32], fill=WHITE)
        g.rounded_rectangle([s * 0.45, s * 0.40, s * 0.55, s * 0.80], radius=lw // 2, fill=WHITE)
    return im.resize((d, d), Image.LANCZOS)

def with_shadow(im, blur=10, off=(0, 6), alpha=0.45, pad=24):
    w, h = im.size
    out = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
    a = im.split()[3].point(lambda v: int(v * alpha))
    blk = Image.new("RGBA", im.size, (0, 0, 0, 255)); blk.putalpha(a)
    sh.paste(blk, (pad + off[0], pad + off[1]))
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    out = Image.alpha_composite(out, sh)
    out.alpha_composite(im, (pad, pad))
    return out

def text_sprite(lines, size, weight="Bold", stroke=6, line_gap=1.1, pad=22):
    """lines: list of lines; each line = list of (text,color). Returns RGBA centered text with outline+shadow."""
    font = F(weight, size)
    ws = []
    for ln in lines:
        ws.append(sum(font.getlength(t) for t, _ in ln))
    lh = int(size * line_gap)
    w = int(max(ws)) + 2 * pad + 2 * stroke; h = lh * len(lines) + 2 * pad + 2 * stroke
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); g = ImageDraw.Draw(im)
    for i, ln in enumerate(lines):
        x = (w - ws[i]) / 2; y = pad + stroke + i * lh
        for t, c in ln:
            g.text((x, y), t, font=font, fill=c + (255,), stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
            x += font.getlength(t)
    return with_shadow(im, blur=8, off=(0, 5), alpha=0.5, pad=16)

def wrap_words(tokens, font, maxw):
    """tokens: [(word,color)] -> up to 2 balanced lines"""
    sp = font.getlength(" ")
    def width(ts): return sum(font.getlength(t) for t, _ in ts) + sp * (len(ts) - 1)
    if width(tokens) <= maxw: return [tokens]
    best = None
    for k in range(1, len(tokens)):
        a, b = tokens[:k], tokens[k:]
        m = max(width(a), width(b))
        if best is None or m < best[0]: best = (m, a, b)
    return [best[1], best[2]]

def caption_sprite(text, hl, size=44, maxw=610):
    font = F("Bold", size)
    hlw = [h.lower().split() for h in hl]
    toks = text.split()
    cols = [WHITE] * len(toks)
    low = [t.strip(".,:;?!").lower() for t in toks]
    for ph in hlw:
        n = len(ph)
        for i in range(len(toks) - n + 1):
            if low[i:i + n] == ph:
                for j in range(i, i + n): cols[j] = AMBER
    tk = [(t, c) for t, c in zip(toks, cols)]
    lines = wrap_words(tk, font, maxw)
    out = []
    for ln in lines:
        runs = []
        for k, (t, c) in enumerate(ln):
            runs.append((t + (" " if k < len(ln) - 1 else ""), c))
        out.append(runs)
    return text_sprite(out, size, "Bold", stroke=6, line_gap=1.16, pad=10)

def pill_sprite(text, kind="ok", size=33, maxw=560):
    font = F("Bold", size)
    d = int(size * 1.75); gap = 16; padx = 22; pady = 12
    words = text.split(); lines = [text]
    if font.getlength(text) > maxw:
        best = None
        for k in range(1, len(words)):
            a, b = " ".join(words[:k]), " ".join(words[k:]); m = max(font.getlength(a), font.getlength(b))
            if best is None or m < best[0]: best = (m, [a, b])
        lines = best[1]
    tw = int(max(font.getlength(l) for l in lines)); lh = int(size * 1.2)
    h = max(d + 2 * pady - 8, lh * len(lines) + 2 * pady); w = padx + d + gap + tw + padx
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); g = ImageDraw.Draw(im)
    g.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2 if len(lines) == 1 else 34, fill=(255, 255, 255, 245))
    im.alpha_composite(badge(kind, d), (padx - 6, (h - d) // 2))
    ty = (h - lh * len(lines)) // 2 - 3
    for i, l in enumerate(lines):
        g.text((padx + d + gap - 6, ty + i * lh), l, font=font, fill=NAVY + (255,))
    return with_shadow(im, blur=9, off=(0, 6), alpha=0.4, pad=22)

def header_sprite(text, kind, size=40):
    font = F("Bold", size); d = int(size * 1.6)
    tw = int(font.getlength(text)); padx = 26
    w = padx + d + 16 + tw + padx; h = d + 22
    col = {"ok": (22, 163, 74), "no": (220, 38, 38), "warn": (217, 119, 6), "info": (37, 99, 235)}[kind]
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); g = ImageDraw.Draw(im)
    g.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=col + (255,))
    ring = badge(kind, d);
    wb = Image.new("RGBA", (d + 8, d + 8), (255, 255, 255, 255)); m = Image.new("L", wb.size, 0)
    ImageDraw.Draw(m).ellipse([0, 0, wb.size[0] - 1, wb.size[1] - 1], fill=255); wb.putalpha(m)
    im.alpha_composite(wb, (padx - 10, (h - d - 8) // 2)); im.alpha_composite(ring, (padx - 6, (h - d) // 2))
    g.text((padx + d + 16 - 6, (h - int(size * 1.2)) // 2 - 2), text, font=font, fill=WHITE + (255,))
    return with_shadow(im, blur=10, off=(0, 8), alpha=0.45, pad=22)

EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
def emoji_sprite(ch, size):
    try:
        f = ImageFont.truetype(EMOJI_FONT, 109)
        im = Image.new("RGBA", (136, 128), (0, 0, 0, 0)); ImageDraw.Draw(im).text((0, 0), ch, font=f, embedded_color=True)
        bb = im.getbbox()
        if not bb: return None
        im = im.crop(bb); s = size / max(im.size); im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
        return with_shadow(im, blur=9, off=(0, 8), alpha=0.4, pad=20)
    except Exception as e:
        print("emoji unavailable:", e); return None

def ig_glyph(size, mono=None):
    f = 4; s = size * f
    mask = Image.new("L", (s, s), 0); g = ImageDraw.Draw(mask)
    lw = int(s * 0.085)
    g.rounded_rectangle([lw // 2, lw // 2, s - lw // 2 - 1, s - lw // 2 - 1], radius=int(s * 0.28), outline=255, width=lw)
    c = s // 2; r = int(s * 0.21); g.ellipse([c - r, c - r, c + r, c + r], outline=255, width=lw)
    dr = int(s * 0.055); g.ellipse([int(s * 0.74) - dr, int(s * 0.26) - dr, int(s * 0.74) + dr, int(s * 0.26) + dr], fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)
    if mono:
        col = Image.new("RGBA", (size, size), mono + (255,))
    else:
        xs = np.linspace(0, 1, size)[None, :]; ys = np.linspace(0, 1, size)[:, None]; t = np.clip((1 - ys) * 0.7 + xs * 0.3, 0, 1)
        stops = np.array([[131, 58, 180], [253, 29, 29], [252, 176, 69]], dtype=np.float32)
        a = np.where(t[..., None] < 0.5, stops[0] + (stops[1] - stops[0]) * (t[..., None] / 0.5), stops[1] + (stops[2] - stops[1]) * ((t[..., None] - 0.5) / 0.5))
        col = Image.fromarray(a.astype(np.uint8)).convert("RGBA")
    col.putalpha(mask); return col

def handle_sprite():
    font = F("Medium", 23); tw = int(font.getlength(HANDLE)); g = 30
    im = Image.new("RGBA", (g + 10 + tw + 8, 38), (0, 0, 0, 0))
    im.alpha_composite(ig_glyph(g, mono=WHITE), (0, 4))
    ImageDraw.Draw(im).text((g + 10, 3), HANDLE, font=font, fill=(255, 255, 255, 255))
    return with_shadow(im, blur=4, off=(0, 2), alpha=0.7, pad=8)

def end_card_sprite():
    glyph = ig_glyph(150); font = F("Bold", 44); tw = int(font.getlength("@" + HANDLE))
    w = max(glyph.size[0], tw) + 40; h = 150 + 24 + 64
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); im.alpha_composite(glyph, ((w - 150) // 2, 0))
    ImageDraw.Draw(im).text(((w - tw) // 2, 150 + 22), "@" + HANDLE, font=font, fill=WHITE + (255,))
    return with_shadow(im, blur=8, off=(0, 4), alpha=0.5, pad=12)

# ------------------------------------------------------------------ backgrounds
def cover(im, w, h):
    s = max(w / im.width, h / im.height); im = im.resize((int(im.width * s + 1), int(im.height * s + 1)), Image.LANCZOS)
    x = (im.width - w) // 2; y = (im.height - h) // 2; return im.crop((x, y, x + w, y + h))

def fallback_bg(i, w, h):
    pal = [((255, 214, 196), (250, 160, 140)), ((255, 232, 190), (247, 190, 120)), ((200, 230, 240), (140, 190, 220)),
           ((255, 225, 160), (235, 170, 80)), ((250, 215, 225), (230, 160, 185))][i % 5]
    ys = np.linspace(0, 1, h)[:, None, None]; a = np.array(pal[0], np.float32); b = np.array(pal[1], np.float32)
    img = (a * (1 - ys) + b * ys) * np.ones((1, w, 1), np.float32)
    im = Image.fromarray(img.astype(np.uint8)).convert("RGBA")
    rng = np.random.RandomState(i + 3); ov = Image.new("RGBA", (w, h), (0, 0, 0, 0)); g = ImageDraw.Draw(ov)
    for _ in range(14):
        r = rng.randint(50, 190); x = rng.randint(0, w); y = rng.randint(0, h)
        g.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, rng.randint(25, 60)))
    ov = ov.filter(ImageFilter.GaussianBlur(14)); im.alpha_composite(ov); return im.convert("RGB")

def dont_bg(w, h):
    ys = np.linspace(0, 1, h)[:, None, None]; a = np.array((54, 22, 30), np.float32); b = np.array((14, 14, 26), np.float32)
    base = (a * (1 - ys) + b * ys) * np.ones((1, w, 1), np.float32)
    yy, xx = np.mgrid[0:h, 0:w]; d = np.sqrt(((xx - w / 2) / (w * 0.7)) ** 2 + ((yy - h * 0.38) / (h * 0.45)) ** 2)
    base += np.clip(1 - d, 0, 1)[..., None] * np.array((70, 10, 14), np.float32)
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))

def load_cutaway(imgdir, name, i):
    p = os.path.join(imgdir or "", name)
    if imgdir and os.path.exists(p):
        im = cover(Image.open(p).convert("RGB"), W, H)
    else:
        im = fallback_bg(i, W, H)
    return im.resize((int(W * 1.14), int(H * 1.14)), Image.LANCZOS)

# ------------------------------------------------------------------ schedule

def dont_item_sprite(word):
    sp = Image.new("RGBA", (600, 112), (0, 0, 0, 0)); g = ImageDraw.Draw(sp)
    g.rounded_rectangle([0, 0, 599, 111], radius=40, fill=(255, 255, 255, 30), outline=(255, 255, 255, 70), width=2)
    sp.alpha_composite(badge("no", 78), (18, 17)); g.text((120, 20), word, font=F("Bold", 50), fill=WHITE + (255,))
    return with_shadow(sp, blur=8, off=(0, 6), alpha=0.35, pad=18)
