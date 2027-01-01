"""The practice mode: what a song looks like to a drummer, and the grade of every take.
Takes are kept in takes/ and, as MIDI files, in "My playing (MIDI)". Songs played in YARG itself are read from its replay files."""
import datetime, glob, json, os, threading
import numpy as np
from common import *
import charts, gapsongs, grade, replay
Bad = charts.Bad; CACHE = {}; LOCK = threading.Lock(); TAKES = HERE + "/takes"; MIDIS = HERE + "/My playing (MIDI)"; REPLAYS = grade.DATA + "/scores/replays"


def library():
    """Every song with what the modes need to list it. Lessons and the songs made with gapsongs.py have a group of their own."""
    steady = {}
    if os.path.exists(HERE + "/steady.txt"):
        for l in open(HERE + "/steady.txt"):
            p = l.strip().split(" | ")
            if len(p) == 8 and p[2][0].isdigit(): steady[p[7]] = float(p[2])
    out = []
    for s in charts.songs():
        n = s["name"]; c = f"{charts.SONGS}/{n}/course.json"; s.update(title=n, group="Songs", kind="song", steady=steady.get(n))
        if n.startswith(gapsongs.ARTIST + " - "): s.update(group="Songs with stops, for YARG", kind="stops")
        elif os.path.exists(c): c = json.load(open(c)); s.update(title=c["title"], group=c["part"], kind="lesson")
        out.append(s)
    return out


def load(name):
    d = charts.folder(name); mark = os.stat(d + "/notes.mid").st_mtime_ns
    with LOCK:
        if name in CACHE and CACHE[name]["mark"] == mark: return CACHE[name] | dict(stamp=charts.stamp(d))
    names = {t.name for t in mido.MidiFile(d + "/notes.mid").tracks}
    if "PART ELITE_DRUMS" not in names: raise Bad("This song has no drum part.")
    lesson = json.load(open(d + "/course.json")) if os.path.exists(d + "/course.json") else None
    try: c = gapsongs.Chart(d)
    except ValueError: raise Bad("The drum part of this song is empty.")
    hidden = []
    if lesson:
        now = 0
        for m in next(t for t in c.mid.tracks if t.name == "EVENTS"):
            now += m.time
            if m.type == "text" and ALONE in m.text: hidden.append([c.sec(now), 1e9])
            elif m.type == "text" and TOGETHER in m.text and hidden: hidden[-1][1] = c.sec(now)
        speed = np.array([lesson["bpm"]] * 2)
    else: _, speed = c.even_out()
    fills, N = c.fills(); notes = sorted((round(float(c.sec(i["tick"])), 4), i["pad"]) for i in charts.read_drums(charts.named(c.mid))); beats = []
    for b, (a, z) in enumerate(zip(c.bars, c.bars[1:])): beats += [[round(float(c.sec(t)), 4), b, int(t == a)] for t in range(a, z, c.tpb)]
    x = dict(mark=mark, stamp=charts.stamp(d), chart=c, notes=notes, beats=beats, bars=[round(float(c.sec(t)), 4) for t in c.bars], fills=fills, bpm=round(float(np.median(speed)), 1),
             low=round(float(np.percentile(speed, 5)), 1), high=round(float(np.percentile(speed, 95)), 1), lesson=lesson, hidden=hidden, tracks=list(charts.stems(d)),
             stops={} if lesson else {str(k): gapsongs.choose(fills, N, k) for k in (1, 2, 4, 8)})
    with LOCK: CACHE[name] = x
    return x


class Take(grade.Song):
    """The song at the speed it was played"""
    def __init__(self, x, rate, spans, until):
        c = x["chart"]; self.tpb = c.tpb; self.sig = []; now = 0
        for m in c.mid.tracks[0]:
            now += m.time
            if m.type == "time_signature": self.sig.append((now, m.numerator, m.denominator))
        self.tempo = [(a, int(round(v / rate))) for a, v in c.tempo]; self.k = np.array(c.k); self.s = [s / rate for s in c.s]; a = spans[0]["start"]
        self.notes = [(t / rate, "hat" if p == "openhat" else "crash" if "crash" in p else "tom" if p.startswith("tom") else p) for t, p in x["notes"] if p != "pedal" and a - .01 <= t <= until]
        self.info = dict(bpm=x["bpm"] * rate, spans=[dict(s, start=s["start"] / rate, end=s["end"] / rate) for s in spans])


def number(v, a, b):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not a <= v <= b: raise Bad("The take has a number in it that can't be right, so it wasn't graded.")
    return float(v)


