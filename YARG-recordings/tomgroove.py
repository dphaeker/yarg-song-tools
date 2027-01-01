"""Toms played like a hi-hat: steady eighths, mostly on the floor tom.

Judged one hit at a time, many of them get lost (above all under the snare), one drum gets two names, and its stick is heard as
a hi-hat. Here a whole passage is judged at once, and the separated tom track has a say: how much new sound there is in it at a
moment, compared with the sure toms of the song. Only passages where the converter already found a good part of the toms are
touched: between kicks and a bass that leaks into the tom track, a passage made of nothing but leaks looks much the same.
"""
import collections
import numpy as np, scipy.signal as ss

TOM = (50, 47, 43)
MIDDLE, WIDTH = -10.0, 3.0      # dB below the sure toms where the tom track alone is undecided, and how fast that changes
LOW = -20                       # dB: where no kick is in the way, the tone of the drum itself must be there too
QUIET = -60
LEAK = -30                      # dB: a snare this much louder than what the tom track has is a leak, not a tom
NEED, SEED, LEAST = .5, .3, 3   # share of the eighths with toms in a bar; what must be there without the tom track; bars in a row
HAD, OFF = .40, .17             # share of the eighths without a snare already written; most toms allowed between the eighths
HATS = (4, -5)                  # more hi-hats a bar than this, as loud as the song's others: the other hand is on the hi-hat
FLOOR = .15                     # how little is enough where the place in the bar mostly has a tom
RATE, FULL = .3, .75            # a place in the bar that mostly has a tom


def new_sound(x, sr, T, bands):
    """dB of what is new in the 50 ms from each moment on, per band"""
    hop = sr // 200; out = []
    for lo, hi in bands:
        y = ss.sosfilt(ss.butter(3, [lo, hi], "bp", fs=sr, output="sos"), x); n = len(y) // hop; e = (y[:n * hop].reshape(n, hop) ** 2).mean(1)
        i = np.clip(np.round(np.asarray(T) * sr / hop).astype(int), 10, n - 12)
        out.append(10 * np.log10(np.maximum(np.mean([e[i + k] for k in range(10)], 0) - np.median([e[i - k] for k in range(3, 9)], 0), 1e-10)))
    return np.array(out).T


def listen(load, sr, T):
    low = ((150, 400), (400, 1200), (60, 150)); return dict(toms=new_sound(load("toms"), sr, T, low), snare=new_sound(load("snare"), sr, T, low), hh=new_sound(load("hh"), sr, T, ((4000, 14000),))[:, 0])


def heard(L, has, snare, kick):
    """How likely the tom track alone makes a tom, per moment"""
    sure = has & ~snare; sure = sure if sure.sum() > 5 else has
    if sure.sum() < 3: return np.zeros(len(has))
    usual = np.median(L["toms"][sure], 0)
    if usual[0] < QUIET: return np.zeros(len(has))      # not even the sure toms are in the tom track
    d = L["toms"] - usual; z = 1 / (1 + np.exp(-(np.maximum(d[:, 0], d[:, :2].mean(1)) - MIDDLE) / WIDTH))
    z = np.where(kick, z, np.minimum(z, 1 / (1 + np.exp(-(d[:, 2] - LOW) / WIDTH))))
    return np.where(snare & ((L["toms"] - L["snare"])[:, 0] < LEAK), 0, z)


def passages(at, B, sound, sure):
    s, t = np.zeros(len(B)), np.zeros(len(B))
    for j, (a, b) in enumerate(zip(B, B[1:])):
        i = [at[q] for q in range(a, b, 6) if q in at]
        if i: s[j], t[j] = sound[i].mean(), sure[i].mean()
    good = (s >= NEED) & (t >= SEED); run = []
    for j in range(len(B)):
        if j < len(B) - 1 and (good[j] or run and good[j + 1] and s[j] >= .6 * NEED): run.append(j); continue
        if len(run) >= LEAST: yield run
        run = []


