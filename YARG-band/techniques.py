"""How notes are connected, heard from the separated guitar or bass track: bends, slides, hammer-ons and pull-offs.
Works on a fine pitch map (how strongly every fifth of a semitone sounds, every 10 ms) and on how sharply each note is picked."""
import libs, numpy as np, soundfile as sf
SR, HOP, LO, HI, FINE = 22050, 220, 26, 92, 5                  # FINE steps per semitone
FPS = SR / HOP

def load(path):
    import soxr
    x, r = sf.read(path, dtype="float32"); return soxr.resample(x.mean(1) if x.ndim > 1 else x, r, SR).astype(np.float32)

def pitch_map(x, win):
    """-> (frames, pitches): sum of a tone's first harmonics, each measured against its surroundings"""
    from scipy.ndimage import uniform_filter1d
    n = 8192; w = np.hanning(win).astype(np.float32); T = len(x) // HOP; X = np.pad(x, (win // 2, win)); grid = 440 * 2 ** ((np.arange(LO * FINE, HI * FINE + 1) / FINE - 69) / 12); out = np.zeros((T, len(grid)), np.float32); flux = np.zeros(T); before = None
    for a in range(0, T, 512):
        F = np.stack([X[i * HOP:i * HOP + win] for i in range(a, min(T, a + 512))]) * w; M = np.abs(np.fft.rfft(F, n)).astype(np.float32); L = np.log1p(M * 50)
        hi = L[:, int(1500 * n / SR):int(9000 * n / SR)]; prev = np.vstack([np.repeat(hi[:1], 3, 0) if before is None else before, hi])[:len(hi)]
        flux[a:a + len(F)] = np.maximum(0, hi - prev).mean(1); before = np.vstack([prev[:3], hi])[-3:]
        Z = L - uniform_filter1d(L, 61, axis=1); f = np.arange(Z.shape[1])
        for h in range(1, 9):
            b = grid * h * n / SR; ok = b < Z.shape[1] - 2; i = b[ok].astype(int); u = (b[ok] - i).astype(np.float32); out[a:a + len(F), ok] += ((1 - u) * Z[:, i] + u * Z[:, i + 1]) / h ** .5
    return out, flux

def ridge(S, a, b, p, reach=3.2, smooth=.35):
    """The strongest smoothly moving pitch between frames a and b, near pitch p -> pitches, mean strength"""
    c = int(round((p - LO) * FINE)); r = int(reach * FINE); lo = max(0, c - r); Y = S[max(0, a):b, lo:c + r + 1]; m, k = Y.shape
    if m < 2 or k < 3: return None, 0
    D = Y[0].copy(); back = np.zeros((m, k), int); step = 3; pad = 9e9
    for i in range(1, m):
        C = np.stack([np.concatenate((np.full(max(0, s), -pad), D[max(0, -s):k - max(0, s)], np.full(max(0, -s), -pad))) - smooth * abs(s) for s in range(-step, step + 1)])
        j = C.argmax(0); D = C[j, np.arange(k)] + Y[i]; back[i] = np.arange(k) - (j - step)
    q = [int(D.argmax())]
    for i in range(m - 1, 0, -1): q.append(int(back[i][q[-1]]))
    q = np.array(q[::-1]); return LO + (lo + q) / FINE, float(Y[np.arange(m), q].mean())

def level(S, a, b, p):
    """How strongly pitch p sounds between frames a and b"""
    c = int(round((p - LO) * FINE)); return float(S[max(0, a):max(a + 1, b), max(0, c - 1):c + 2].max(1).mean()) if 0 < c < S.shape[1] - 1 else 0.0

