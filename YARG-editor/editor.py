"""A small chart editor for the songs in "YARG Songs". Opens in the browser and runs only on this computer.
    editor.py [SONGS FOLDER] [--port 8317] [--no-open]
Reads and writes notes.mid (drums, five fret, vocals) and realguitar-tab.json (real guitar and bass). Only what was changed is
written; everything else in the files stays as it was. Every save first puts a copy of both files in backups/SONG/."""
import argparse, collections, copy, glob, http.server, io, json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.parse, webbrowser
import mido

HERE = os.path.dirname(os.path.abspath(__file__)); BACKUPS = os.path.join(HERE, "backups"); LOCK = threading.RLock()
HAMMER, PULL, SLIDE, BEND, LINKED = 1, 2, 8, 32, 65536
STANDARD = {4: [28, 33, 38, 43], 6: [40, 45, 50, 55, 59, 64]}
LANES = {"guitar5": "PART GUITAR", "bass5": "PART BASS", "keys5": "PART KEYS"}
TITLES = {"drums": "Drums", "lead": "Real guitar: lead", "rhythm": "Real guitar: rhythm", "bass": "Real bass", "vocals": "Vocals",
          "guitar5": "Guitar (5 colors)", "bass5": "Bass (5 colors)", "keys5": "Keys (5 colors)"}
STEM = {"drums": "drums", "lead": "guitar", "rhythm": "guitar", "guitar5": "guitar", "bass": "bass", "bass5": "bass", "keys5": "keys", "vocals": "vocals"}
# Elite Drums notes; the hi-hat pedal (72) also closes the hi-hat when it is written at velocity 1
PEDAL, HAT = 72, 76
PADS = {"kick": 74, "snare": 75, "hat": HAT, "openhat": HAT, "lcrash": 77, "tom1": 78, "tom2": 79, "tom3": 80, "ride": 81, "rcrash": 82, "pedal": PEDAL}
PAD_OF = {v: k for k, v in PADS.items() if k != "openhat"}
# the same hits on YARG's four colors: (note, is a cymbal). Toms get a marker note next to them
PRO = {"kick": (96, True), "snare": (97, True), "hat": (98, True), "openhat": (98, True), "ride": (99, True), "lcrash": (100, True), "rcrash": (100, True), "tom1": (98, False), "tom2": (99, False), "tom3": (100, False)}
MARK = {98: 110, 99: 111, 100: 112}


class Bad(Exception): """Something the person should be told in plain words"""

# ------------------------------------------------------------------ notes.mid
def parse(track):
    """-> notes [tick, length, note, velocity] and the other events [(tick, message)]"""
    t = 0; on = {}; notes = []; other = []
    for m in track:
        t += m.time
        if m.type == "note_on" and m.velocity: on.setdefault(m.note, []).append((t, m.velocity))
        elif m.type in ("note_on", "note_off"):
            if on.get(m.note): a, v = on[m.note].pop(0); notes.append((a, t - a, m.note, v))
        elif m.type != "end_of_track": other.append((t, m))
    return sorted(notes), other

def write(track, notes, other):
    ev = [(t, 1, m) for t, m in other]
    for t, l, n, v in notes: ev += [(t, 2, mido.Message("note_on", note=n, velocity=v)), (t + max(1, l), 0, mido.Message("note_off", note=n, velocity=0))]
    ev.sort(key=lambda e: e[:2]); last = 0; del track[:]
    for t, _, m in ev: track.append(m.copy(time=t - last)); last = t
    track.append(mido.MetaMessage("end_of_track", time=0))

def tempo_map(mid):
    t = 0; tempos = []; sigs = []
    for m in mid.tracks[0]:
        t += m.time
        if m.type == "set_tempo": tempos.append([t, m.tempo])
        if m.type == "time_signature": sigs.append([t, m.numerator, m.denominator])
    if not tempos or tempos[0][0]: tempos.insert(0, [0, 500000])
    if not sigs or sigs[0][0]: sigs.insert(0, [0, 4, 4])
    return tempos, sigs

def named(mid): return {t.name: t for t in mid.tracks[1:]}

def read_drums(tracks):
    notes, _ = parse(tracks["PART ELITE_DRUMS"]); feet = {n[0] for n in notes if n[2] == PEDAL}; out = []
    for t, l, n, v in notes:
        if n == PEDAL and v == 1: continue
        if n in PAD_OF: out.append(dict(tick=t, pad="openhat" if n == HAT and t not in feet else PAD_OF[n], vel=v))
    return out

