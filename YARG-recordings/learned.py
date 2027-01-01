"""The learned part of the converter: which cymbal and which tom each hit is.

The rules in rec2yarg.py find the beats, the kicks and the snares. Here two models that were trained on songs with a
correct drum part look at the same moments: a set of decision trees that gets measured values, and a small network that gets
the sound around each hit and reads the whole song in order. Their answers are mixed with those of the rules.
Without a trained model (model.nosync/) or with RULES_ONLY=1 in the environment, the converter uses only the rules.
"""
import os, pickle
import numpy as np, soundfile as sf, scipy.signal as ss
import tomgroove

HERE = os.path.dirname(os.path.abspath(__file__)); MODEL = os.path.join(HERE, "model.nosync")
EDGE = np.array([200, 400, 800, 1600, 2600, 3800, 5200, 7000, 9000, 11500, 15000])
CYM = {42: 1, 46: 2, 49: 3, 51: 4}; PITCH = {v: k for k, v in CYM.items()}      # closed, open, crash, ride; 0 = none
TOM = {50: 1, 47: 2, 43: 3}; TOMS = {v: k for k, v in TOM.items()}
NET, RULE, AROUND = .3, .5, 48        # weight of the network against the trees; how much the rules' choice for the beats around counts
TOM_RULE = .25                        # a tom that the rules found needs this much less from the network
SURE = .1                             # kicks and snares: only overrule the rules when the network is this sure
HOP, PRE, POST = 441, 6, 22           # sound picture: 60 ms before to 220 ms after a moment


def there():
    return os.path.exists(MODEL + "/trees.pkl") and os.path.exists(MODEL + "/net.pt") and not os.environ.get("RULES_ONLY")


def bands(x, sr):
    n, h = 1024, 220; f, t, S = ss.stft(x.astype(np.float32), sr, nperseg=n, noverlap=n - h, padded=False)
    P = np.abs(S) ** 2; c = np.searchsorted(f, EDGE); return np.stack([P[a:b].sum(0) for a, b in zip(c, c[1:])], 1), sr / h


def measure(v, raw, notes, load):
    """v: the variables of rec2yarg.transcribe. One row of measured values per moment."""
    T, pos = v["T"], np.asarray(v["pos"]); n = len(T); X = {}
    x = load("drums"); sr = 44100; c = sum(load(s) for s in ("hh", "ride", "crash"))
    for nm, y in (("dr", x), ("cy", c)):
        B, fps = bands(y, sr); cs = np.vstack([np.zeros((1, B.shape[1])), np.cumsum(B, 0)])
        for q, (a, b) in dict(pre=(-.045, -.015), att=(0, .03), mid=(.03, .09), late=(.1, .18)).items():
            i = np.clip(((T + a) * fps).round().astype(int), 0, len(B) - 1); j = np.clip(np.maximum(((T + b) * fps).round().astype(int), i + 1), 1, len(B))
            L = 10 * np.log10((cs[j] - cs[i]) / (j - i)[:, None] + 1e-9)
            for k in range(L.shape[1]): X[f"{nm}_{q}{k}"] = L[:, k]
    for s, E in v["kit"].items():
        X["pk_" + s] = 20 * np.log10(v["F"][s][:, 0] + 1e-5); X["rise_" + s] = np.log(np.maximum(v["F"][s][:, 1], 1e-3))
        X["dec_" + s] = np.array([E.db(t, .1, .18) for t in T]) - X["pk_" + s]
    act = np.asarray(raw["adtof"]); act = act[0] if act.ndim == 3 else act
    for k in range(act.shape[1]):
        q = np.clip(((T + v["late"]) * 100).round().astype(int), 3, len(act) - 4); X[f"ad{k}"] = np.max([act[q + e, k] for e in range(-3, 4)], 0)
    ix = np.interp(np.array([h["onset"] - v["shift"] for h in raw["dt_stem"]]), T, np.arange(n), left=-9, right=-9)
    for nm, P in dict(k=(35, 36), s=(37, 38, 40), t=(41, 43, 45, 47, 48, 50), hc=(42,), hp=(44,), ho=(46,), cr=(49, 57), rd=(51, 59), bell=(53,), sp=(55, 52)).items():
        z = np.zeros(n)
        for i, h in zip(ix, raw["dt_stem"]):
            if i >= 0 and h["pitch"] in P: z[int(round(i))] = max(z[int(round(i))], h["velocity"])
        X["dt_" + nm] = z
    for nm in ("fall", "new", "hat", "wash", "ring"): X[nm] = np.asarray(v[nm], float)
    names = sorted(X); M = np.nan_to_num(np.stack([X[k] for k in names], 1).astype(np.float32), nan=0, posinf=60, neginf=-120)
    return dict(names=names, X=M, pos=pos, T=T, notes=notes, mode=np.asarray(v["mode"]))


