"""Real Guitar and Real Bass charts from the recording alone, without a tab.   fingering.py WORKFOLDER SONGFOLDER
band.py's heard notes say what is played; this works out where on the neck: playable shapes, little hand movement, low frets
and open strings first. techniques.py adds bends, slides, hammer-ons and pull-offs. Where a melody is played above the chords,
lead gets the melody and rhythm the chords; elsewhere both play everything."""
import libs, sys, os, json, glob, pickle, itertools, functools, numpy as np, band, techniques as tq, realguitar as rg, gp2yarg as g
from collections import Counter
SPAN = 3                                                       # frets between the lowest and highest finger

def tuning(ev, std):
    """How much the strings are tuned down (semitones, lowest string first), judged by notes below the normal range"""
    low = Counter(e.pitches[0] for e in ev); n = sum(low.values()); need = max(3, (.04 if len(std) == 6 else .01) * n)      # a guitar track often has a few low notes from other instruments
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

def finger(ev, strings, tied=()):
    """The cheapest way through the whole song -> [(event, shape)]. tied: events that must stay on the string of the one before"""
    beam = [(0.0, None, None, ())]; last = None; kept = []      # cost, hand position, shape before, path
    for e in ev:
        S = shapes(e.pitches, strings)
        if not S: continue
        near = 1.0 if last is None else max(.15, 1 - (e.pos - last) / 96); new = {}
        for cost, hand, prev, path in beam:
            for sh, c, pos in S:
                h = hand if pos is None else pos if hand is None or not hand <= pos <= hand + 1 else hand
                t = cost + c + (3 if e.pos in tied and prev and sh[0][0] != prev[0][0] else 0) + (near * .3 * min(8, abs(h - hand)) if h is not None and hand is not None else 0)
                if (h, sh) not in new or new[h, sh][0] > t: new[h, sh] = (t, h, sh, (path, sh))
        beam = sorted(new.values(), key=lambda x: x[0])[:60]; last = e.pos; kept.append(e)
    out, path = [], beam[0][3]
    while path: out.append(path[1]); path = path[0]
    return list(zip(kept, out[::-1]))

def steady(ev):
    """Repeats of a chord on the same lowest note, of which some notes were missed, get the whole chord back"""
    out = list(ev)
    for i, e in enumerate(ev):
        if len(e.pitches) < 2: continue
        for k in (i - 1, i + 1):
            if 0 <= k < len(ev) and abs(ev[k].pos - e.pos) <= 12 and set(out[i].pitches) < set(ev[k].pitches) and ev[k].pitches[0] == e.pitches[0]: out[i] = band.Ev(e.pos, e.end, ev[k].pitches)
    return out

def split(ev, bars, bends, gap=4):
    """-> lead, rhythm, number of bars where a separate melody runs above the chords. A bent note always belongs to lead alone"""
    by = {}; lead, rhythm, n = [], [], 0
    for e in ev: by.setdefault(int(np.searchsorted(bars, e.pos, side="right")), []).append(e)
    for w in sorted(by):
        E = by[w]; P = sorted(p for e in E for p in e.pitches); best = None
        for a, b in zip(P, P[1:]):
            if b - a < gap: continue
            cut = (a + b) / 2; up = [tuple(q for q in e.pitches if q > cut) for e in E]; low = sum(e.pitches[0] < cut for e in E); tune = [u for u in up if u]
            if len(tune) < 3 or low < 3 or len(set(tune)) < 3 or np.mean([len(u) == 1 for u in tune]) < .7: continue
            own = np.mean([e.pitches[0] > cut for e, u in zip(E, up) if u])
            if own >= .3 and (best is None or b - a + 3 * own > best[0]): best = (b - a + 3 * own, cut)
        if not best:
            alone = [e for e in E if e.pos in bends and len(e.pitches) > 1]; n += bool(alone)
            lead += [e._replace(pitches=e.pitches[-1:]) if e in alone else e for e in E]; rhythm += [e._replace(pitches=e.pitches[:-1]) if e in alone else e for e in E]; continue
        n += 1
        for e in E:
            u, d = tuple(q for q in e.pitches if q > best[1]), tuple(q for q in e.pitches if q < best[1])
            if u: lead.append(e._replace(pitches=u))
            if d: rhythm.append(e._replace(pitches=d))
    return lead, rhythm, n