def drum_notes(tick, hits):
    """All hits at one moment -> the notes of the Elite part and of the four color part"""
    hits = {h["pad"]: h["vel"] for h in hits}; elite = []; pro = {}
    if "openhat" in hits and ("hat" in hits or "pedal" in hits): hits["hat"] = hits.pop("openhat")
    for p, v in hits.items(): elite.append((tick, 60, PADS[p], v))
    if "hat" in hits and "pedal" not in hits: elite.append((tick, 1, PEDAL, 1))
    for p in sorted(hits, key=lambda p: p in ("tom1", "tom2", "tom3")):
        if p not in PRO: continue
        n, cymbal = PRO[p]
        if n in pro and p in ("lcrash", "rcrash"): continue                       # both crashes are green
        if n in pro: n = next((x for x in (99, 100, 98) if x not in pro), None)   # a tom under a cymbal of its color moves to a free one
        if n: pro[n] = cymbal
    return elite, [(tick, 60, n, 100) for n in pro] + [(tick, 60, MARK[n], 100) for n, cymbal in pro.items() if not cymbal]

def changed(old, new, key="tick"):
    """The moments where something is different"""
    def group(items):
        d = collections.defaultdict(list)
        for i in items: d[i[key]].append(json.dumps(i, sort_keys=True))
        return {k: sorted(v) for k, v in d.items()}
    a, b = group(old), group(new); return {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}

def save_drums(tracks, items):
    diff = changed(read_drums(tracks), items); by = collections.defaultdict(list)
    for i in items: by[i["tick"]].append(i)
    elite, eo = parse(tracks["PART ELITE_DRUMS"]); pro, po = parse(tracks["PART DRUMS"]); mine = set(range(96, 101)) | set(MARK.values()); theirs = set(PADS.values())
    elite = [n for n in elite if n[0] not in diff or n[2] not in theirs]; pro = [n for n in pro if n[0] not in diff or n[2] not in mine]
    for t in diff: a, b = drum_notes(t, by[t]); elite += a; pro += b
    write(tracks["PART ELITE_DRUMS"], trim(elite), eo); write(tracks["PART DRUMS"], trim(pro), po)

def trim(notes):
    """The same note can't start again before it has ended"""
    out = []; last = {}
    for n in sorted(set(notes)):
        i = last.get(n[2])
        if i is not None:
            if out[i][0] == n[0]: continue
            if out[i][0] + out[i][1] > n[0]: out[i] = (out[i][0], n[0] - out[i][0], *out[i][2:])
        last[n[2]] = len(out); out.append(n)
    return out

def read_lanes(track): return [dict(tick=t, len=l, lane=n - 96) for t, l, n, v in parse(track)[0] if 96 <= n <= 100]

def save_lanes(track, items):
    diff = changed(read_lanes(track), items); notes, other = parse(track)
    notes = [n for n in notes if n[0] not in diff or not 96 <= n[2] <= 100] + [(i["tick"], i["len"], 96 + i["lane"], 100) for i in items if i["tick"] in diff]
    write(track, trim(notes), other)

def read_vocals(track):
    notes, other = parse(track); words = {t: m.text for t, m in other if m.type == "lyrics"}
    return [dict(tick=t, len=l, pitch=n, text=words.get(t, "")) for t, l, n, v in notes if 36 <= n <= 84]

def save_vocals(track, items):
    notes, other = parse(track); items = sorted(items, key=lambda i: i["tick"]); sung = []
    for a, b in zip(items, items[1:] + [None]):                                   # one voice: a note ends before the next one starts
        l = a["len"] if b is None else min(a["len"], b["tick"] - a["tick"] - 1); sung.append(dict(a, len=max(1, l)))
    lines = []                                                                    # the lines of the song stay, and stretch around notes that stick out
    for t, l, n, v in notes:
        if n == 105: lines.append([t, t + l])
    where = collections.defaultdict(list)
    for i in sung:
        s, e = i["tick"], i["tick"] + i["len"]; far = lambda p: max(0, p[0] - s, e - p[1]); near = min(lines, key=far, default=None)
        if near is None or far(near) > 960: near = [s, e]; lines.append(near)     # far from any line: a line of its own
        near[0] = min(near[0], s); near[1] = max(near[1], e); where[id(near)].append(i)
    lines = sorted(p for p in lines if where[id(p)])
    for a, b in zip(lines, lines[1:]):
        if a[1] > b[0]: a[1] = max([i["tick"] + i["len"] for i in sung if a[0] <= i["tick"] < b[0]], default=b[0])
    joined = []
    for p in lines:
        if joined and p[0] < joined[-1][1]: joined[-1][1] = max(p[1], joined[-1][1])
        else: joined.append(p)
    other = [(t, m) for t, m in other if m.type != "lyrics"]
    for i in sung:
        text = i["text"].replace("\u2019", "'").replace("\u2018", "'").strip() or "+"
        try: text.encode("latin1")
        except UnicodeEncodeError: raise Bad(f'The word "{text}" has a letter that the chart file can\'t hold.')
        other.append((i["tick"], mido.MetaMessage("lyrics", text=text)))
    write(track, [n for n in notes if not (36 <= n[2] <= 84 or n[2] == 105)] + [(i["tick"], i["len"], i["pitch"], 100) for i in sung] + [(a, b - a, 105, 100) for a, b in joined], other)