def glides(S, on, off, p, up=3.3, down=3.3, least=.7):
    """Smooth changes of pitch from a note's start: -> (from, to, start frame, end frame, clearness) or None.
    A glide passes through the pitches between; a new note jumps over them."""
    a, b = int(on * FPS), int(off * FPS); b = min(b, a + 90)
    if b - a < 9: return None
    q, _ = ridge(S, a + 2, b, p, reach=max(up, down)); best = None
    if q is None: return None                                   # the recording ends here
    n = len(q)
    for i in range(0, min(n - 6, 45)):                          # held here, for at least 3 frames ...
        s = np.median(q[i:i + 3])
        if np.ptp(q[i:i + 3]) > .45: continue
        for j in range(i + 5, min(n - 2, i + 34)):              # ... and there, at most a third of a second later
            e = np.median(q[j:j + 3]); d = e - s
            if abs(d) < least or np.ptp(q[j:j + 3]) > .45: continue
            m = q[i + 2:j + 1]; mid = ((m - s) / d > .2) & ((m - s) / d < .8); steps = np.diff(m) * np.sign(d)
            if mid.sum() < 2 + (abs(d) > 1.3) or steps.min(initial=0) < -.25: continue
            c = min(level(S, a + 2 + i, a + 5 + i, s), level(S, a + 2 + j, a + 5 + j, e)); w = np.arange(i + 2, j + 1)[mid]; thru = np.mean([level(S, a + 2 + k, a + 3 + k, q[k]) for k in w])
            clean = c - max(0, level(S, a + 2 + i, a + 5 + i, e) - 1) * .5 - max(0, level(S, a + 2 + j, a + 5 + j, s) - 1) * .5     # both pitches at once: two notes, no glide
            z = min(clean, thru + 1) + .3 * abs(d) - .03 * (j - i)
            if best is None or z > best[0]: best = (z, s, e, a + 2 + i, a + 2 + j)
        if best and i > best[3] - a + 12: break
    return best and (best[1], best[2], best[3], best[4], best[0])

def bend(S, on, end, p):
    """-> (fretted pitch, semitones up) if the note that starts at `on` is bent up"""
    x = glides(S, on, end, p)
    if not x: return None
    s, e, i, j, z = x; d = round(e - s)
    if not 1 <= d <= 3 or abs(e - round(e)) > .45 or z < 3.5 or i - on * FPS > 14 or level(S, j + 2, j + 9, e) < 4.2: return None
    return round(e) - d, d

def pick(flux, on):
    """How sharply the sound starts, against the sound around it"""
    f = int(on * FPS); loc = np.percentile(flux[max(0, f - 300):f + 300], 90) + 1e-9
    return (flux[max(0, f - 4):f + 6].max() - np.median(flux[max(0, f - 12):f + 14])) / loc

def slid(S, a, b, on, least=3):
    """Does pitch a slide to pitch b, reached at `on`? Only if the frets between are really heard, and the first pitch stops.
    least: how long it takes, in hundredths of a second"""
    f = int(on * FPS); q, _ = ridge(S, f - 18, f + 10, (a + b) / 2, reach=abs(b - a) / 2 + .8)
    if q is None or f < 18: return False
    x, y = np.median(q[:6]), np.median(q[-5:])                    # the pitches really played: a whole band can be tuned a little high or low
    if abs(x - a) > .8 or abs(y - b) > .8: return False
    u = (q - x) / (y - x); w = np.flatnonzero((u > .15) & (u < .85)); ends = min(level(S, f - 10, f - 5, a), level(S, f + 4, f + 9, b))
    if len(w) < least or ends < 3.5 or level(S, f + 4, f + 9, a) > 2.5: return False
    return bool(np.mean([level(S, f - 18 + k, f - 17 + k, q[k]) for k in w]) > .6 * ends and np.mean(np.diff(u[max(0, w[0] - 1):w[-1] + 2]) >= -.01) > .8)

def unpicked(rank, gap):
    """How likely a note is played without the picking hand, from its sharpness (0 to 1 within the song) and the time since the
    last note. Fitted on four songs with tabs; tested on songs left out of the fit"""
    return 1 / (1 + np.exp(-(W0 + W1 * rank + W2 * min(gap, 1))))
W0, W1, W2 = 2.42, -3.93, -5.39
