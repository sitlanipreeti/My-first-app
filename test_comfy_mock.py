"""Runs the Comfy client + the image-generation endpoint against a fake ComfyUI server (no GPU needed):  python tests/test_comfy_mock.py"""
import sys, os, json, threading, time, io
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image
from studio.comfy import Comfy, substitute, placeholders

PNG = io.BytesIO(); Image.new("RGB", (64, 114), (200, 120, 90)).save(PNG, "PNG"); PNG = PNG.getvalue()
SEEN = {}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _j(self, o, code=200): b = json.dumps(o).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/system_stats": return self._j({"system": {"comfyui_version": "mock"}, "devices": [{"name": "Mock GPU"}]})
        if self.path.startswith("/history/"):
            pid = self.path.split("/")[-1]
            return self._j({pid: {"status": {"status_str": "success", "completed": True}, "outputs": {"9": {"images": [{"filename": "x_00001_.png", "subfolder": "", "type": "output"}]}}}} if pid in SEEN else {})
        if self.path.startswith("/view"):
            self.send_response(200); self.send_header("Content-Length", str(len(PNG))); self.end_headers(); return self.wfile.write(PNG)
        if self.path == "/queue": return self._j({"queue_running": [], "queue_pending": []})
        self._j({}, 404)
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); body = self.rfile.read(n)
        if self.path == "/prompt":
            wf = json.loads(body)["prompt"]; SEEN["p1"] = wf; return self._j({"prompt_id": "p1"})
        if self.path == "/upload/image": return self._j({"name": "up.png", "subfolder": "reel-studio", "type": "input"})
        self._j({}, 404)
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = "http://127.0.0.1:%d" % srv.server_address[1]

# 1. substitution keeps types
wf = json.load(open(os.path.join(os.path.dirname(__file__), "..", "workflows", "txt2img_basic.json")))
assert "seed" in placeholders(wf)
out = substitute(wf, {"seed": 7, "ckpt": "m.safetensors", "width": 768, "height": 1344, "prompt": "a duck", "negative": "bad"})
assert out["3"]["inputs"]["seed"] == 7 and isinstance(out["5"]["inputs"]["width"], int) and not placeholders(out)
# 2. client
c = Comfy(url); assert c.ping()["gpu"] == "Mock GPU"
p = c.run(wf, {"seed": 7, "ckpt": "m", "width": 768, "height": 1344, "prompt": "a duck", "negative": "bad"}, "/tmp/rs_mock", want=("images",))
assert os.path.getsize(p) > 100 and SEEN["p1"]["6"]["inputs"]["text"] == "a duck"
# 3. through the app
import server
cl = server.app.test_client(); pid = cl.post("/api/projects", json={"name": "mock test"}).get_json()["id"]
spec = cl.get("/api/p/%s/state" % pid).get_json()["spec"]; spec["settings"]["comfy_url"] = url
cl.put("/api/p/%s/spec" % pid, json=spec)
jid = cl.post("/api/p/%s/generate" % pid, json={"step": "image", "beat": "talc"}).get_json()["job"]
for _ in range(30):
    j = cl.get("/api/jobs/" + jid).get_json()
    if j["status"] != "running": break
    time.sleep(.3)
assert j["status"] == "done", j
st = cl.get("/api/p/%s/state" % pid).get_json(); assert st["media"]["images"]["talc"], st["media"]
print("OK: ComfyUI client + image generation verified against mock server"); import shutil; shutil.rmtree(os.path.join(server.PROJ, pid))