# ------------------------------------------------------------------ realguitar-tab.json
def arrangement(tab, link, key):
    name = link.get({"lead": "guitar"}.get(key, key)); return next((a for a in tab["arrangements"] if a["name"] == name), None)

def expert(arr): return [e for p in arr["phrases"] for e in p["levels"][-1]]

def read_tab(arr):
    return [dict(t=e["t"], sus=e.get("sus", 0), n=[dict(n) for n in e["n"]]) for e in expert(arr)]

def beat_of(arr, t):
    """Where in the bar a time is, in beats (None when it isn't on a sixteenth)"""
    B = arr["beats"]; i = max(0, next((k for k, b in enumerate(B) if b[0] > t + .02), len(B)) - 1); bar = i
    while bar and not B[bar][1]: bar -= 1
    step = B[i + 1][0] - B[i][0] if i + 1 < len(B) else B[i][0] - B[i - 1][0]; q = i - bar + (t - B[i][0]) / step
    return round(q * 4) / 4 if abs(q * 4 - round(q * 4)) < .2 else None

def save_tab(arr, events):
    old = {e["t"]: e for e in expert(arr)}; events = sorted(events, key=lambda e: e["t"]); diff = changed(read_tab(arr), events, "t"); full = []; anchor = 1
    for e, nxt in zip(events, events[1:] + [None]):
        if e["t"] not in diff: full.append(old[e["t"]]); anchor = old[e["t"]].get("anchor", [anchor])[0]; continue
        before = old.get(e["t"]); same = before and [(n["s"], n["f"]) for n in before["n"]] == [(n["s"], n["f"]) for n in e["n"]]
        new = {k: v for k, v in before.items() if same and k in ("chord", "arp", "anchor")} if before else {}
        new = dict(t=e["t"], n=sorted(e["n"], key=lambda n: n["s"]), **new); frets = [n["f"] for n in e["n"] if n["f"]]
        if "anchor" not in new:                                                   # where the hand is
            if frets and (min(frets) < anchor or max(frets) > anchor + 3): anchor = max(1, min(frets) if max(frets) - min(frets) > 3 else min(min(frets), max(1, max(frets) - 3)))
            new["anchor"] = [anchor, 4]
        anchor = new["anchor"][0]; room = nxt["t"] - e["t"] if nxt else 1e9; sus = round(min(e["sus"], room), 4)
        if sus > 0:
            new["sus"] = sus
            if len(e["n"]) > 1: new["shapeEnd"] = round(e["t"] + sus, 4)
        full.append(new)
    now = {e["t"]: e for e in full}; P = arr["phrases"]
    if full:
        P[0]["start"] = min(P[0]["start"], full[0]["t"]); P[-1]["end"] = max(P[-1]["end"], full[-1]["t"] + full[-1].get("sus", 0) + 1)
    levels = len(P[0]["levels"]); most = {0: 1, 1: 2}; every = {0: 2, 1: 1, 2: .5}  # the easier levels: fewer beats and smaller chords, as the song maker does it
    def easier(e, L):
        m = most.get(L, 6) if levels == 4 else 6; return {k: v[:m] if k == "n" else v for k, v in e.items() if not (k == "shapeEnd" and m == 1)}
    for L in range(levels):
        if L == levels - 1: todo = full
        else:
            todo = [e if e["t"] not in diff else easier(now[e["t"]], L) for p in P for e in p["levels"][L] if e["t"] in now]; have = {e["t"] for e in todo}
            for t in diff & now.keys() - old.keys() - have:
                q = beat_of(arr, t)
                if q is not None and q % every.get(L, .5) == 0 and not any(n.get("t", 0) & LINKED for n in now[t]["n"]): todo.append(easier(now[t], L))
            todo.sort(key=lambda e: e["t"])
        for i, p in enumerate(P):
            end = P[i + 1]["start"] if i + 1 < len(P) else 1e9; p["levels"][L] = [e for e in todo if (p["start"] if i else -1) - 1e-4 <= e["t"] < end - 1e-4]

