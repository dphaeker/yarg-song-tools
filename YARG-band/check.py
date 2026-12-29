"""Check a finished song folder against YARG's loading rules.  check.py SONGFOLDER WORKFOLDER"""
import libs, sys, os, glob, pickle, subprocess, collections, numpy as np, mido, soundfile as sf
D, W = sys.argv[1:3]; m = mido.MidiFile(D + "/notes.mid"); TT = [(0, 500000)]; t = 0
for x in m.tracks[0]:
    t += x.time
    if x.type == "set_tempo": TT.append((t, x.tempo))
K = np.array([a for a, _ in TT]); S = np.cumsum([0] + [(b[0] - a[0]) * a[1] / 1e6 / m.ticks_per_beat for a, b in zip(TT, TT[1:])])
def sec(q): i = np.searchsorted(K, q, side="right") - 1; return S[i] + (q - K[i]) * TT[i][1] / 1e6 / m.ticks_per_beat
bad = 0
for tr in m.tracks[1:]:
    t = 0; on = {}; notes = []; lyr = {}
    for x in tr:
        t += x.time
        if x.type == "lyrics": lyr[t] = x.text
        if x.type == "note_on" and x.velocity:
            if x.note in on: bad += 1; print("  overlapping note", tr.name, x.note, t)
            on[x.note] = t
        elif x.type in ("note_off", "note_on") and x.note in on: notes.append((on.pop(x.note), t, x.note))
    if on: bad += 1; print("  note never ends", tr.name, on)
    notes.sort()
    if tr.name in ("PART GUITAR", "PART BASS", "PART KEYS"):
        c = collections.defaultdict(set); [c[a].add(n - 96) for a, _, n in notes]; ts = np.array([sec(a) for a in sorted(c)])
        if not all(0 <= f <= 4 for s in c.values() for f in s): bad += 1; print("  fret out of range")
        rate = max(((ts >= x) & (ts < x + 1)).sum() for x in ts)
        print(tr.name, len(c), "notes/chords, frets", [sum(f in s for s in c.values()) for f in range(5)], "chord sizes", dict(collections.Counter(map(len, c.values()))), "busiest second", rate, "closest %.3f s" % np.diff(ts).min(), "held", sum(b - a > 161 for a, b, _ in notes))
    if tr.name == "PART REAL_KEYS_X":
        k = [x for x in notes if x[2] >= 48]; print(tr.name, len(k), "keys", min(x[2] for x in k), "-", max(x[2] for x in k), "range moves", len(notes) - len(k)); bad += any(x[2] > 72 for x in k)
        R = {0: (48, 64), 2: (50, 65), 4: (52, 67), 5: (53, 69), 7: (55, 71), 9: (57, 72)}; mv = [x for x in notes if x[2] < 48]
        out = sum(not R[[y for y in mv if y[0] <= x[0]][-1][2]][0] <= x[2] <= R[[y for y in mv if y[0] <= x[0]][-1][2]][1] for x in k); print("  keys outside the visible range:", out)
    if tr.name == "PART VOCALS":
        ph = [x for x in notes if x[2] == 105]; sung = [x for x in notes if 36 <= x[2] <= 84]
        lost = [x for x in sung if not any(a <= x[0] and x[1] <= b for a, b, _ in ph)]; mute = [x for x in sung if x[0] not in lyr]; over = sum(a[1] > b[0] for a, b in zip(sung, sung[1:])) + sum(a[1] > b[0] for a, b in zip(ph, ph[1:]))
        first = [lyr.get(min((x[0] for x in sung if a <= x[0] < b), default=-1)) for a, b, _ in ph]
        print(tr.name, len(ph), "phrases", len(sung), "notes; outside a phrase", len(lost), "without text", len(mute), "overlapping", over, "phrases starting on a slide", sum(x == "+" for x in first), "empty phrases", first.count(None)); bad += len(lost) + len(mute) + over + first.count(None)
d = pickle.load(open(W + "/notes.pkl", "rb")); b = np.array(d["beats"]); lead = round((K[2] if K[1] == 0 else K[1]) / m.ticks_per_beat) if b[0] > .3 * np.median(np.diff(b)) else 0
print("tempo map: beats off by at most %.1f ms" % (1000 * max(abs(sec((lead + i) * m.ticks_per_beat) - x) for i, x in enumerate(b[1:], 1))))
def peek(f): x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "f32le", "-ac", "2", "-ar", "48000", "-"], capture_output=True, check=True).stdout, np.float32); return x
A = {os.path.basename(f)[:-5]: peek(f) for f in sorted(glob.glob(D + "/*.opus"))}; n = min(map(len, A.values()))
print({k: (round(len(v) / 96000, 1), round(20 * np.log10(v.std() + 1e-9), 1)) for k, v in A.items()}, "all together peak %.2f" % abs(sum(v[:n] for v in A.values())).max())
print("PROBLEMS" if bad else "OK", bad)
