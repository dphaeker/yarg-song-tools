"""Grades what was played in YARG, from its replay files, and writes a MIDI file of it.   grade.py [--all] [--open]
--all: also normal songs, not only the time course. Writes "My timing.html" and the folder "My playing (MIDI)"."""
import argparse, datetime, glob, html, json, os, subprocess
import numpy as np
from common import *
import replay
DATA = os.path.expanduser("~/Library/Application Support/YARC/YARG/nightly"); OUT = os.environ.get("TIMING_OUT", HERE)
PAD = {0: "kick", 1: "snare", 2: "hat", 3: "crash", 4: "tom", 5: "tom", 6: "tom", 7: "ride", 8: "crash"}
group = lambda d: "tom" if d.startswith("tom") else d
NOISE = .008                                   # seconds: closer than this can't be told from perfect


class Song:
    def __init__(self, folder):
        m = mido.MidiFile(folder + "/notes.mid"); self.tpb = m.ticks_per_beat; now = 0; self.tempo = []; self.sig = []
        for x in m.tracks[0]:
            now += x.time
            if x.type == "set_tempo": self.tempo.append((now, x.tempo))
            elif x.type == "time_signature": self.sig.append((now, x.numerator, x.denominator))
        self.k = np.array([t for t, _ in self.tempo]); self.s = [0.]
        for (a, v), (b, _) in zip(self.tempo, self.tempo[1:]): self.s.append(self.s[-1] + (b - a) * v / 1e6 / self.tpb)
        now = 0; self.notes = []
        for x in next((t for t in m.tracks if t.name == "PART ELITE_DRUMS"), []):
            now += x.time
            if x.type == "note_on" and x.velocity > 0 and 74 <= x.note <= 82: self.notes.append((self.sec(now), PAD[x.note - 74]))
        p = folder + "/course.json"; self.info = json.load(open(p)) if os.path.exists(p) else None

    def sec(self, tick):
        i = max(0, np.searchsorted(self.k, tick, side="right") - 1); return self.s[i] + (tick - self.k[i]) * self.tempo[i][1] / 1e6 / self.tpb

    def tick(self, t):
        i = max(0, np.searchsorted(self.s, t, side="right") - 1); return self.k[i] + (t - self.s[i]) * 1e6 * self.tpb / self.tempo[i][1]


def match(notes, hits, back=()):
    """Pairs every hit with a written note, following the drummer when the time drifts. back: when the click comes back. -> [(written time, seconds late, drum)], hits without a note"""
    T = np.array([t for t, _ in notes]); D = [d for _, d in notes]; used = set(); out = []; extra = 0; recent = []; home = None; back = sorted(back)
    for t, d, _ in hits:
        if back and t > back[0][0]:                      # a click starts or stops: whoever drifted away is expected back at home
            _, alone = back.pop(0)
            if alone: home = float(np.median(recent[-40:])) if home is None and len(recent) > 7 else home
            elif home is not None: recent = [home] * 5
        drift = float(np.median(recent[-9:])) if len(recent) >= 3 else 0.; lo, hi = np.searchsorted(T, [t - drift - .16, t - drift + .16])
        c = [(abs(t - T[i] - drift), i) for i in range(lo, hi) if i not in used and D[i] == group(d)]
        if not c: extra += 1; continue
        e, i = min(c); used.add(i); out.append((T[i], t - T[i], d)); recent.append(t - T[i])
    return sorted(out), extra


def line(x, y):
    """Straight line through the hits that a few stray ones don't pull away"""
    w = np.ones(len(x))
    for _ in range(8):
        p = np.polyfit(x, y, 1, w=np.sqrt(w)) if np.ptp(x) > .3 else np.array([0., np.average(y, weights=w)]); e = y - np.polyval(p, x); s = max(1.48 * np.median(abs(e)), .004); w = 1 / (1 + (e / (2 * s)) ** 2)
    return p, 1.48 * np.median(abs(e - np.median(e)))


def letter(err): return "A" if err <= .5 else "B" if err <= 1 else "C" if err <= 2 else "D"