def steady(pos, bars, notes, net, L):
    """notes: (moment, pitch, kind); net: the answers of the network in learned.py; bars in beats -> notes, what was done"""
    pos = np.asarray(pos); at = {int(q): i for i, q in enumerate(pos)}; likely = 1 - net[1][:, 0]; H = [dict() for _ in pos]; done = []
    for q, p, k in notes: H[at[int(q)]][p] = k
    has = np.array([any(t in h for t in TOM) for h in H]); snare = np.array([38 in h for h in H]); hat = np.array([42 in h or 46 in h for h in H])
    z = heard(L, has, snare, np.array([36 in h for h in H])); sound = np.maximum(np.maximum(likely, z), has); B = [int(round(b)) * 12 for b in bars]; runs = list(passages(at, B, sound, np.maximum(likely, has)))
    outside = hat.copy()
    for run in runs: outside[(pos >= B[run[0]]) & (pos < B[run[-1] + 1])] = False
    usual = np.median(L["hh"][outside]) if outside.sum() > 20 else None
    for run in runs:
        cell = collections.defaultdict(list)
        for j in run:
            for q in range(B[j], B[j + 1], 3):
                if q in at: cell[q - B[j]].append(at[q])
        every = np.array([i for c in cell.values() for i in c]); eighth = np.array([i for k in cell if k % 6 == 0 for i in cell[k]]); free = eighth[~snare[eighth]]
        whole = has[(pos >= B[run[0]]) & (pos < B[run[-1] + 1])].sum()                     # triplets count too
        if not len(free) or has[free].mean() < HAD or whole * (1 - OFF) > has[eighth].sum(): continue
        hats = every[hat[every]]
        if usual is not None and len(hats) > HATS[0] * len(run) and np.median(L["hh"][hats]) - usual > HATS[1]: continue
        even = sound[free].mean(); add = []
        for k in cell:
            if k % 6: continue
            rate = {s: np.mean(sound[c]) if (c := [i for i in cell[k] if snare[i] == s]) else 0 for s in (False, True)}
            for i in cell[k]:
                if 49 in H[i] and snare[i]: continue                                  # both hands are taken, and the crash is the sure one
                if not has[i] and (sound[i] > .5 and rate[snare[i]] >= RATE or sound[i] > FLOOR and rate[snare[i]] >= FULL and even > .55): add.append(i)
        if add and np.mean(z[add] > .5) < .6: add = [i for i in add if z[i] > .5]      # the tom track doesn't bear them out
        # the name of the drum: what each place in the bar mostly has, where no snare is in the way
        lane = {k: collections.Counter({t: sum(t in H[i] for i in c if not snare[i]) for t in TOM}) for k, c in cell.items()}; total = sum((c for k, c in lane.items() if k % 6 == 0), collections.Counter())
        if not total: continue
        main = max(total, key=total.get); share = total[main] / sum(total.values()); moved = gone = 0
        for k, c in cell.items():
            n = lane[k]; best = max(n, key=n.get); own = best if n[best] >= max(.5 * len(c), .6 * sum(n.values())) and share < .7 else main
            for i in c:
                old = [t for t in TOM if t in H[i]]
                if i in add: H[i][own] = "n"
                elif len(old) == 1 and k % 6 == 0 and old[0] != own and (snare[i] and share >= .7 or share >= .8 and n[old[0]] <= .25 * sum(n.values()) and net[1][i, 1 + TOM.index(old[0])] < .8):
                    H[i][own] = H[i].pop(old[0]); moved += 1
                tom = any(t in H[i] for t in TOM)
                for p in (42, 46, 51):
                    if p in H[i] and (tom or even > .7 and k % 6 == 0): del H[i][p]; gone += 1
        done.append(dict(bars=(run[0] + 1, run[-1] + 1), added=len(add), clear=int(sum(z[i] > .5 for i in add)), moved=moved, cymbals=gone, drum=main, share=round(share, 2)))
    return sorted((int(pos[i]), p, k) for i, h in enumerate(H) for p, k in h.items()), done
