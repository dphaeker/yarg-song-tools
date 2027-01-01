"""Checks the grader with made-up drummers whose mistakes are known, and every made song folder (silence and click where they should be)."""
import sys, glob, os, numpy as np
from common import *; import grade
def play(song, drift, lag=.03, noise=.009, loudpush=0., seed=1, miss=.03):
    """drift: % too fast while alone; snaps back within two beats after"""
    rng = np.random.default_rng(seed); sp = song.info["spans"]; H = []
    for t, d in song.notes:
        off = lag; i = next((i for i, s in enumerate(sp) if s["start"] - 1e-3 <= t <= s["end"] + 1e-3), None); s = sp[i] if i is not None else None   # the landing itself is still off
        if s and s["kind"] == "alone":
            while i and sp[i - 1]["kind"] == "alone": i -= 1
            off -= drift / 100 * (t - sp[i]["start"])
        if s and s["loud"] == "loud": off -= loudpush
        if rng.random() > miss: H.append((t + off + rng.normal(0, noise), {"tom": "tom2"}.get(d, d), .7))
    return sorted(H)
if __name__ == "__main__":
    bad = 0
    for f in sorted(glob.glob(glob.escape(sys.argv[1]) + "/Time Course*/")):
        s = grade.Song(f); n = os.path.basename(f[:-1]); res = []
        for true in (0, 1.5, -1.5, 4):
            r = grade.judge(s, play(s, true, loudpush=.02 if not any(x["kind"] == "alone" for x in s.info["spans"]) else 0)); res.append(f"{r.get('pct', 0):+.2f}{r['grade']}")
            if r["alone"] and abs(r["pct"] - true) > .35: bad += 1; res[-1] += "(!)"
        print(n[:70].ljust(72), "true 0, 1.5, -1.5, 4 % ->", " ".join(res), "| alone", r["alone"], "matched", f"{r['hit']}/{r['notes']}", "" if r["alone"] else grade.sentence(r))
        quiet = []
        for st in ("song", "bass", "drums", "keys"):                       # what sounds in the gaps
            if not os.path.exists(f"{f}{st}.opus"): continue
            x = decode(f"{f}{st}.opus")
            for q in s.info["spans"]:
                if q["kind"] == "alone": quiet.append(float(abs(x[int((q["start"] + .02) * SR):int((q["end"] - .03) * SR)]).max()))
        if quiet and max(quiet) > .02: bad += 1; print("   sound in a gap:", round(max(quiet), 3))
    print("wrong:", bad)