def judge(song, hits):
    edges = [(s["start"] + .1, s["kind"] == "alone") for s in song.info["spans"]] if song.info else []
    pairs, extra = match(song.notes, hits, edges); r = dict(hit=len(pairs), notes=len(song.notes), extra=extra)
    if len(pairs) < 12: return None
    r["pairs"] = pairs; x, y = np.array([p[:2] for p in pairs]).T; first, last = hits[0][0], hits[-1][0]; r["played"] = float(np.mean([first - .2 <= t <= last + .2 for t, _ in song.notes]))
    ended = 0.; spans = song.info["spans"] if song.info else [dict(kind="click", loud=None, start=0., end=x[-1] + .1, bars=0)]
    base = [float(v) for s in spans if s["kind"] != "alone" for v in y[(x >= s["start"]) & (x < s["end"])]]; lag = float(np.median(base if len(base) > 7 else y)); r["lag"] = 1000 * lag
    r["spread"] = None; r["parts"] = []; sp = []
    for n, s in enumerate(spans):
        alone = s["kind"] == "alone"; beat = 60 / song.info["bpm"] if song.info else .5
        m = (x >= s["start"] - .01) & (x < s["end"] + (.05 if alone else -.01)); need = sum(s["start"] <= t < s["end"] for t, _ in song.notes)
        if m.sum() < 4 or alone and s["end"] > last + beat: continue
        p, wob = line(x[m] - s["end"], y[m])
        if not alone: wob = 1.48 * float(np.median(abs(y[m] - np.median(y[m]))))
        sp.append(wob)
        q = (x >= max(s["start"] - 8 * beat, spans[n - 1]["start"] + beat if n else 0)) & (x < s["start"] - .01); before = ended if alone and n and spans[n - 1]["kind"] == "alone" else float(np.median(y[q])) if q.sum() > 5 else lag; ended = float(p[1])
        land = float(p[1]) - before; length = s["end"] - s["start"]
        part = dict(kind=s["kind"], loud=s["loud"], start=s["start"], bars=s["bars"], land=1000 * land, wob=1000 * wob, hit=int(m.sum()), notes=need)
        if alone: part["err"] = 100 * max(0, abs(land) - NOISE) / length; part["pct"] = -100 * land / length      # more than 0: too fast
        else: part["err"] = None; part["pct"] = -100 * float(p[0]); part["place"] = 1000 * (float(np.median(y[m])) - lag)
        r["parts"].append(part)
    r["spread"] = 1000 * float(np.median(sp)) if sp else 0.
    A = [p for p in r["parts"] if p["kind"] == "alone"]; r["alone"] = len(A)
    if A:
        r["err"] = float(np.mean([min(p["err"], 8) for p in A])); r["pct"] = float(np.median([p["pct"] for p in A])); r["fast"] = sum(p["pct"] > 0 and p["err"] > 0 for p in A); r["slow"] = sum(p["pct"] < 0 and p["err"] > 0 for p in A); r["grade"] = letter(r["err"])
    else: r["grade"] = "A" if r["spread"] <= 10 else "B" if r["spread"] <= 16 else "C" if r["spread"] <= 24 else "D"
    return r


def write_midi(song, hits, h, path):
    """The drummer's own hits on the song's bars and tempo, for any music program."""
    m = mido.MidiFile(ticks_per_beat=song.tpb); g.PPQ; t0 = mido.MidiTrack(); g._emit(t0, [(a, 0, mido.MetaMessage("set_tempo", tempo=v)) for a, v in song.tempo] + [(a, 1, mido.MetaMessage("time_signature", numerator=n, denominator=d)) for a, n, d in song.sig])
    ev = []
    for t, d, v in hits:
        if t < 0: continue
        k = int(round(song.tick(t))); ev += [(k, 1, mido.Message("note_on", channel=9, note=replay.GM[d], velocity=max(1, min(127, round(v * 127))))), (k + 30, 0, mido.Message("note_off", channel=9, note=replay.GM[d], velocity=0))]
    tr = mido.MidiTrack(); tr.append(mido.MetaMessage("track_name", name=h["title"], time=0)); g._emit(tr, ev); m.tracks = [t0, tr]; m.save(path)


def songs():
    out = {}
    for f in glob.glob(glob.escape(SONGS) + "/*/song.ini"):
        d = dict(x.strip().split(" = ", 1) for x in open(f, encoding="utf-8", errors="replace") if " = " in x); out[(d.get("name"), d.get("artist"))] = os.path.dirname(f)
    return out


def sentence(r):
    if r["alone"]:
        n = r["alone"]; ok = n - r["fast"] - r["slow"]; times = lambda k: f"{k} time" + "s" * (k != 1)
        return f"Alone {times(n)}: ahead {r['fast']}, behind {r['slow']}, on time {ok}. On average {r['err']:.1f}% off the tempo."
    loud = {k: [p["pct"] for p in r["parts"] if p["loud"] == k] for k in ("soft", "loud")}; place = {k: [p["place"] for p in r["parts"] if p["loud"] == k] for k in ("soft", "loud")}
    if loud["soft"] and loud["loud"]:
        d = np.median(place["loud"]) - np.median(place["soft"]); return f"Your loud bars sit {abs(d):.0f} ms {'ahead of' if d < 0 else 'behind'} your soft ones. Your hits spread about {r['spread']:.0f} ms."
    return f"Your hits spread about {r['spread']:.0f} ms around your own average."


