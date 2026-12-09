import hashlib, json, os, re, time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN_HASH = "8048107eb6e7afdda631b61531f380a4586212350f99e50fd97571aee830e243"

def authed(q):
    return hashlib.sha256(q.get("k", "").encode()).hexdigest() == TOKEN_HASH
DATA = "/data"
NAME_RE = re.compile(r"^gift\d+_\d+\.jpg$")
IST = timezone(timedelta(hours=5, minutes=30))

GALLERY_HTML = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Selfies</title><style>
body{background:#111;color:#eee;font-family:-apple-system,'Segoe UI',Roboto,sans-serif;margin:0;padding:16px}
h1{font-size:18px;margin:0 0 12px;font-weight:600}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.c{display:block;background:#1c1c1e;border-radius:12px;overflow:hidden;text-decoration:none;color:#bbb}
.c img{width:100%%;height:150px;object-fit:cover;display:block;background:#000}
.c span{display:block;padding:6px 8px;font-size:11px}
.empty{color:#777;padding:40px 0;text-align:center}
</style></head><body>
<h1>Selfies (%d)</h1>
<div class="grid">%s</div>
%s</body></html>"""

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
    def _files(self):
        items = []
        for n in sorted(os.listdir(DATA)):
            if NAME_RE.match(n):
                st = os.stat(os.path.join(DATA, n))
                items.append({"name": n, "size": st.st_size, "epoch_ms": int(st.st_mtime * 1000)})
        return items
    def do_GET(self):
        p = self.path.split("?")[0]; q = self._qs()
        if p == "/time":
            return self._json({"epoch_ms": int(time.time() * 1000)})
        if p == "/health":
            return self._json({"ok": True})
        if not authed(q):
            return self._json({"err": "denied"}, 403)
        if p == "/list":
            return self._json({"files": self._files()})
        if p == "/gallery":
            items = self._files()
            cards = ""
            for it in items:
                n = it["name"]
                t = datetime.fromtimestamp(it["epoch_ms"] / 1000, IST)
                cards += (
                    '<a class="c" href="/f/%s?k=%s" target="_blank">'
                    '<img loading="lazy" src="/f/%s?k=%s" alt="selfie">'
                    '<span>gift %s &middot; %s &middot; %.0f KB</span></a>'
                    % (n, q.get("k", ""), n, q.get("k", ""), n[4:6].lstrip("0") or "0",
                       t.strftime("%d %b %I:%M %p"), it["size"] / 1024)
                )
            empty = '<div class="empty">no selfies yet</div>' if not items else ""
            body = GALLERY_HTML % (len(items), cards, empty)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body.encode())))
            self.end_headers()
            self.wfile.write(body.encode())
            return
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
        m = re.match(r"^/f/([\w.]+)$", p)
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
