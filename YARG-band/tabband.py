"""Score guitar, bass, keys and vocals against a Guitar Pro tab of the same song.  tabband.py WORKFOLDER TAB
Bars are lined up by the bass and guitar notes. right = same sixteenth and same note name; time = same sixteenth, any note."""
import libs, sys, numpy as np, band, gp2yarg as g
from collections import defaultdict
WHO = dict(bass=("bass", "basa"), guitar=("guitar",), keys=("key", "organ"), vocals=("vocal", "voice"))
def tab(path, LOW_D="--low-d" in sys.argv):
    sc = g.load_gp345(path); st = [0]
    for a, b in zip(sc.timesigs, sc.timesigs[1:] + [(sc.end_tick, 0, 0)]):
        while st[-1] < b[0]: st.append(st[-1] + 1920 * a[1] // a[2])
    R = {w: [defaultdict(set) for _ in st] for w in WHO}
    for t in sc.tracks:
        for w, names in WHO.items():
            if not t.is_drum and any(x in t.name.lower() for x in names):
                for n in t.notes:
                    i = np.searchsorted(st, n.tick, side="right") - 1; R[w][i][round((n.tick - st[i]) / 120)].add((n.pitch - 2 * (w == "bass" and LOW_D and n.pitch < 33)) % 12)
    return R
# --low-d: the tab's bass is tuned to a low D (as the guitars play), but the file says E
def mine(W):
    d, beats, P, voc = band.build(W); b = np.array(d["bars"]); M = {w: [defaultdict(set) for _ in b] for w in WHO}
    def put(w, q, ps):
        i = np.searchsorted(b * 12, q, side="right") - 1
        if i >= 0: M[w][i][round((q - b[i] * 12) / 3)] |= {int(round(p)) % 12 for p in ps}
    for w in P: [put(w, e.pos, e.pitches) for e in P[w]]
    for ph in voc: [put("vocals", round(np.interp(s, beats, np.arange(len(beats))) * 4) * 3, [p]) for s, e, p, t in ph if p is not None and t != "+"]
    return M
def align(M, R):
    f = lambda X: [{(q, p) for w in ("bass", "guitar") for q in X[w][i] for p in X[w][i][q]} for i in range(len(X["bass"]))]
    A, B = f(M), f(R); n, m = len(A), len(B); D = np.zeros((n + 1, m + 1)); P = np.zeros((n + 1, m + 1), int)
    for i in range(n):
        for j in range(m):
            c = (D[i, j] + 2 * len(A[i] & B[j]) / (len(A[i]) + len(B[j]) + 1) - .15, D[i, j + 1] - .05, D[i + 1, j] - .05); P[i + 1, j + 1] = np.argmax(c); D[i + 1, j + 1] = max(c)
    out = []; i, j = n, m
    while i and j:
        k = P[i, j]
        if k == 0: i -= 1; j -= 1; out.append((i, j))
        elif k == 1: i -= 1
        else: j -= 1
    return out[::-1]
def score(M, R, pairs):
    for w in WHO:
        mn = tn = hit = near = 0; tabt = same = 0
        for i, j in pairs:
            a, b = M[w][i], R[w][j]
            if not b and w != "keys": continue
            mn += len(a); tn += len(b); same += len(a.keys() & b.keys()); hit += sum(bool(a[q] & b[q]) for q in a.keys() & b.keys())
        print(f"{w:7} mine {mn:4} tab {tn:4} | same time {same:4} same note {hit:4} | share of mine right {hit / max(1, mn):.0%}  share of tab found {hit / max(1, tn):.0%}")
if __name__ == "__main__":
    M, R = mine(sys.argv[1]), tab(sys.argv[2]); pairs = align(M, R); print(len(pairs), "bars lined up of", len(M["bass"]), "/", len(R["bass"])); print(pairs[::12]); score(M, R, pairs)
