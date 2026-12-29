"""Check transcribed songs: timing against the sound, bar lines, triplets; --bars lists every bar (12 or 16 places a bar line)."""
import sys, os, pickle, collections, numpy as np
from rec2yarg import Env, snd
def check(W):
    d = pickle.load(open(W + "/notes.pkl", "rb")); raw = pickle.load(open(W + "/raw.pkl", "rb"))
    b, n, st = d["beats"], d["notes"], d["stats"]; at = lambda q: np.interp(q / 12, np.arange(len(b)), b)
    r = dict(bpm=round(60 / np.median(np.diff(b))), secs=round(at(n[-1][0])), notes=len(n), **{k: st[k] for k in ("beats", "triplet_beats", "swung16_beats", "stumbles", "bars_agree", "odd_bars", "meter")})
    for k, p in (("kick", 36), ("snare", 38)):
        e = Env(snd(f"{W}/kit/*({k})*"), 30 if k == "kick" else 200); o = [abs(1000 * e.hit(at(q), .06)[2]) for q, x, _ in n if x == p]
        r[k + "_ms"] = round(np.percentile(o, 90)) if o else None
    t = np.array([h["onset"] for h in raw["dt_stem"] if h["pitch"] in (36, 38, 40)]); t = t[(t > b[0]) & (t < b[-1])]
    q = np.array(sorted({x for x, p, _ in n if p in (36, 38)})); g = at(q) if len(q) else np.array([0.])
    r["missed_time"] = round(float(np.mean([abs(g - x).min() > .035 for x in t])), 3) if len(t) else None   # kick/snare heard, nothing written within 35 ms
    s = collections.Counter(); starts = np.array(d["bars"])
    for x, p, _ in n:
        if p == 38: beat = x // 12; s[beat - starts[starts <= beat][-1] + 1 + x % 12 / 12] += 1
    r["backbeat"] = round((s[2] + s[4] + 0 * s[3]) / max(1, s[1] + s[2] + s[3] + s[4]), 2); r["on3"] = round(s[3] / max(1, s[1] + s[2] + s[3] + s[4]), 2)
    r["drums"] = {m: sum(x == p for _, x, _ in n) for p, m in ((36,"K"),(38,"S"),(42,"hat"),(46,"open"),(49,"crash"),(51,"ride"),(43,"T3"),(47,"T2"),(50,"T1"))}
    return d, r
if __name__ == "__main__":
    for W in [a for a in sys.argv[1:] if a[0] != "-"]:
        d, r = check(W); print(os.path.basename(W), r)
        if "--bars" in sys.argv:
            D = {(q, p) for q, p, _ in d["notes"]}
            from rec2yarg import GRIDS
            for i, (a, z) in enumerate(zip(d["bars"], d["bars"][1:])):
                row = []
                for p, c in ((36,"k"),(38,"s"),(42,"h"),(46,"o"),(49,"c"),(51,"r")):
                    row.append("|".join("".join(c if (x*12+f, p) in D else "." for f in ((0,3,6,9) if not any((x*12+f, y) in D for f in (2,4,8,10) for y in (36,38,42,46,47,43,50,49,51)) else (0,2,4,6,8,10))) for x in range(a, z)))
                print(f"{i+1:3d} {d['beats'][a]:6.1f}", "  ".join(row))