# ------------------------------------------------------------------ songs
def songs():
    return [dict(name=n, edited=os.path.isdir(os.path.join(BACKUPS, n))) for n in sorted(os.listdir(SONGS), key=str.lower) if os.path.exists(os.path.join(SONGS, n, "notes.mid"))]

def folder(name):
    if name not in {s["name"] for s in songs()}: raise Bad("That song isn't in the songs folder anymore.")
    return os.path.join(SONGS, name)

def stamp(d): return "-".join(str(os.stat(f).st_mtime_ns) for f in (d + "/notes.mid", d + "/realguitar-tab.json") if os.path.exists(f))

def tabs(d):
    if not os.path.exists(d + "/realguitar-tab.json") or not os.path.exists(d + "/realguitar.json"): return None, {}
    link = json.load(open(d + "/realguitar.json")); return (json.load(open(d + "/realguitar-tab.json")), link) if link.get("source") == "realguitar-tab.json" else (None, {})

def load(name):
    d = folder(name); mark = stamp(d); mid = mido.MidiFile(d + "/notes.mid"); T = named(mid); tempos, sigs = tempo_map(mid); parts = {}; tab, link = tabs(d); tracks = stems(d)
    if "PART ELITE_DRUMS" in T and "PART DRUMS" in T: parts["drums"] = dict(kind="drums", items=read_drums(T))
    for k in ("lead", "rhythm", "bass"):
        a = tab and arrangement(tab, link, k)
        if a and not (k == "rhythm" and link.get("rhythm") == link.get("guitar")):
            size = a["strings"]; parts[k] = dict(kind="tab", events=read_tab(a), tuning=[p + o + a.get("capo", 0) for p, o in zip(STANDARD[size], a["tuning"])])
    if "PART VOCALS" in T: parts["vocals"] = dict(kind="vocals", items=read_vocals(T["PART VOCALS"]))
    for k, track in LANES.items():
        if track in T: parts[k] = dict(kind="lanes", items=read_lanes(T[track]))
    for k, p in parts.items(): p["title"] = "Real guitar" if k == "lead" and "rhythm" not in parts else TITLES[k]; p["track"] = STEM[k] if STEM[k] in tracks else "song" if "song" in tracks else next(iter(tracks), None)
    back = os.path.join(BACKUPS, name); kept = sorted(os.listdir(back)) if os.path.isdir(back) else []
    return dict(name=name, stamp=mark, ppq=mid.ticks_per_beat, tempos=tempos, sigs=sigs, parts=parts, tracks=list(tracks), backups=[b for b in kept if not b.startswith(".")])

def clean(kind, items):
    """Only the fields we know, with sensible values"""
    def whole(x, a, b, what):
        if not isinstance(x, (int, float)) or isinstance(x, bool) or not a <= x <= b: raise Bad(f"A note has a wrong {what}, so nothing was saved.")
        return int(round(x))
    late = 10 ** 8; out = []
    for i in items:
        if kind == "drums":
            if i["pad"] not in PADS: raise Bad("Unknown drum, so nothing was saved.")
            out.append(dict(tick=whole(i["tick"], 0, late, "time"), pad=i["pad"], vel=100 if i["pad"] == "pedal" and i["vel"] == 1 else whole(i["vel"], 1, 127, "loudness")))   # a pedal at 1 only closes the hi-hat
        elif kind == "lanes": out.append(dict(tick=whole(i["tick"], 0, late, "time"), len=whole(i["len"], 1, late, "length"), lane=whole(i["lane"], 0, 4, "color")))
        elif kind == "vocals": out.append(dict(tick=whole(i["tick"], 0, late, "time"), len=whole(i["len"], 1, late, "length"), pitch=whole(i["pitch"], 36, 84, "pitch"), text=str(i["text"])[:80]))
        else:
            if not 0 <= i["t"] < 36000 or not i["n"]: raise Bad("A note has a wrong time, so nothing was saved.")
            n = []
            for x in i["n"]:
                y = dict(s=whole(x["s"], 0, 5, "string"), f=whole(x["f"], 0, 36, "fret")); flags = whole(x.get("t", 0), 0, 2 ** 31, "technique")
                if flags: y["t"] = flags
                if flags & SLIDE and x.get("slide", -1) >= 0: y["slide"] = whole(x["slide"], 0, 36, "slide")
                if flags & BEND and x.get("bend", 0) > 0: y["bend"] = x["bend"]
                n.append(y)
            if len({y["s"] for y in n}) < len(n): raise Bad("Two notes are on the same string at the same time, so nothing was saved.")
            out.append(dict(t=round(i["t"], 4), sus=max(0, round(i.get("sus", 0), 4)), n=n))
    if len({json.dumps(o, sort_keys=True) for o in out}) < len(out): raise Bad("The same note is there twice, so nothing was saved.")
    return out

