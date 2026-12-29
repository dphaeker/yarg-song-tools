"""Real Guitar, Real Rhythm and Real Bass charts for a song made with band.py, from a Guitar Pro tab, timed to the recording.
realguitar.py WORKFOLDER TAB SONGFOLDER [--rhythm "Guitar 1"] [--lead "Guitar 2"] [--low-d]
--rhythm: the tab's main guitar. Its bars are checked against the chords heard on the recording: where another bar of the
tab fits clearly better (wrong chord order, or a riff while the record's rhythm guitar keeps strumming), that one is used.
--lead: the tab's second guitar (several: "A,B", the first that plays in a bar). Where it rests, lead plays the main
guitar's riffs (bars of single notes), and otherwise doubles the rhythm guitar.
--low-d: the bass's lowest string is tuned down to D, as heard on the record. Without --rhythm or --lead that part is left out.
Writes realguitar-tab.json (YARG Real Guitar's chart format) and realguitar.json (the link) into the song folder."""
import libs, sys, os, json, glob, soundfile as sf, numpy as np, guitarpro, band, tabband, gp2yarg as g
from collections import Counter
STANDARD = {4: [28, 33, 38, 43], 6: [40, 45, 50, 55, 59, 64]}; HAMMER, PULL, SLIDE, BEND, VIBRATO, PALM, DEAD, ACCENT, LINKED = 1, 2, 8, 32, 64, 128, 256, 4096, 65536
Q = 480

def bar_map(W, path):
    """For each tab bar the recording's bar: the lined-up pairs, plus gaps that are the same length on both sides."""
    M, R = tabband.mine(W), tabband.tab(path); P = tabband.align(M, R); n, m = len(M["bass"]), len(R["bass"])
    # The tab is played straight through, so runs with the same shift belong together; a few similar bars can be
    # matched to a neighbour instead. Smooth each bar's shift over its surroundings.
    sh = np.array([j - i for i, j in P]); I = np.array([i for i, _ in P]); out = {}
    for i in range(n):
        near = np.abs(I - i) <= 12; s = Counter(sh[near].tolist()).most_common(1)[0][0] if near.any() else int(sh[np.argmin(np.abs(I - i))])
        if 0 <= i + s < m: out[i + s] = i
    return out, P

def tab_notes(song, t):
    bars = [g.Bar(h.timeSignature.numerator, h.timeSignature.denominator.value, repeat_open=h.isRepeatOpen, repeat_plays=h.repeatClose + 1 if h.repeatClose > -1 else 0,
                  alts=frozenset(k + 1 for k in range(8) if h.repeatAlternative & (1 << k)), section=h.marker.title if h.marker else None) for h in song.measureHeaders]
    order = g.unroll(bars); out = []; last = {}; plays = set(); nstr = len(t.strings)
    for pos, bi in enumerate(order):
        m = t.measures[bi]
        for b in sorted((b for v in m.voices for b in v.beats), key=lambda b: b.start):
            off = (b.start - m.header.start) * Q // 960; dur = b.duration.time * Q // 960
            for n in b.notes:
                s = nstr - n.string; kind = n.type.name
                if kind == "rest": continue
                plays.add(pos)
                if kind == "tie":
                    if s in last: last[s]["len"] = (pos - last[s]["bar"]) * 1920 + off + dur - last[s]["off"]
                    continue
                e = n.effect; tq = (PALM if e.palmMute else 0) | (VIBRATO if e.vibrato or b.effect.vibrato else 0) | (DEAD if kind == "dead" else 0) | (ACCENT if e.accentuatedNote or e.heavyAccentuatedNote else 0)
                x = dict(bar=pos, off=off, len=dur, s=s, f=n.value, t=tq, slides=[k.name for k in e.slides], hammer=e.hammer)
                if e.bend and max(k.value for k in e.bend.points): x["t"] |= BEND; x["bend"] = max(k.value for k in e.bend.points) / 4   # in whole steps
                p = last.get(s)
                if p and p["f"] != x["f"] and (pos - p["bar"]) * 1920 + off - p["off"] - p["len"] < 5:
                    if p["hammer"]: x["t"] |= HAMMER if x["f"] > p["f"] else PULL
                    if any(k in ("shiftSlideTo", "legatoSlideTo") for k in p["slides"]):
                        p["t"] |= SLIDE; p["slide"] = x["f"]
                        if "legatoSlideTo" in p["slides"]: x["t"] |= LINKED
                last[s] = x; out.append(x)
    return out, plays, order, bars, [x.value for x in reversed(t.strings)]