def clock(ev, heard, beats):
    k = heard["conf"] >= .35; o = np.argsort(heard["onset"][k]); idx = np.arange(len(beats))
    return (*(heard[q][k][o] for q in ("onset", "offset", "pitch", "conf")), lambda pos: float(np.interp(pos / 12, idx, beats)))

def find_bends(ev, heard, S, beats):
    """-> events with bent notes at their fretted pitch, {pos: (fretted pitch, semitones bent)}. Looks in everything heard, then
    finds the notes in the chart they belong to"""
    on, off, pit, conf, sec = clock(ev, heard, beats); out = list(ev); bends = {}; when = np.array([sec(e.pos) for e in ev])
    for t0, t1, p, c in zip(on, off, pit, conf):
        if c < .4 or p < 50: continue
        later = on[(on > t0 + .05) & (np.abs(pit - p) <= 5)]; b = tq.bend(S, t0, min(max(t1, t0 + .2), later[0] + .01 if len(later) else 9e9), p)
        if not b or min(abs(b[0] - p), abs(b[0] + b[1] - p)) > .6: continue
        p, up = b
        for i in np.argsort(np.abs(when - t0))[:2]:
            e = out[i]
            if e is None or abs(when[i] - t0) > .11 or e.pos in bends or not {p, p + up} & set(e.pitches): continue
            bends[e.pos] = b; out[i] = e._replace(pitches=tuple(q for q in e.pitches if q < p) + (p,))
            if i + 1 < len(out) and out[i + 1] and out[i + 1].pitches == (p + up,) and when[i + 1] - t0 < .3: out[i] = out[i]._replace(end=max(e.end, out[i + 1].end)); out[i + 1] = None      # the bend's top, heard as a note
            break
    return [e for e in out if e], bends

def connect(out, heard, S, flux, beats, bends, bass=False):
    """-> {pos: "legato" or "slide"} for notes that aren't picked. S: the pitch map for slides. On bass only slides are reliable"""
    on, off, pit, _, sec = clock(out, heard, beats); how = {}
    def start(e, p):                                            # when the note was really heard, and until when
        m = np.flatnonzero((np.abs(on - sec(e.pos)) < .1) & (np.abs(pit - p) < .6)); j = m[np.argmin(np.abs(on[m] - sec(e.pos)))] if len(m) else None
        return (float(on[j]), float(off[j])) if j is not None else (sec(e.pos), sec(max(e.end, e.pos + 1)))
    alone = on[[len({int(x) for x in pit[np.abs(on - t) < .045]}) == 1 for t in on]]; sharp = np.sort([tq.pick(flux, x) for x in alone])
    for a, b in zip(out, out[1:]):
        if len(a.pitches) != len(b.pitches) or b.pos in bends or a.pos in bends: continue
        p, q = a.pitches[0], b.pitches[0]; (a0, a1), (b0, _) = start(a, p), start(b, q); d = abs(q - p)
        if not 1 <= d <= 12 or not .05 < b0 - a0 <= .8 or b0 - a1 > .1 or any(y - x != q - p for x, y in zip(a.pitches, b.pitches)): continue
        if d >= (3 if bass else 2) and tq.slid(S, p, q, b0, 7 if bass else 5): how[b.pos] = "slide"
        elif not bass and len(a.pitches) == 1 and d <= 5 and len(sharp) and tq.unpicked(np.searchsorted(sharp, tq.pick(flux, b0)) / len(sharp), b0 - a0) > SURE: how[b.pos] = "legato"
    return how
SURE = .7