def backup(name, d):
    to = os.path.join(BACKUPS, name, time.strftime("%Y-%m-%d %H.%M.%S")); base = to; k = 2
    while os.path.exists(to): to = f"{base} ({k})"; k += 1
    os.makedirs(to)
    for f in ("notes.mid", "realguitar-tab.json"):
        if os.path.exists(d + "/" + f): shutil.copy2(d + "/" + f, to)
    kept = sorted(os.listdir(os.path.join(BACKUPS, name)))
    for old in kept[1:-30]: shutil.rmtree(os.path.join(BACKUPS, name, old))         # the first one is the original, and stays

def replace(path, data):
    tmp = path + ".saving"
    with open(tmp, "wb") as f: f.write(data)
    os.replace(tmp, path)

def save(name, mark, parts):
    with LOCK:
        d = folder(name)
        if mark != stamp(d): raise Bad("This song was changed by something else since you opened it. Open it again first.")
        mid = mido.MidiFile(d + "/notes.mid"); T = named(mid); before = {k: list(map(str, t)) for k, t in T.items()}; tab, link = tabs(d); had = copy.deepcopy(tab); touched = set(); wanted = {}
        for k, items in parts.items():
            if k in ("lead", "rhythm", "bass"): wanted[k] = clean("tab", items); save_tab(arrangement(tab, link, k), wanted[k])
            elif k == "drums": wanted[k] = clean("drums", items); save_drums(T, wanted[k]); touched |= {"PART DRUMS", "PART ELITE_DRUMS"}
            elif k == "vocals": save_vocals(T["PART VOCALS"], clean("vocals", items)); touched.add("PART VOCALS")
            elif k in LANES: save_lanes(T[LANES[k]], clean("lanes", items)); touched.add(LANES[k])
        buf = io.BytesIO(); mid.save(file=buf); data = buf.getvalue(); again = named(mido.MidiFile(file=io.BytesIO(data)))   # read it back before anything is replaced
        for k, t in again.items():
            if k not in touched and list(map(str, t)) != before[k]: raise Bad("The saved file didn't come out right, so nothing was saved.")
        if "drums" in wanted and changed(read_drums(again), wanted["drums"]) - {i["tick"] for i in wanted["drums"] if i["pad"] == "openhat"}: raise Bad("The drums didn't come out right, so nothing was saved.")
        for k in wanted.keys() & {"lead", "rhythm", "bass"}:
            if [e["t"] for e in expert(arrangement(tab, link, k))] != sorted(e["t"] for e in wanted[k]): raise Bad("The tab didn't come out right, so nothing was saved.")
        backup(name, d)
        if touched: replace(d + "/notes.mid", data)
        if tab != had: replace(d + "/realguitar-tab.json", json.dumps(tab, separators=(",", ":")).encode())
        return load(name)

def restore(name, which):
    with LOCK:
        d = folder(name); src = os.path.join(BACKUPS, name, which)
        if which not in os.listdir(os.path.join(BACKUPS, name)): raise Bad("That copy isn't there anymore.")
        files = {f: open(os.path.join(src, f), "rb").read() for f in ("notes.mid", "realguitar-tab.json") if os.path.exists(os.path.join(src, f))}
        backup(name, d)
        for f, data in files.items(): replace(d + "/" + f, data)
        return load(name)

