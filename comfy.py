# -*- coding: utf-8 -*-
"""Minimal ComfyUI client (stdlib only). Talks to a running ComfyUI server over its HTTP API.

Workflows must be exported with  ComfyUI menu -> Workflow -> Export (API).  Any string value of the form
"{{name}}" is replaced from the `subs` dict; if the whole value is "{{name}}" and subs[name] is an int/float it keeps its type.
"""
import json, os, time, uuid, mimetypes, urllib.request, urllib.parse, urllib.error, re

class ComfyError(RuntimeError): pass

def substitute(obj, subs):
    if isinstance(obj, dict): return {k: substitute(v, subs) for k, v in obj.items()}
    if isinstance(obj, list): return [substitute(v, subs) for v in obj]
    if isinstance(obj, str):
        m = re.fullmatch(r"\{\{(\w+)\}\}", obj)
        if m and m.group(1) in subs and isinstance(subs[m.group(1)], (int, float)): return subs[m.group(1)]
        return re.sub(r"\{\{(\w+)\}\}", lambda mm: str(subs.get(mm.group(1), mm.group(0))), obj)
    return obj

def placeholders(obj):
    return sorted(set(re.findall(r"\{\{(\w+)\}\}", json.dumps(obj))))

class Comfy:
    def __init__(self, base="http://127.0.0.1:8188", timeout=30):
        self.base = base.rstrip("/"); self.client_id = uuid.uuid4().hex; self.timeout = timeout

    def _req(self, path, data=None, headers=None, method=None):
        req = urllib.request.Request(self.base + path, data=data, headers=headers or {}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r: return r.read()
        except urllib.error.HTTPError as e:
            raise ComfyError("ComfyUI %s -> HTTP %d: %s" % (path, e.code, e.read()[:600].decode("utf8", "replace")))
        except (urllib.error.URLError, OSError) as e:
            raise ComfyError("Cannot reach ComfyUI at %s (%s). Is it running with --listen if remote?" % (self.base, e))

    def ping(self):
        s = json.loads(self._req("/system_stats"))
        devs = s.get("devices") or []
        return {"ok": True, "version": s.get("system", {}).get("comfyui_version", ""), "gpu": devs[0].get("name") if devs else "cpu"}

    def upload(self, path, subfolder="reel-studio"):
        """upload an image/audio/video into ComfyUI's input folder, returns the filename to reference in LoadImage / LoadAudio nodes"""
        name = os.path.basename(path); b = uuid.uuid4().hex
        ct = mimetypes.guess_type(name)[0] or "application/octet-stream"
        parts = []
        for k, v in (("subfolder", subfolder), ("overwrite", "true"), ("type", "input")):
            parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v)).encode())
        parts.append(('--%s\r\nContent-Disposition: form-data; name="image"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (b, name, ct)).encode())
        parts.append(open(path, "rb").read()); parts.append(("\r\n--%s--\r\n" % b).encode())
        r = json.loads(self._req("/upload/image", b"".join(parts), {"Content-Type": "multipart/form-data; boundary=" + b}))
        return (r.get("subfolder") + "/" if r.get("subfolder") else "") + r["name"]

    def queue(self, workflow):
        body = json.dumps({"prompt": workflow, "client_id": self.client_id}).encode()
        try:
            r = json.loads(self._req("/prompt", body, {"Content-Type": "application/json"}))
        except ComfyError as e:
            raise ComfyError("Workflow rejected. Export it with 'Export (API)' and check every node exists/models are installed.\n" + str(e))
        return r["prompt_id"]

    def wait(self, pid, timeout=1800, poll=1.5, progress=lambda m: None):
        t0 = time.time()
        while time.time() - t0 < timeout:
            h = json.loads(self._req("/history/" + pid))
            if pid in h:
                st = h[pid].get("status", {})
                if st.get("status_str") == "error":
                    msgs = [m for m in st.get("messages", []) if m and m[0] == "execution_error"]
                    raise ComfyError("ComfyUI execution error: " + (json.dumps(msgs[-1][1])[:700] if msgs else "unknown"))
                if st.get("completed") or h[pid].get("outputs"): return h[pid]
            else:
                try:
                    q = json.loads(self._req("/queue")); running = len(q.get("queue_running", [])); pend = len(q.get("queue_pending", []))
                    progress("ComfyUI: %d running, %d queued" % (running, pend))
                except ComfyError: pass
            time.sleep(poll)
        raise ComfyError("Timed out waiting for ComfyUI after %ds" % timeout)

    def outputs(self, hist):
        """flatten every output file ComfyUI reports: [(kind, filename, subfolder, type)]"""
        res = []
        for nid, out in (hist.get("outputs") or {}).items():
            for kind in ("images", "gifs", "videos", "audio", "files"):
                for f in out.get(kind, []) or []:
                    res.append((kind, f["filename"], f.get("subfolder", ""), f.get("type", "output")))
        return res

    def download(self, filename, subfolder, typ, dest):
        q = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": typ})
        data = self._req("/view?" + q); os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        open(dest, "wb").write(data); return dest

    def run(self, workflow, subs, dest_dir, want=("images", "gifs", "videos", "audio", "files"), progress=lambda m: None):
        """substitute -> queue -> wait -> download the first matching output into dest_dir. returns local path."""
        wf = substitute(workflow, subs); left = placeholders(wf)
        if left: raise ComfyError("Workflow still has unfilled placeholders: " + ", ".join(left))
        pid = self.queue(wf); progress("Queued in ComfyUI"); hist = self.wait(pid, progress=progress)
        outs = [o for o in self.outputs(hist) if o[0] in want]
        if not outs: raise ComfyError("Workflow finished but produced no %s output. Add a Save Image / Save Video / Save Audio node." % "/".join(want))
        kind, fn, sub, typ = outs[-1]
        return self.download(fn, sub, typ, os.path.join(dest_dir, fn))
