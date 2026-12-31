"""Score charts made from recordings against the tab version of the same song, bar by bar (bars are lined up by kick and snare).
tabcheck.py [folder with <work name>.pkl]   Tabs have mistakes too: use it to compare two versions of the converter."""
import sys, os, re, glob, pickle, collections, numpy as np, mido
KEY = lambda s: re.sub(r"[^a-z0-9]", "", s.lower().replace("(from recording)", ""))
def tab(p):
    m = mido.MidiFile(p); h = collections.defaultdict(set); bars = []; T = 0; sig = [(0, 4 * m.ticks_per_beat)]
    for x in m.tracks[0]:
        T += x.time
        if x.type == "time_signature": sig.append((T, 4 * m.ticks_per_beat * x.numerator // x.denominator))
    t = [t for t in m.tracks if t.name == "PART ELITE_DRUMS"][0]; T = 0; ev = []
    for x in t:
        T += x.time
        if x.type == "note_on" and x.velocity and 74 <= x.note <= 82: ev.append((T, x.note))
    s = 0
    while s <= T: bars.append(s); s += [l for a, l in sig if a <= s][-1]
    for q, p in ev:
        i = np.searchsorted(bars, q, side="right") - 1; h[i].add((round((q - bars[i]) / m.ticks_per_beat * 4), p))
    N = {74: "K", 75: "S", 76: "cym", 77: "cym", 81: "cym", 82: "cym", 78: "tom", 79: "tom", 80: "tom"}
    return [{(q, N[p]) for q, p in h[i]} for i in range(len(bars))], [{(q, p) for q, p in h[i] if p in (78, 79, 80)} for i in range(len(bars))]
def mine(d):
    N = {36: "K", 38: "S", 42: "cym", 46: "cym", 49: "cym", 51: "cym", 43: "tom", 47: "tom", 50: "tom"}; b = d["bars"]; h = [set() for _ in b]
    for q, p, _ in d["notes"]:
        i = np.searchsorted(b, q // 12, side="right") - 1; h[i].add((round((q - b[i] * 12) / 3), N[p]))
    return h
def score(M, R):
    ks = lambda s: {x for x in s if x[1] in "KS"}; sim = lambda a, b: (2 * len(a & b) + .5) / (len(a) + len(b) + 1)
    A, B = [ks(x) for x in M], [ks(x) for x in R]; n, m = len(A), len(B); D = np.zeros((n + 1, m + 1)); P = np.zeros((n + 1, m + 1), int)
    for i in range(n):
        for j in range(m):
            c = (D[i, j] + sim(A[i], B[j]) - .3, D[i, j + 1] - .1, D[i + 1, j] - .1); P[i + 1, j + 1] = int(np.argmax(c)); D[i + 1, j + 1] = max(c)
    i, j = n, m; r = collections.defaultdict(lambda: [0, 0, 0]); good = 0
    while i and j:
        k = P[i, j]
        if k == 0:
            i -= 1; j -= 1
            if sim(A[i], B[j]) > .6:
                good += 1
                for w in ("K", "S", "cym", "tom"):
                    a = {x for x in M[i] if x[1] == w}; b = {x for x in R[j] if x[1] == w}; r[w][0] += len(a & b); r[w][1] += len(a - b); r[w][2] += len(b - a)
        elif k == 1: i -= 1
        else: j -= 1
    return good, n, r
if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else None; ini = lambda d: open(d + "/song.ini", encoding="utf-8-sig").read()
    tabs = {KEY(os.path.basename(d)): d for d in glob.glob(os.environ.get("TABS", "../YARG Songs") + "/*") if os.path.exists(d + "/song.ini") and "charter = rec2yarg" not in ini(d)}
    tot = collections.defaultdict(lambda: np.zeros(3, int))
    for k, d in sorted(tabs.items()):
        W = next((f for f in glob.glob(f"{src}/*.pkl" if src else "work/*/notes.pkl") if KEY(os.path.basename(f)[:-4] if src else f.split("/")[1]) == k), None)
        if not W: continue
        x = pickle.load(open(W, "rb"))
        if not isinstance(x, dict): continue
        good, n, r = score(mine(x), tab(d + "/notes.mid")[0])
        if good < .4 * n: print(k[:34].ljust(35), f"{good}/{n} bars line up: skipped"); continue
        for w in r: tot[w] += r[w]
        print(k[:34].ljust(35), f"{good}/{n}", " ".join(f"{w} {r[w][0]}+{r[w][1]}-{r[w][2]}" for w in ("K", "S", "cym", "tom")))
    print("TOTAL (right + extra - missing)", " ".join(f"{w} {v[0]}+{v[1]}-{v[2]}" for w, v in tot.items()))