# ------------------------------------------------------------------ sound
def stems(d):
    """-> the song's sound files by track: {"drums": [files], ...}. drums_1, drums_2 and so on are one track"""
    out = {}
    for f in sorted(os.listdir(d)):
        name, ext = os.path.splitext(f)
        if ext.lower() in (".opus", ".ogg", ".mp3", ".wav", ".flac", ".m4a") and not re.match(r"(preview|crowd)", name): out.setdefault(re.sub(r"_\d$", "", name), []).append(os.path.join(d, f))
    first = ["drums", "bass", "guitar", "rhythm", "keys", "vocals"]; return dict(sorted(out.items(), key=lambda t: (first.index(t[0]) if t[0] in first else 9 if t[0] != "song" else 10, t[0])))

SPEEDS = {f"{p / 100:g}" for p in (100, 95, 90, 85, 80, 75, 70, 60, 50, 40, 25)}   # the same as in editor.html

def sound(name, track, speed):
    files = stems(folder(name)).get(track)
    if not files: raise Bad("That track isn't in the song.")
    out = os.path.join(CACHE, re.sub(r"\W+", "_", f"{name} {track} {speed}") + ".wav")
    with LOCK: mine = MAKING.setdefault(out, threading.Lock())
    with mine, SOUND:                                                              # a few at a time, and never the same one twice
        if not os.path.exists(out):
            # one atempo goes down to half speed, so slower takes two
            tempo = "" if speed == 1 else f",atempo={speed}" if speed >= .5 else f",atempo=0.5,atempo={speed * 2:g}"; args = [x for f in files for x in ("-i", f)]
            subprocess.run([FFMPEG, "-v", "error", "-y", *args, "-filter_complex", f"amix=inputs={len(files)}:normalize=0,volume=0.7{tempo}", "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", out + ".tmp.wav"], check=True)
            os.replace(out + ".tmp.wav", out)
        data = open(out, "rb").read(); os.utime(out)
    with LOCK:
        for old in sorted((f for f in glob.glob(CACHE + "/*.wav") if not f.endswith(".tmp.wav")), key=os.path.getmtime)[:-24]: os.remove(old)
    return data

# ------------------------------------------------------------------ the page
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
        except Bad as e: self.send(dict(error=str(e)), code=400)
        except Exception as e:
            import traceback; traceback.print_exc(); self.send(dict(error=f"Something went wrong in the editor: {e!r}"), code=500)
    def do_GET(self):
        def work():
            u = urllib.parse.urlparse(self.path); q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            if u.path == "/": self.send(open(os.path.join(HERE, "editor.html"), "rb").read(), "text/html; charset=utf-8")
            elif u.path == "/songs": self.send(dict(editor=True, songs=songs()))
            elif u.path == "/song": self.send(load(q["name"]))
            elif u.path == "/sound":
                if q["speed"] not in SPEEDS: raise Bad("Unknown speed.")
                self.send(sound(q["name"], q["track"], float(q["speed"])), "audio/wav")
            else: self.send(dict(error="not found"), code=404)
        self.handle_one(work)
    def do_POST(self):
        def work():
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if self.headers.get("X-Chart-Editor") != "1": return self.send(dict(error="no"), code=403)                                    # not from another web page
            b = json.loads(body)
            if self.path == "/save": self.send(save(b["name"], b["stamp"], b["parts"]))
            elif self.path == "/restore": self.send(restore(b["name"], b["backup"]))
            else: self.send(dict(error="not found"), code=404)
        self.handle_one(work)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("songs", nargs="?", default=os.path.join(HERE, "..", "YARG Songs")); ap.add_argument("--port", type=int, default=8317); ap.add_argument("--no-open", action="store_true"); ap.add_argument("--backups"); a = ap.parse_args()
    SONGS = os.path.abspath(a.songs); PORT = a.port; url = f"http://127.0.0.1:{PORT}/"; BACKUPS = a.backups or BACKUPS
    FFMPEG = shutil.which("ffmpeg") or next((f for f in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg") if os.path.exists(f)), None)
    if not FFMPEG: sys.exit("ffmpeg is missing. Install it first (see the README).")
    SOUND = threading.Semaphore(4); MAKING = {}
    try: server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        if not a.no_open: webbrowser.open(url)
        sys.exit(f"The editor is already running: {url}")
    with tempfile.TemporaryDirectory(prefix="chart-editor-") as CACHE:
        print(f"Chart editor: {url}\nLeave this window open while you edit. Close it, or press Control-C, when you're done.")
        if not a.no_open: webbrowser.open(url)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
