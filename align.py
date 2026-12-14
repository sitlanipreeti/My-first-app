# -*- coding: utf-8 -*-
"""Word timing for captions.

Best: your TTS already returns word timestamps -> pass them in directly (exact).
Otherwise: `auto` uses faster-whisper if installed (pip install faster-whisper), else a silence-aware
proportional aligner that needs nothing but ffmpeg. Both return exactly one entry per script word.
"""
import re, subprocess, json

def run_ffmpeg_audio_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path], capture_output=True, text=True)
    return float(json.loads(r.stdout)["format"]["duration"])

def speech_intervals(path, noise_db=-34, min_sil=0.14):
    dur = run_ffmpeg_audio_duration(path)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn", "-af", "silencedetect=noise=%ddB:d=%.2f" % (noise_db, min_sil), "-f", "null", "-"],
                       capture_output=True, text=True)
    sil, cur = [], None
    for ln in r.stderr.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", ln)
        if m: cur = float(m.group(1)); continue
        m = re.search(r"silence_end: ([\d.]+)", ln)
        if m and cur is not None: sil.append((cur, float(m.group(1)))); cur = None
    if cur is not None: sil.append((cur, dur))
    out, t = [], 0.0
    for a, b in sil:
        if a - t > 0.08: out.append((t, a))
        t = b
    if dur - t > 0.08: out.append((t, dur))
    return out or [(0.0, dur)], dur

def align_proportional(script_words, intervals):
    wts = [max(2, len(re.sub(r"\W", "", w))) + (3 if re.search(r"[.,;:?!।]$", w) else 0) for w in script_words]
    tot = float(sum(wts)); speech = sum(b - a for a, b in intervals)
    def real(c):
        for a, b in intervals:
            L = b - a
            if c <= L + 1e-9: return a + max(c, 0)
            c -= L
        return intervals[-1][1]
    out, cum = [], 0.0
    for w, wt in zip(script_words, wts):
        s = real(cum / tot * speech); cum += wt; e = real(cum / tot * speech)
        out.append({"w": w, "start": round(s, 3), "end": round(max(e - 0.02, s + 0.08), 3)})
    return out

def align_whisper(path, script_words, language="hi"):
    from faster_whisper import WhisperModel          # optional dependency
    model = WhisperModel("small", compute_type="int8")
    segs, _ = model.transcribe(path, language=language, word_timestamps=True)
    ws = [(w.start, w.end) for s in segs for w in (s.words or [])]
    if len(ws) < max(3, len(script_words) // 4): raise RuntimeError("whisper heard too little")
    n, m = len(script_words), len(ws); out = []
    for i, w in enumerate(script_words):
        j = int(round(i * (m - 1) / max(1, n - 1)))
        s, e = ws[j]; out.append({"w": w, "start": round(s, 3), "end": round(max(e, s + 0.08), 3)})
    for k in range(n - 1):                              # keep monotonic
        out[k + 1]["start"] = max(out[k + 1]["start"], out[k]["start"] + 0.01)
        out[k]["end"] = min(out[k]["end"], out[k + 1]["start"] - 0.005) if out[k]["end"] > out[k + 1]["start"] else out[k]["end"]
        out[k]["end"] = max(out[k]["end"], out[k]["start"] + 0.05)
    return out

def align(audio_path, script_words, method="auto"):
    """returns (words, method_used)"""
    if method in ("auto", "whisper"):
        try: return align_whisper(audio_path, script_words), "whisper"
        except Exception as e:
            if method == "whisper": raise
    iv, _ = speech_intervals(audio_path)
    return align_proportional(script_words, iv), "silence-proportional"

def from_timestamps(script_words, stamps):
    """stamps: [{'start','end'}|(s,e)] from a TTS API; must be one per script word."""
    if len(stamps) != len(script_words): raise ValueError("timestamps (%d) != script words (%d)" % (len(stamps), len(script_words)))
    return [{"w": w, "start": float(s["start"] if isinstance(s, dict) else s[0]), "end": float(s["end"] if isinstance(s, dict) else s[1])} for w, s in zip(script_words, stamps)]