def page(R):
    e = html.escape; mm = lambda t: f"{int(t) // 60}:{int(t) % 60:02}"; out = []
    for h, r in R:
        rows = ""
        for p in r["parts"]:
            if p["kind"] != "alone" and r["alone"]: continue
            off = p["land"] if p["kind"] == "alone" else p["place"]; w = min(50, abs(off) / 3); side = f"right:50%" if off < 0 else "left:50%"; col = "var(--up)" if off < 0 else "var(--dn)"
            what = f"{p['bars']} bar{'s' * (p['bars'] != 1)}" + (f", {p['loud']}" if p["loud"] else ""); quiet = abs(off) <= 1000 * NOISE
            rows += f"<tr><td>{mm(p['start'])}<td>{what}<td class=b><i style='width:{w:.0f}%;{side};background:{col}'></i><td>{'on time' if quiet else f'{abs(off):.0f} ms ' + ('early' if off < 0 else 'late')}"
        out.append(f"<article><div class=h><b>{r['grade']}</b><div><h2>{e(h['title'])}</h2><span>{h['date']:%A %B} {h['date'].day}, {h['date']:%I:%M %p}".replace(", 0", ", ") + f" · {r['hit']} of {r['notes']} notes hit, {r['extra']} extra</span></div></div><p>{sentence(r)}</p><details{' open' if not out else ''}><summary>Every part</summary><table>{rows}</table></details></article>")
    css = ":root{color-scheme:light dark;--up:light-dark(#c8321f,#e8604c);--dn:light-dark(#2a6fc9,#4a90e2);--line:light-dark(#e2ded3,#3a3629)}body{margin:0 auto;max-width:820px;padding:28px 18px;font:16px/1.5 Helvetica,Arial,sans-serif;background:light-dark(#fff,#17150f);color:light-dark(#1b1a17,#f3efe4)}h1{font-size:36px;margin:0 0 6px}h2{font-size:20px;margin:0}article{border-top:1px solid var(--line);padding:20px 0}.h{display:flex;gap:14px;align-items:center}.h b{width:46px;height:46px;border-radius:50%;background:#f6c62d;color:#1b1a17;display:grid;place-items:center;font-size:24px;flex:none}.h span{opacity:.7}p{margin:10px 0}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td{padding:5px 8px 5px 0;border-bottom:1px solid var(--line);white-space:nowrap}.b{width:45%;position:relative}.b i{position:absolute;top:10px;height:12px;border-radius:3px}.b:after{content:'';position:absolute;left:50%;top:4px;bottom:4px;width:1px;background:currentColor;opacity:.5}"
    body = "".join(out) or "<p>Nothing to grade yet. Play a lesson to the end in YARG, then open this again.</p>"
    return f"<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>My timing</title><style>{css}</style><h1>My timing</h1><p>Where you were when the click or the music came back. Red to the left is early, blue to the right is late. A is within 0.5% of the tempo on average, B within 1%, C within 2%. Lessons where the click never stops are graded on how evenly your hits land.</p>{body}</html>"


def main():
    a = argparse.ArgumentParser(); a.add_argument("--all", action="store_true"); a.add_argument("--open", action="store_true"); a.add_argument("--data", default=DATA); a = a.parse_args()
    S = songs(); R = []; mids = OUT + "/My playing (MIDI)"; os.makedirs(mids, exist_ok=True)
    for f in glob.glob(glob.escape(a.data) + "/scores/replays/*.replay"):
        try: h, hits = replay.read(f)
        except Exception as x: print("can't read", os.path.basename(f), repr(x)); continue
        h["date"] = h["date"].replace(tzinfo=datetime.timezone.utc).astimezone(); folder = S.get((h["title"], h["artist"]))
        if not folder or len(hits) < 12: continue
        song = Song(folder)
        if not (song.info or a.all): continue
        r = judge(song, hits)
        if not r: continue
        write_midi(song, hits, h, f"{mids}/{h['date']:%Y-%m-%d %H.%M} {g.safe(h['title'])}.mid"); del r["pairs"]; R.append((h, r))
    R.sort(key=lambda z: z[0]["date"], reverse=True)
    for h, r in R[:15]: print(f"{h['date']:%m-%d %H:%M} {r['grade']} {h['title']}: {sentence(r)} ({r['hit']}/{r['notes']} hit, {r['extra']} extra)")
    open(OUT + "/My timing.html", "w").write(page(R))
    json.dump([dict(title=h["title"], date=h["date"].isoformat(), **r) for h, r in R], open(OUT + "/My timing.json", "w"))
    if a.open: subprocess.run(["open", OUT + "/My timing.html"])


if __name__ == "__main__": main()
