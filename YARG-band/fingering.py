"""Real Guitar and Real Bass charts from the recording alone, without a tab.   fingering.py WORKFOLDER SONGFOLDER
band.py's heard notes say what is played; this works out where on the neck: playable shapes, little hand movement, low frets
and open strings first. One guitar part (a recording's guitars can't be told apart), used for both lead and rhythm."""
import libs, sys, os, json, glob, itertools, functools, numpy as np, band, realguitar as rg, gp2yarg as g
from collections import Counter
SPAN = 3                                                       # frets between the lowest and highest finger

def tuning(ev, std):
    """How much the strings are tuned down (semitones, lowest string first), judged by notes below the normal range"""
    low = Counter(e.pitches[0] for e in ev); n = sum(low.values()); need = max(3, .01 * n)
    d = next((k for k in (5, 4, 3, 2, 1) if sum(c for p, c in low.items() if p == std[0] - k) >= need), 0)
    if d == 0: return [0] * len(std)
    if d == 2: return [-2] + [0] * (len(std) - 1)              # drop D is far more common than everything a whole step down
    return [-d] * len(std)

@functools.lru_cache(None)
def shapes(pitches, strings):
    """All ways to hold these pitches: tuples of (string, fret). Notes that can't be reached are left out, the lowest is kept"""
    for size in range(min(len(pitches), len(strings)), 0, -1):
        out = []
        for sub in itertools.combinations(pitches, size):
            if sub[0] != pitches[0] and size > 1: continue
            for ss in itertools.combinations(range(len(strings)), size):
                fr = [p - strings[s] for p, s in zip(sub, ss)]; held = [f for f in fr if f]
                if min(fr) < 0 or max(fr) > 19 or (held and max(held) - min(held) > SPAN + (min(held) > 7)): continue
                lost = len({q % 12 for q in pitches} - {q % 12 for q in sub})
                fingers = len(held) if not held or held.count(min(held)) < 2 or 0 in fr else len([f for f in held if f > min(held)]) + 1     # a barre is one finger
                if fingers > 4: continue
                gaps = ss[-1] - ss[0] + 1 - size
                out.append((tuple(zip(ss, fr)), .5 * lost + .35 * gaps + (.05 * np.mean(held) + .1 * (max(held) - min(held)) if held else 0), min(held) if held else None))
        if out: return sorted(out, key=lambda x: x[1])[:24]
    return []

def finger(ev, strings):
    """The cheapest way through the whole song -> [(event, shape)]"""
    beam = [(0.0, None, None, ())]; last = None; kept = []      # cost, hand position, shape before, path
    for e in ev:
        S = shapes(e.pitches, strings)
        if not S: continue
        near = 1.0 if last is None else max(.15, 1 - (e.pos - last) / 96); new = {}
        for cost, hand, prev, path in beam:
            for sh, c, pos in S:
                h = hand if pos is None else pos if hand is None or not hand <= pos <= hand + 1 else hand
                t = cost + c + (near * .3 * min(8, abs(h - hand)) if h is not None and hand is not None else 0)
                if (h, sh) not in new or new[h, sh][0] > t: new[h, sh] = (t, h, sh, (path, sh))
        beam = sorted(new.values(), key=lambda x: x[0])[:60]; last = e.pos; kept.append(e)
    out, path = [], beam[0][3]
    while path: out.append(path[1]); path = path[0]
    return list(zip(kept, out[::-1]))

def tidy(ev, chords):
    """Repeats of a chord that are only partly heard get the whole chord back, within the same bar"""
    if not chords: return ev
    out = list(ev)
    for i, e in enumerate(ev):
        if len(e.pitches) != 2: continue
        for k in (i - 1, i + 1):
            if 0 <= k < len(ev) and abs(ev[k].pos - e.pos) <= 12 and len(ev[k].pitches) > 2 and set(e.pitches) <= set(ev[k].pitches): out[i] = band.Ev(e.pos, e.end, ev[k].pitches); break
    return out

def make(W, folder, built=None):
    d, beats, P, _ = built or band.build(W); B = np.array(d["bars"]) * 12; n = len(B); where = {i: i for i in range(n)}
    bars = [g.Bar(4, 4, section=f"Part {i // 8 + 1}" if i % 8 == 0 else None) for i in range(n)]; arrs = []; link = dict(source="realguitar-tab.json")
    for name, part, keys, size in (("Lead", "guitar", ("guitar", "rhythm"), 6), ("Bass", "bass", ("bass",), 4)):
        ev = tidy(P[part], size == 6)
        if len(ev) < 20: print(name, "left out: hardly anything heard"); continue
        off = tuning(ev, rg.STANDARD[size]); strings = tuple(a + b for a, b in zip(rg.STANDARD[size], off)); N = []; F = finger(ev, strings)
        for k, (e, sh) in enumerate(F):
            i = int(np.searchsorted(B, e.pos, side="right")) - 1
            if i < 0: continue
            nxt = F[k + 1][0].pos if k + 1 < len(F) else e.end
            N += [dict(bar=i, off=(e.pos - int(B[i])) * 40, len=max(1, min(e.end, nxt) - e.pos) * 40, s=s, f=f, t=0) for s, f in sh]
        arr, full, lost = rg.arrangement(name, N, list(range(n)), bars, off, glob.glob(f"{glob.escape(W)}/stems/*({part})*.wav")[0], where, d, beats)
        arrs.append(arr); link.update({k: name for k in keys})
        moves = [abs(a["anchor"][0] - b["anchor"][0]) for a, b in zip(full, full[1:])]
        print(f"{name}: {len(full)} picks, {sum(len(e['n']) > 1 for e in full)} chords, tuning {off}, highest fret {max(x['f'] for e in full for x in e['n'])}, hand moves {sum(m > 0 for m in moves)}, not on the record {lost}")
    if not arrs: return
    json.dump(dict(format="yarg-realguitar", version=1, source="transcribed from the recording", arrangements=arrs), open(folder + "/realguitar-tab.json", "w"), separators=(",", ":"))
    json.dump(dict(link, offset=0), open(folder + "/realguitar.json", "w"), indent=2)

if __name__ == "__main__": make(*sys.argv[1:3])
