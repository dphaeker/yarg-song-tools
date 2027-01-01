"""YARG Studio: practice the songs in "YARG Songs" on a drum kit, edit their charts, and look back at every take.
    app.py [SONGS FOLDER] [--port 8318] [--no-open]
Opens in the browser and runs only on this computer. For testing: --out FOLDER keeps the takes and --backups FOLDER the earlier copies somewhere else."""
import argparse, http.server, json, os, sys, tempfile, threading, urllib.parse, urllib.request, webbrowser
import charts, grade, practice
HERE = charts.HERE; PAGES = {"/": ("index.html", "text/html"), **{f"/{f}": (f, "text/javascript") for f in ("studio.js", "practice.js", "edit.js", "takes.js", "testpage.js")}}


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass

    def send(self, data, kind="application/json", code=200):
        if not isinstance(data, bytes): data = json.dumps(data).encode()
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(data))); self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(data)

    def handle_one(self, work):
        try:
            if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"): return self.send(dict(error="no"), code=403)     # only this computer
            work()
        except (BrokenPipeError, ConnectionResetError): pass
        except charts.Bad as e: self.send(dict(error=str(e)), code=400)
        except Exception as e:
            import traceback; traceback.print_exc(); self.send(dict(error=f"Something went wrong: {e!r}"), code=500)

    def do_GET(self):
        def work():
            u = urllib.parse.urlparse(self.path); q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            if u.path in PAGES: f, kind = PAGES[u.path]; self.send(open(os.path.join(HERE, f), "rb").read(), kind + "; charset=utf-8")
            elif u.path == "/songs": self.send(dict(studio=True, songs=practice.library()))
            elif u.path == "/chart": self.send(charts.load(q["name"]))
            elif u.path == "/practice": self.send({k: v for k, v in practice.load(q["name"]).items() if k not in ("chart", "mark")} | dict(name=q["name"], takes=practice.history(q["name"])))
            elif u.path == "/takes": self.send(dict(takes=practice.short(practice.takes())))
            elif u.path == "/take": self.send(practice.one(q["file"]))
            elif u.path == "/sound":
                if q["speed"] not in charts.SPEEDS: raise charts.Bad("Unknown speed.")
                self.send(charts.sound(q["name"], q["track"], float(q["speed"])), "audio/wav")
            else: self.send(dict(error="not found"), code=404)
        self.handle_one(work)

    def do_POST(self):
        def work():
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if self.headers.get("X-Studio") != "1": return self.send(dict(error="no"), code=403)      # not from another web page
            b = json.loads(body)
            if self.path == "/save": self.send(charts.save(b["name"], b["stamp"], b["parts"]))
            elif self.path == "/restore": self.send(charts.restore(b["name"], b["backup"]))
            elif self.path == "/take": r = practice.take(b); self.send(r | dict(takes=practice.history(r["name"])))
            else: self.send(dict(error="not found"), code=404)
        self.handle_one(work)


def studio_at(url):
    try: return json.load(urllib.request.urlopen(url + "songs", timeout=5)).get("studio")
    except Exception: return False


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("songs", nargs="?", default=charts.SONGS); ap.add_argument("--port", type=int, default=8318); ap.add_argument("--no-open", action="store_true"); ap.add_argument("--out"); ap.add_argument("--backups"); a = ap.parse_args()
    PORT = a.port; url = f"http://127.0.0.1:{PORT}/"; charts.SONGS = grade.SONGS = os.path.abspath(a.songs); charts.BACKUPS = a.backups or charts.BACKUPS
    if a.out: practice.TAKES = a.out + "/takes"; practice.MIDIS = a.out + "/My playing (MIDI)"
    if not charts.FFMPEG: sys.exit("ffmpeg is missing. Install it first (see the README).")
    try: server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        if not studio_at(url): sys.exit("Another window still uses this address, probably the old Practice window.\nClose that Terminal window, then open YARG Studio again.")
        if not a.no_open: webbrowser.open(url)
        sys.exit(f"YARG Studio is already running: {url}")
    with tempfile.TemporaryDirectory(prefix="yarg-studio-") as charts.CACHE:
        print(f"YARG Studio: {url}\nLeave this window open while you use it. Close it, or press Control-C, when you're done.")
        if not a.no_open: webbrowser.open(url)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