def pick_bars(notes, tuning, order, where, W, d, beats, jump=.35, bias=.25):
    """For each recording bar, the tab bar whose chords fit the guitar on the recording best, in the tab's order unless another fits clearly better."""
    B = np.array(d["bars"]); idx = np.arange(len(beats)); inv = {i: j for j, i in where.items()}; n, m = len(B), len(order); step = float(np.median(np.diff(beats)))
    x, sr = sf.read(glob.glob(W + "/stems/*(guitar)*.wav")[0]); x = x.mean(1) if x.ndim > 1 else x
    at = lambda q: float(np.interp(q, idx, beats)) if q <= idx[-1] else float(beats[-1] + (q - idx[-1]) * step)
    H = np.zeros((n, 8, 12)); T = np.zeros((m, 8, 12)); N = 1 << 17; hz = sr / N
    for i in range(n):
        for h in range(8):
            y = x[int(at(B[i] + h / 2) * sr):int(at(B[i] + h / 2 + .5) * sr)]
            if len(y) < 2000: continue
            S = np.abs(np.fft.rfft(y * np.hanning(len(y)), N))
            for p in range(40, 76): f = 440 * 2 ** ((p - 69) / 12) / hz; H[i, h, p % 12] += S[int(f * .985):int(f * 1.015) + 1].max()
    for a in notes:
        for h in range(a["off"] // 240, max(a["off"] // 240 + 1, -(-(a["off"] + a["len"]) // 240))):
            if a["bar"] + h // 8 < m: T[a["bar"] + h // 8, h % 8, (tuning[a["s"]] + a["f"]) % 12] += 1
    z = lambda a: (a - a.mean(-1, keepdims=True)) / (np.linalg.norm(a - a.mean(-1, keepdims=True), axis=-1, keepdims=True) + 1e-9)
    E = np.einsum("ihc,jhc->ij", z(H), z(T)) / 8; F = E.copy()
    single = riffs(notes); F[:, list(single)] -= bias          # the rhythm guitar keeps strumming under a riff
    for i, j in inv.items(): F[i, j] += bias * (j not in single)
    D = F[0].copy(); back = []
    for i in range(1, n):
        k = int(np.argmax(D)); go = np.concatenate(([-9e9], D[:-1])); stay = go >= D[k] - jump; back.append(np.where(stay, np.arange(m) - 1, k)); D = np.where(stay, go, D[k] - jump) + F[i]
    j = int(np.argmax(D)); P = [j]
    for b in back[::-1]: j = int(b[j]); P.append(j)
    P = P[::-1]; print("main guitar: recording bars played as another tab bar", {i: P[i] + 1 for i in range(n) if P[i] != inv.get(i)}, "fit %.2f, in tab order %.2f" % (np.mean([E[i, P[i]] for i in range(n)]), np.mean([E[i, j] for i, j in inv.items()])))
    return P

def riffs(notes):
    """Bars of single notes only."""
    hits = Counter((n["bar"], n["off"]) for n in notes); return {b for b, _ in hits} - {b for (b, _), c in hits.items() if c > 1}
def by_bar(notes, bars): return [n for n in notes if n["bar"] in bars]
def move(notes, P, where):
    """The notes placed on the recording's bars (as tab bars in order, which is what arrangement expects)."""
    inv = {i: j for j, i in where.items()}; out = []
    for i, j in enumerate(P):
        if i in inv: out += [dict(n, bar=inv[i], len=min(n["len"], 1920 - n["off"])) for n in notes if n["bar"] == j]
    return out

def arrangement(name, N, order, bars, off, stem, where, d, beats):
    """The part in YARG Real Guitar's chart format, and its Expert notes."""
    B = np.array(d["bars"]); idx = np.arange(len(beats)); step = float(np.median(np.diff(beats))); end = float(beats[-1] + step)
    def sec(bar, off):
        if bar not in where: return None
        q = B[where[bar]] + off / Q
        return float(np.interp(q, idx, beats)) if q <= idx[-1] else float(beats[-1] + (q - idx[-1]) * step)
    # Where the record fades out (or before the instrument comes in) there is nothing to play along to
    x, sr = sf.read(stem); x = x.mean(1) if x.ndim > 1 else x
    lv = np.array([np.sqrt((x[k:k + sr] ** 2).mean()) for k in range(0, len(x), sr)]); loud = np.flatnonzero(lv > .1 * np.median(lv[lv > 1e-3]))
    first, stop = loud[0] - .5, loud[-1] + 1; ev = []
    for n in sorted(N, key=lambda n: (n["bar"], n["off"], n["s"])):
        t = sec(n["bar"], n["off"])
        if t is None or not first <= t < stop: continue
        length = n["len"] / Q * step; note = {"s": n["s"], "f": n["f"]}
        if n["t"]: note["t"] = n["t"]
        for k in ("slide", "bend"):
            if k in n: note[k] = n[k]
        if ev and abs(ev[-1]["t"] - t) < 1e-3: ev[-1]["n"].append(note); ev[-1]["sus"] = max(ev[-1].get("sus", 0), length)
        else: ev.append({"t": round(t, 4), "n": [note], "sus": length, "_q": n["off"]})
    a = 1
    for e in ev:                                   # hand position, as the Guitar Pro linker works it out
        fr = [x["f"] for x in e["n"] if x["f"]]
        if fr and (min(fr) < a or max(fr) > a + 3): a = max(1, min(fr) if max(fr) - min(fr) > 3 else min(min(fr), max(1, max(fr) - 3)))
        e["anchor"] = [a, 4]
    for e, nx in zip(ev, ev[1:] + [{"t": end}]):   # held notes end just before the next one
        L = min(e["sus"], nx["t"] - e["t"]); e["sus"] = round(L * .92, 4) if L >= .35 else 0
        if not e["sus"]: del e["sus"]
        elif len(e["n"]) > 1: e["shapeEnd"] = round(e["t"] + e["sus"], 4)
    # Easier levels: Expert everything, Hard/Medium eighth notes, Easy beats, Beginner beats 1 and 3.
    # Chords get smaller too: the two lowest strings on Easy, only the lowest on Beginner
    clean = lambda e, most=6: {k: v[:most] if k == "n" else v for k, v in e.items() if k != "_q" and not (k == "shapeEnd" and most == 1)}
    keep = lambda every, most: [clean(e, most) for e in ev if e["_q"] % every == 0 and not any(x.get("t", 0) & LINKED for x in e["n"])]
    full = [clean(e) for e in ev]; lv = [keep(960, 1), keep(480, 2), keep(240, 6), full]; marks = []
    for pos, bi in enumerate(order):
        t = sec(pos, 0)
        if bars[bi].section and t is not None: marks.append((t, bars[bi].section.strip()))
    if not marks or marks[0][0] > ev[0]["t"]: marks.insert(0, (0, "Intro"))
    ph = [dict(name=nm, start=round(t, 4), end=round(u, 4), solo=False, levels=[[e for e in L if t - 1e-4 <= e["t"] < u - 1e-4] for L in lv]) for (t, nm), (u, _) in zip(marks, marks[1:] + [(end + 5, "")])]
    barset = set(B.tolist())
    return dict(name=name, type=name, song="", artist="", length=round(end, 4), strings=len(STANDARD[4 if name == "Bass" else 6]), tuning=(off + [0, 0])[:6], cents=0, capo=0,
                beats=[[round(float(t), 4), int(i in barset)] for i, t in enumerate(beats)], sections=[dict(name=nm, time=round(t, 4)) for t, nm in marks], phrases=ph), full, len(N) - sum(len(e["n"]) for e in ev)

def check(name, full, off, heard, beats):
    """How much of the part was heard on the recording at the same time."""
    std = STANDARD[4 if name == "Bass" else 6]; idx = np.arange(len(beats)); ht = np.array([np.interp(e.pos / 12, idx, beats) for e in heard]); hp = [np.array(e.pitches) for e in heard]
    n = same = octv = times = 0
    for e in full:
        near = [p for k in np.flatnonzero(np.abs(ht - e["t"]) < .07) for p in hp[k]]; times += bool(near)
        for x in e["n"]:
            p = std[x["s"]] + off[x["s"]] + x["f"]; n += 1; same += any(abs(q - p) < .6 for q in near); octv += any(abs((q - p + 6) % 12 - 6) < .6 for q in near)
    print(f"{name}: {len(full)} picks, something heard at {times / len(full):.0%}; of {n} notes same pitch {same / n:.0%}, any octave {octv / n:.0%}")

if __name__ == "__main__":
    A = sys.argv[1:]; opt = lambda k: A[A.index(k) + 1] if k in A else None; rhythm, lead = opt("--rhythm"), opt("--lead")
    W, path, folder = [a for i, a in enumerate(A) if a[:2] != "--" and (i == 0 or A[i - 1] not in ("--rhythm", "--lead"))]
    d, beats, PP, _ = band.build(W); where, pairs = bar_map(W, path); song = guitarpro.parse(path); arrs = []; link = dict(source="realguitar-tab.json")
    print("bars", len(where), "of", len(d["bars"]), "missing", [i for i in range(len(d["bars"])) if i not in where.values()], "| shifts", sorted(Counter(j - i for j, i in where.items()).items()))
    track = lambda x: tab_notes(song, next(t for t in song.tracks if t.name.strip() == x.strip())); main = track(rhythm) if rhythm else None
    if main: steady = move(main[0], pick_bars(main[0], main[4], main[2], where, W, d, beats), where)
    for name, key, names, stem in (("Lead", "guitar", lead, "guitar"), ("Rhythm", "rhythm", rhythm, "guitar"), ("Bass", "bass", next(t.name for t in song.tracks if "bas" in t.name.lower()), "bass")):
        if not names: continue
        got = [track(x) for x in names.split(",")]; _, _, order, bars, tuning = got[0]; N = got[0][0]
        if name == "Rhythm": N = steady
        if name == "Lead":
            N = []; taken = set()
            if main: riff = riffs(main[0])
            for notes, plays in [g[:2] for g in got] + ([(by_bar(main[0], riff), riff), (steady, {n["bar"] for n in steady})] if main else []): N += [n for n in notes if n["bar"] not in taken]; taken |= plays
        off = [x - y for x, y in zip(tuning, STANDARD[len(tuning)])]
        if name == "Bass" and "--low-d" in A: off[0] -= 2
        arr, full, lost = arrangement(name, N, order, bars, off, glob.glob(f"{W}/stems/*({stem})*.wav")[0], where, d, beats)
        arrs.append(arr); link[key] = name; check(name, full, off, PP[stem], beats)
        print("   notes per level", [sum(len(p["levels"][k]) for p in arr["phrases"]) for k in range(4)], "left out (not on the record)", lost, "tuning", off)
    json.dump(dict(format="yarg-realguitar", version=1, source=os.path.basename(path), arrangements=arrs), open(folder + "/realguitar-tab.json", "w"), separators=(",", ":"))
    json.dump(dict(link, offset=0), open(folder + "/realguitar.json", "w"), indent=2)