def points(r, spans, rate):
    """What the page draws: every hit in the time of the song, and each drum by itself"""
    lag = r["lag"]; r["points"] = [[round(t * rate, 3), round(1000 * d - lag, 1), p] for t, d, p in r.pop("pairs")]; drums = {}
    click = [(s["start"], s["end"]) for s in spans if s["kind"] != "alone"]
    for t, d, p in r["points"]:
        if any(a <= t < b for a, b in click): drums.setdefault(grade.group(p), []).append(d)
    r["drums"] = {k: [round(float(np.median(v)), 1), len(v)] for k, v in drums.items() if len(v) >= 6}
    for p in r["parts"]: p["start"] *= rate
    r["says"] = grade.sentence(r); return r


def take(q):
    x = load(q["name"]); rate = number(q["rate"], .2, 2); kinds = {"click", "thin", "alone"}
    spans = [dict(kind=s["kind"] if s["kind"] in kinds else "click", loud=s.get("loud") if s.get("loud") in ("soft", "loud", "build") else None, start=number(s["start"], -1, 1e5), end=number(s["end"], 0, 1e5), bars=int(number(s["bars"], 0, 1e4))) for s in q["spans"]]
    hits = sorted((number(t, -60, 1e5) / rate, d, number(v, 0, 1)) for t, d, v in q["hits"] if d in replay_names)
    if len(hits) < 12 or not spans: raise Bad("Too few hits to grade. Play at least a few bars.")
    until = max(h[0] for h in hits) * rate + .3; song = Take(x, rate, spans, until); r = grade.judge(song, hits)
    if not r: raise Bad("Too few of your hits match the notes, so there's no grade. Check under Pads that every pad is the right drum.")
    points(r, spans, rate)
    when = datetime.datetime.now(); title = x["lesson"]["title"] if x["lesson"] else q["name"]
    r.update(name=q["name"], title=title, when=when.isoformat(timespec="seconds"), rate=rate, setup=str(q.get("setup", ""))[:200], bpm=round(x["bpm"] * rate, 1))
    os.makedirs(MIDIS, exist_ok=True); os.makedirs(TAKES, exist_ok=True); file = f"{when:%Y-%m-%d %H.%M.%S} {g.safe(title)}"
    grade.write_midi(song, hits, dict(title=title), f"{MIDIS}/{file}.mid"); r["midi"] = file + ".mid"
    json.dump(dict(r, hits=[[round(t * rate, 4), d, round(v, 3)] for t, d, v in hits], spans=spans), open(f"{TAKES}/{file}.json", "w")); return r


SHORT = ("file", "name", "title", "when", "grade", "says", "setup", "rate", "err", "spread", "alone")
SEEN = {}


def kept(path, make):
    """A file's take, read once"""
    key = (path, os.stat(path).st_mtime_ns)
    if key not in SEEN:
        try: SEEN[key] = make(path)
        except Exception as e: print("can't read", os.path.basename(path), repr(e)); SEEN[key] = None
    return SEEN[key]


def from_yarg(path):
    """A lesson or a song with stops that was played in YARG itself, graded like a take. None for anything else."""
    h, hits = replay.read(path); d = YARG.get((h["title"], h["artist"]))
    if not d or len(hits) < 12: return None
    song = grade.Song(d)
    if not song.info: return None
    r = grade.judge(song, hits)
    if not r: return None
    when = h["date"].replace(tzinfo=datetime.timezone.utc).astimezone().replace(tzinfo=None); points(r, song.info["spans"], 1); file = f"{when:%Y-%m-%d %H.%M} {g.safe(h['title'])}.mid"
    os.makedirs(MIDIS, exist_ok=True); grade.write_midi(song, hits, h, f"{MIDIS}/{file}")
    return dict(r, name=os.path.basename(d), title=h["title"], when=when.isoformat(timespec="seconds"), rate=1, setup="Played in YARG", bpm=song.info["bpm"], midi=file, spans=song.info["spans"])


YARG = {}


def takes():
    """Every take, the newest first"""
    global YARG
    out = []; theirs = glob.glob(glob.escape(REPLAYS) + "/*.replay")
    if any((f, os.stat(f).st_mtime_ns) not in SEEN for f in theirs): YARG = grade.songs()
    for f in glob.glob(glob.escape(TAKES) + "/*.json"):
        r = kept(f, lambda f: json.load(open(f)))
        if r: out.append(r | dict(file=os.path.basename(f)))
    for f in theirs:
        r = kept(f, from_yarg)
        if r: out.append(r | dict(file=os.path.basename(f)))
    return sorted(out, key=lambda r: r["when"], reverse=True)


def short(rows): return [{k: r.get(k) for k in SHORT} for r in rows]
def history(name): return short([r for r in takes() if r["name"] == name][:12])


def one(file):
    r = next((r for r in takes() if r["file"] == file), None)
    if not r: raise Bad("That take isn't there anymore.")
    return {k: v for k, v in r.items() if k != "hits"} | dict(takes=history(r["name"]))


replay_names = {"kick", "snare", "hat", "crash", "ride", "tom1", "tom2", "tom3"}