def rules(f):
    at = {int(q): i for i, q in enumerate(f["pos"])}; o = np.zeros(len(at), int)
    for q, p, _ in f["notes"]:
        if p in CYM: o[at[int(q)]] = CYM[p]
    return o


def compared(f):
    """How each value compares with the rest of the song"""
    X, I = f["X"], {k: j for j, k in enumerate(f["names"])}; hits = X[:, I["ad4"]] + X[:, I["ad3"]] > .15
    hits = hits if hits.sum() > 30 else np.ones(len(X), bool); return (X - np.median(X[hits], 0)) / (X[hits].std(0) + 1e-3)


def wide(f):
    """For the trees: also the same moments up to a bar earlier and later, and what goes on around"""
    X, names, pos = f["X"], f["names"], np.asarray(f["pos"]); at = {int(q): i for i, q in enumerate(pos)}; I = {k: j for j, k in enumerate(names)}; Q = pos.tolist()
    key = [I[k] for k in names if k[:2] in ("ad", "dt") or k in ("pk_hh", "pk_crash", "pk_ride", "dec_hh", "dec_crash", "dec_ride", "fall", "hat", "wash", "ring", "new", "cy_att2", "cy_att5", "cy_att8", "cy_late3", "cy_late6", "cy_late9")]
    out = [X, compared(f)[:, [I[k] for k in names if k[:2] in ("dr", "cy", "pk")]]]; pad = np.full(len(key), np.nan, np.float32)
    for lag in (-48, -24, -12, -6, -3, 3, 6, 12, 24, 48): out.append(np.stack([X[at[q + lag], key] if q + lag in at else pad for q in Q]))
    for w in (4, 16):
        for step in (12, 6): out.append(np.stack([np.nanmean([X[at[q + j * step], key] for j in range(-w, w + 1) if q + j * step in at] or [pad], 0) for q in Q]))
    one = np.eye(5, dtype=np.float32)[rules(f)]; out.append(one); J = np.arange(len(pos))
    for lag in (-12, -6, 6, 12): out.append(np.stack([one[at[q + lag]] if q + lag in at else np.zeros(5, np.float32) for q in Q]))
    cs = np.vstack([np.zeros((1, 5)), np.cumsum(one, 0)])
    for w in (16, 64): lo, hi = np.maximum(J - w, 0), np.minimum(J + w + 1, len(pos)); out.append(((cs[hi] - cs[lo]) / (hi - lo)[:, None]).astype(np.float32))
    out.append(np.stack([pos % 12, pos % 24, pos % 48, f["mode"][np.minimum(pos // 12, len(f["mode"]) - 1)]], 1)); return np.concatenate(out, 1).astype(np.float32)


def in_order(f):
    """For the network"""
    pos = np.asarray(f["pos"]); md = f["mode"][np.minimum(pos // 12, len(f["mode"]) - 1)]
    P = np.stack([np.sin(2 * np.pi * pos / k) for k in (12, 24, 48)] + [np.cos(2 * np.pi * pos / k) for k in (12, 24, 48)] + [md == 0, md == 1, md == 2], 1)
    return np.concatenate([f["X"], np.clip(compared(f), -6, 6), np.eye(5)[rules(f)], P], 1).astype(np.float32)


def pictures(T, load):
    """The sound around each moment: the drums and the separated cymbals and toms"""
    import librosa
    mel = librosa.filters.mel(sr=44100, n_fft=1024, n_mels=56, fmin=40, fmax=17000); out = []
    for y in (load("drums"), load("hh"), load("ride") + load("crash"), load("toms")):
        S = np.abs(ss.stft(y, 44100, nperseg=1024, noverlap=1024 - HOP, padded=False)[2]) ** 2; out.append(10 * np.log10(mel @ S + 1e-10).T.astype(np.float32))
    n = min(map(len, out)); A = np.stack([o[:n] for o in out], 1); c = np.round(np.asarray(T) * 44100 / HOP).astype(int)
    P = A[np.clip(c[:, None] + np.arange(-PRE, POST), 0, n - 1)].transpose(0, 2, 3, 1); return np.clip((P - np.percentile(A[:, 0].max(1), 95)) / 20 + 2, -2, 4).astype(np.float16)


def network(d, c=128):
    import torch.nn as nn
    class Net(nn.Module):
        def __init__(s):
            super().__init__(); k = lambda a, b: nn.Sequential(nn.Conv2d(a, b, 3, padding=1), nn.BatchNorm2d(b), nn.GELU(), nn.MaxPool2d(2))
            s.p = nn.Sequential(k(4, 24), k(24, 48), k(48, 80), nn.Flatten(), nn.Dropout(.3), nn.Linear(80 * 7 * 3, c)); s.i = nn.Sequential(nn.Dropout(.2), nn.Conv1d(d, c, 1))
            s.b = nn.ModuleList([nn.Sequential(nn.BatchNorm1d(c), nn.GELU(), nn.Conv1d(c, c, 5, padding=2 * q, dilation=q), nn.BatchNorm1d(c), nn.GELU(), nn.Dropout(.3), nn.Conv1d(c, c, 1)) for q in (1, 2, 4, 8, 16)])
            s.o = nn.Conv1d(c, 5 + 4 + 2 + 3, 1)
        def forward(s, x, m):
            B, L = m.shape[:2]; h = s.i(x) + s.p(m.reshape(B * L, *m.shape[2:])).reshape(B, L, -1).transpose(1, 2)
            for b in s.b: h = h + b(h)
            return s.o(h)
    return Net()


def ask(f, mel):
    """How likely each answer is: cymbal by the trees; cymbal, tom, kick and snare by the network"""
    import joblib, torch
    X = wide(f); trees = np.zeros((len(X), 5))
    for m, x in zip(joblib.load(MODEL + "/trees.pkl"), (np.nan_to_num(X), X)): trees[:, m.classes_] += m.predict_proba(x) / 2
    x = in_order(f); got = []
    for M in torch.load(MODEL + "/net.pt", map_location="cpu", weights_only=False):
        net = network(x.shape[1]); net.load_state_dict(M["net"]); net.eval()
        with torch.no_grad(): z = net(torch.tensor(((x - M["mean"]) / M["spread"]).T[None], dtype=torch.float32), torch.tensor(mel.astype(np.float32))[None])[0]
        got.append([torch.softmax(z[a:b], 0).T.numpy() for a, b in ((0, 5), (5, 9), (9, 11), (11, 14))])
    return trees, [sum(g[j] for g in got) / len(got) for j in range(4)]


def decide(f, trees, net, stats):
    """Mix the answers and write the notes, never more than two hands at once. Notes: (moment, pitch, kind)"""
    pos = np.asarray(f["pos"]); at = {int(q): i for i, q in enumerate(pos)}; was = rules(f); had = [dict() for _ in pos]
    for q, p, k in f["notes"]: had[at[int(q)]][p] = k
    p = trees ** (1 - NET) * net[0] ** NET + 1e-9; p /= p.sum(1, keepdims=True)
    # A single hit is often unclear: what the rules heard in the four beats before and after counts too
    one = np.eye(5)[was][:, 1:] + 1e-3; cs = np.vstack([np.zeros((1, 4)), np.cumsum(one, 0)])
    r = cs[np.searchsorted(pos, pos + AROUND, side="right")] - cs[np.searchsorted(pos, pos - AROUND)] + .2
    p[:, 1:] *= (r / r.sum(1, keepdims=True) + .05) ** RULE; p /= p.sum(1, keepdims=True)
    cym = np.where(p[:, 1:].sum(1) > p[:, 0], p[:, 1:].argmax(1) + 1, 0)
    tom = np.array([any(t in h for t in TOM) for h in had]); tom = np.where(1 - net[1][:, 0] + TOM_RULE * (tom - .5) > .5, net[1][:, 1:].argmax(1) + 1, 0)
    notes = []; n = dict(cymbals=0, toms=0, kicks=0, snares=0)
    for i, h in enumerate(had):
        new = {}
        for name, pitch, q in (("kicks", 36, net[2]), ("snares", 38, net[3])):
            on = 1 - q[i, 0]; keep = on > 1 - SURE or pitch in h and on > SURE
            if keep: new[pitch] = h.get(pitch, "n")
            n[name] += int(keep != (pitch in h))
        old = [t for t in h if t in TOM]
        if tom[i]:
            for t in old if len(old) == 2 and 38 not in new else [TOMS[tom[i]]]: new[t] = "n"
        n["toms"] += sorted(old) != sorted(t for t in new if t in TOM)
        if cym[i] and sum(t in new for t in (38, *TOM)) < 2: new[PITCH[cym[i]]] = "n"
        n["cymbals"] += int(was[i] != next((CYM[t] for t in new if t in CYM), 0))
        notes += [(int(pos[i]), t, k) for t, k in new.items()]
    stats["learned"] = n; return sorted(notes)


def better(W, raw, v, notes, stats, snd):
    kept = {}
    def load(s):
        if s not in kept: kept[s] = sf.read(snd(W + "/drums.wav") if s == "drums" else snd(f"{W}/kit/*({s})*"), dtype="float32")[0].mean(1)
        return kept[s]
    f = measure(v, raw, notes, load); trees, net = ask(f, pictures(f["T"], load)); notes = decide(f, trees, net, stats)
    notes, stats["tom_grooves"] = tomgroove.steady(f["pos"], v["bars"], notes, net, tomgroove.listen(load, 44100, f["T"])); return notes
