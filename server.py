import hashlib, json, os, re, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN_HASH = "8048107eb6e7afdda631b61531f380a4586212350f99e50fd97571aee830e243"

def authed(q):
    return hashlib.sha256(q.get("k", "").encode()).hexdigest() == TOKEN_HASH
DATA = "/data"
NAME_RE = re.compile(r"^gift\d+_\d+\.jpg$")

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def _qs(self):
        if "?" not in self.path: return {}
        out = {}
        for part in self.path.split("?", 1)[1].split("&"):
            if "=" in part:
                k, v = part.split("=", 1); out[k] = v
        return out
    def do_GET(self):
        p = self.path.split("?")[0]; q = self._qs()
        if p == "/time":
            return self._json({"epoch_ms": int(time.time() * 1000)})
        if p == "/health":
            return self._json({"ok": True})
        if not authed(q):
            return self._json({"err": "denied"}, 403)
        if p == "/list":
            items = []
            for n in sorted(os.listdir(DATA)):
                if NAME_RE.match(n):
                    st = os.stat(os.path.join(DATA, n))
                    items.append({"name": n, "size": st.st_size, "epoch_ms": int(st.st_mtime * 1000)})
            return self._json({"files": items})
        m = re.match(r"^/f/([\w.]+)$", p)
        if m and NAME_RE.match(m.group(1)):
            f = os.path.join(DATA, m.group(1))
            if os.path.exists(f):
                b = open(f, "rb").read()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
                return
            return self._json({"err": "not found"}, 404)
        self._json({"err": "no"}, 404)
    def do_DELETE(self):
        p = self.path.split("?")[0]; q = self._qs()
        if not authed(q): return self._json({"err": "denied"}, 403)
        m = re.match(r"^/f/([\\w.]+)$", p)
        if m and NAME_RE.match(m.group(1)):
            f = os.path.join(DATA, m.group(1))
            if os.path.exists(f):
                os.remove(f)
                return self._json({"ok": True, "removed": m.group(1)})
            return self._json({"err": "not found"}, 404)
        self._json({"err": "no"}, 404)

    def do_POST(self):
        p = self.path.split("?")[0]; q = self._qs()
        if p != "/upload": return self._json({"err": "no"}, 404)
        if not authed(q): return self._json({"err": "denied"}, 403)
        n = int(self.headers.get("Content-Length", 0))
        if n <= 0 or n > 10_000_000: return self._json({"err": "bad size"}, 400)
        body = self.rfile.read(n)
        gift = int(re.sub(r"\D", "", q.get("gift", "0")) or 0)
        name = "gift%02d_%d.jpg" % (gift, int(time.time() * 1000))
        open(os.path.join(DATA, name), "wb").write(body)
        with open(os.path.join(DATA, "log.jsonl"), "a") as lg:
            lg.write(json.dumps({"file": name, "gift": gift, "epoch_ms": int(time.time() * 1000)}) + "\n")
        self._json({"ok": True, "file": name})

os.makedirs(DATA, exist_ok=True)
ThreadingHTTPServer(("0.0.0.0", 8000), H).serve_forever()