def make(W, folder, built=None, plain=False, only=None):
    """only: write just this part again and leave the others in the song as they are"""
    d, beats, P, _ = built or band.build(W); B = np.array(d["bars"]) * 12; n = len(B); where = {i: i for i in range(n)}; H = {k: pickle.load(open(f"{W}/{k}_heard.pkl", "rb")) for k in ("notes",)}["notes"]
    bars = [g.Bar(4, 4, section=f"Part {i // 8 + 1}" if i % 8 == 0 else None) for i in range(n)]; arrs = []; link = dict(source="realguitar-tab.json")
    guitar = steady(band.too_fast(band.events(H["guitar"], beats, band.GUITAR_CONF, 38, 88), beats, 12)); bends = {}; sound = lambda part: tq.load(glob.glob(f"{glob.escape(W)}/stems/*({part})*.wav")[0])
    if not plain and not only and len(guitar) >= 20: x = sound("guitar"); S, flux = tq.pitch_map(x, 1536); guitar, bends = find_bends(guitar, H["guitar"], S, beats); maps = dict(guitar=(tq.pitch_map(x, 1024)[0], flux))
    if not plain and len(P["bass"]) >= 20: maps = {**(maps if not only and len(guitar) >= 20 else {}), "bass": tq.pitch_map(sound("bass"), 2048)}
    lead, rhythm, cut = split(guitar, B, bends); todo = [("Lead", "guitar", "guitar", lead, 6), ("Rhythm", "rhythm", "guitar", rhythm, 6), ("Bass", "bass", "bass", P["bass"], 4)]
    if not cut: todo.pop(1)
    if only: todo = [t for t in todo if t[0] == only]
    for name, key, part, ev, size in todo:
        if len(ev) < 20: print(name, "left out: hardly anything heard"); continue
        stem = glob.glob(f"{glob.escape(W)}/stems/*({part})*.wav")[0]; how = {} if plain else connect(ev, H[part], *maps[part], beats, bends if size == 6 else {}, size == 4)
        off = tuning(guitar if size == 6 else ev, rg.STANDARD[size]); strings = tuple(a + b for a, b in zip(rg.STANDARD[size], off)); N = []; F = finger(ev, strings, frozenset(how)); count = Counter(); before = None
        for k, (e, sh) in enumerate(F):
            i = int(np.searchsorted(B, e.pos, side="right")) - 1
            if i < 0: continue
            nxt = F[k + 1][0].pos if k + 1 < len(F) else e.end
            new = [dict(bar=i, off=(e.pos - int(B[i])) * 40, len=max(1, min(e.end, nxt) - e.pos) * 40, s=s, f=f, t=0) for s, f in sh]
            for x in new:
                if size == 6 and e.pos in bends and x["f"] and strings[x["s"]] + x["f"] == bends[e.pos][0]: x["t"] |= rg.BEND; x["bend"] = bends[e.pos][1] / 2; count["bends"] += 1
            slide = how.get(e.pos) == "slide"
            if e.pos in how and before and [x["s"] for x in before] == [x["s"] for x in new] and not (slide and any(x["f"] == 0 for x in before + new)):
                for a, b in zip(before, new):
                    up = b["f"] > a["f"]
                    if slide: a["t"] |= rg.SLIDE; a["slide"] = b["f"]; b["t"] |= rg.LINKED; a["len"] = int(B[b["bar"]] - B[a["bar"]]) * 40 + b["off"] - a["off"]
                    elif len(new) == 1 and b["f"] != a["f"]: b["t"] |= rg.HAMMER if up else rg.PULL
                if slide or len(new) == 1: count["slides" if slide else "hammer-ons" if up else "pull-offs"] += 1
            N += new; before = new
        arr, full, lost = rg.arrangement(name, N, list(range(n)), bars, off, stem, where, d, beats)
        arrs.append(arr); link[key] = name
        if key == "guitar" and not cut: link["rhythm"] = name
        moves = [abs(a["anchor"][0] - b["anchor"][0]) for a, b in zip(full, full[1:])]
        print(f"{name}: {len(full)} picks, {sum(len(e['n']) > 1 for e in full)} chords, tuning {off}, highest fret {max(x['f'] for e in full for x in e['n'])}, hand moves {sum(m > 0 for m in moves)}, {dict(count) or 'no techniques'}, not on the record {lost}")
    if cut and not only: print(f"a melody above the chords in {cut} bars")
    if not arrs: return
    if only:
        old = json.load(open(folder + "/realguitar-tab.json")); old["arrangements"] = [arrs[0] if a["name"] == only else a for a in old["arrangements"]]
        json.dump(old, open(folder + "/realguitar-tab.json", "w"), separators=(",", ":")); return
    json.dump(dict(format="yarg-realguitar", version=1, source="transcribed from the recording", arrangements=arrs), open(folder + "/realguitar-tab.json", "w"), separators=(",", ":"))
    json.dump(dict(link, offset=0), open(folder + "/realguitar.json", "w"), indent=2)

if __name__ == "__main__": make(*sys.argv[1:3])
