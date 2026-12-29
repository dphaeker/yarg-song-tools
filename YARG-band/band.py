"""Turn what listen.py heard into YARG parts for guitar, bass, keys, pro keys and vocals, next to the drum part that the
drum converter already made.   band.py WORKFOLDER ARTIST TITLE     The song is written as "(full band trial)"."""
import libs, sys, os, re, pickle, subprocess, collections, numpy as np, soundfile as sf, scipy.signal as ss, mido
import rec2yarg as r, gp2yarg as g
Q = g.PPQ
Ev = collections.namedtuple("Ev", "pos end pitches")          # pos/end in twelfths of a beat, pitches low to high

# ---------------------------------------------------------------- notes of guitar, bass, keys
def events(n, beats, min_conf, lowest=0, highest=127, one=False):
    """Heard notes -> chords on the beat grid"""
    keep = (n["conf"] >= min_conf) & (n["pitch"] >= lowest) & (n["pitch"] <= highest) & (n["onset"] > beats[0] - .05) & (n["onset"] < beats[-2])
    on, off, p, c = (n[k][keep] for k in ("onset", "offset", "pitch", "conf"))
    late = r.lateness(beats, on); on = on - late; mode = r.choose_grids(beats, on)
    grid = np.array([b * 12 + f for b in range(len(beats) - 1) for f in r.GRIDS[mode[b]]])
    T = np.interp(grid / 12, np.arange(len(beats)), beats)
    j = np.clip(np.searchsorted(T, on), 1, len(T) - 1); j = np.where(on - T[j - 1] < T[j] - on, j - 1, j)
    end = np.interp(off - late, beats, np.arange(len(beats))) * 12
    slots = collections.defaultdict(dict)
    for i, e, q, k in zip(j, end, p, c):
        s = slots[int(grid[i])]
        if int(q) not in s or s[int(q)][0] < k: s[int(q)] = (float(k), float(e))
    out = []
    for pos in sorted(slots):
        s = slots[pos]; top = max(v[0] for v in s.values())
        s = {q: v for q, v in s.items() if v[0] >= .5 * top}
        if one:                                                # bass: one note, the lowest unless it is much weaker
            q = min(q for q, v in s.items() if v[0] >= .6 * top); s = {q: s[q]}
        else:                                                  # overtones of a lower note that are heard weakly
            s = {q: v for q, v in s.items() if not any(q - l in (12, 19, 24, 28, 31) and v[0] < .7 * s[l][0] for l in s)}
        out.append(Ev(pos, max(v[1] for v in s.values()), tuple(sorted(s))))
    return out

def bass_events(B, n, beats):
    """The pitch follower says which note, the plucks (and the transcriber, and changes of pitch) say when"""
    ev = events(n, beats, .3, 23, 67, one=True); fps = B["fps"]; mode = r.choose_grids(beats, n["onset"])
    heard = {e.pos for e in ev}; pos = np.array([b * 12 + f for b in range(len(beats) - 1) for f in r.GRIDS[mode[b]]]); T = np.interp(pos / 12, np.arange(len(beats)), beats)
    o, midi = B["pluck"], B["midi"]; F = np.array([o[max(0, int((t - .035) * fps)):int((t + .045) * fps) + 1].max(initial=0) for t in T]); ref = np.median([F[i] for i, q in enumerate(pos) if q in heard])
    def pitch(t0, t1):
        a = midi[int(t0 * fps):max(int(t1 * fps), int(t0 * fps) + 4)]; a = a[~np.isnan(a)]; return float(np.median(a)) if len(a) > 3 else None
    out = []; last = None
    for i, q in enumerate(pos):
        t1 = T[i + 1] if i + 1 < len(T) else T[i] + .1; p = pitch(T[i] + .03, min(t1, T[i] + .16) + .01)
        if p is None: last = None; continue
        after = pitch(t1 + .02, t1 + .12); steady = after is not None and abs(after - p) < .6
        hit = q in heard or F[i] > PLUCK * ref or (last is not None and abs(p - last) > .7 and steady) or (last is None and steady)
        if hit: out.append([int(q), int(q), int(round(p))])
        last = p
        if out: out[-1][1] = int(np.interp(t1, beats, np.arange(len(beats))) * 12)
    return [Ev(a, b, (p,)) for a, b, p in out]
PLUCK = .3

def kind(pitches):
    """1, 2 or 3 frets: single note (or octaves), power chord or two notes, full chord"""
    return min(3, len({q % 12 for q in pitches}))

def settle(ev, chords=True):
    """The same strummed chord is heard slightly differently each time. Within a run of similar chords, use what most of them say."""
    out = []; i = 0
    while i < len(ev):
        pc = lambda e: {q % 12 for q in e.pitches}
        j = i + 1; seen = collections.Counter(pc(ev[i]))
        while j < len(ev) and ev[j].pos - ev[j - 1].pos <= 12 and len(ev[j].pitches) > 1 and len(ev[i].pitches) > 1:
            common = {k for k, v in seen.items() if v >= .5 * (j - i)}; a = pc(ev[j])
            if len(a & common) < .6 * min(len(a), len(common) or 1): break
            seen.update(a); j += 1
        run = ev[i:j]
        if j - i > 1:
            pcs = {k for k, v in seen.items() if v >= .5 * (j - i)} or pc(run[0])
            low = collections.Counter(e.pitches[0] for e in run).most_common(1)[0][0]
            whole = tuple(sorted({low} | {min((q for e in run for q in e.pitches if q % 12 == k), key=lambda q: abs(q - low - 6)) for k in pcs}))
            run = [Ev(e.pos, e.end, whole) for e in run]
        out += run; i = j
    return out

def lanes(ev, width=40):
    """Give every note or chord its frets: up in pitch goes up in frets, and the same notes keep the same frets nearby.
    Beam search over all ways to play it."""
    shapes = {1: [(i,) for i in range(5)], 2: [(i, i + 1) for i in range(4)] + [(i, i + 2) for i in range(3)], 3: [(i, i + 1, i + 2) for i in range(3)]}
    beam = [(0.0, (), {})]                                       # cost, frets so far (linked), last frets of each chord
    for i, e in enumerate(ev):
        k = kind(e.pitches); base = np.mean(e.pitches[:2]) if k > 1 else e.pitches[0]; new = []
        for cost, path, seen in beam:
            for sh in shapes[k]:
                c = cost + (.4 if k == 2 and sh[1] - sh[0] == 2 else 0) + .08 * abs(np.mean(sh) - 2)
                if path:
                    prev, pb = path[1], path[2]; near = e.pos - ev[i - 1].pos <= 48
                    d, l = base - pb, np.mean(sh) - np.mean(prev)
                    if near:
                        if abs(d) < .5: c += 3 * abs(l)
                        elif d * l <= 0: c += 2 if l == 0 else 3 + abs(l)
                        else: c += .35 * abs(abs(l) - min(4, 1 + abs(d) / 4))
                old = seen.get(e.pitches)
                if old and e.pos - old[1] < 384 and old[0] != sh: c += 1.6
                new.append((c, path, sh, base, seen))
        new.sort(key=lambda x: x[0]); beam = []
        for c, path, sh, b, seen in new[:width]:
            s = dict(seen); s[e.pitches] = (sh, e.pos); beam.append((c, (path, sh, b), s))
    out, path = [], beam[0][1] if beam else ()
    while path: out.append(path[1]); path = path[0]
    return out[::-1]

def lengths(ev, shortest=9):
    """Ticks each note is held: only clearly held notes get a tail, which stops a little before the next note"""
    out = []
    for i, e in enumerate(ev):
        nxt = ev[i + 1].pos if i + 1 < len(ev) else 1e9; h = min(e.end, nxt - 2) - e.pos
        out.append(int(round(h / 3) * 3 * Q // 12) if h >= shortest else Q // 8)
    return out

def too_fast(ev, beats, rate):
    """Leave out notes between the main ones where a hand couldn't keep up"""
    out = []
    for e in ev:
        t = np.interp(e.pos / 12, np.arange(len(beats)), beats)
        if out and t - last < 1 / rate:
            if e.pos % 6 == 0 and out[-1].pos % 6: out[-1] = e; last = t
            continue
        out.append(e); last = t
    return out

# ---------------------------------------------------------------- vocals
def syllables(word):
    import pyphen
    global _d
    try: _d
    except NameError: _d = pyphen.Pyphen(lang="en_US")
    w = re.sub(r"[^\w'’-]", "", word); return _d.inserted(w, "\0").split("\0") if w else []

def plateaus(midi, least=8):
    """Split a sung stretch (semitones every 10 ms) into steady notes. A new note costs something, so vibrato and slides don't make one"""
    n = len(midi); step = 2; x = midi[::step]; m = len(x); L = max(1, least // step)
    if m < 2 * L: return [(0, n, float(np.median(midi)))]
    P = np.arange(np.floor(x.min()) - 1, np.ceil(x.max()) + 2); C = np.vstack([np.zeros(len(P)), np.cumsum(np.minimum(abs(x[:, None] - P), 2.0), 0)])
    best = np.full(m + 1, 1e9); best[0] = 0; back = [None] * (m + 1)
    for j in range(L, m + 1):
        for i in [0] + list(range(L, j - L + 1)):
            seg = C[j] - C[i]; k = int(seg.argmin()); c = best[i] + seg[k] + 4.0
            if c < best[j]: best[j] = c; back[j] = (i, P[k])
    out, j = [], m
    while j: i, p = back[j]; out.append((i * step, min(n, j * step) if j < m else n, float(p))); j = i
    return out[::-1]

def vocals(W, words, f0):
    """-> phrases [(start s, end s, [(start, end, pitch, text)])]"""
    import listen
    x, sr = sf.read(listen.stem(W, "vocals"), dtype="float32"); x = x.mean(1); h = sr // 100; n = min(len(x) // h, len(f0))
    db = 20 * np.log10(np.sqrt((x[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-6); db = ss.medfilt(db, 5); loud = np.percentile(db, 90)
    f = f0[:n]; sung = (f > 60) & (db > loud - 28); midi = np.where(sung, 69 + 12 * np.log2(np.maximum(f, 1) / 440), np.nan)
    rows = []
    for i, (w, a, b, p) in enumerate(words):
        syl = syllables(w)
        if not syl or p < .1: continue
        nxt = words[i + 1][1] if i + 1 < len(words) else b + 1
        b = min(max(b, a + .12), nxt); i0, i1 = int(a * 100), min(n, int(b * 100))
        while i1 < min(n, int(nxt * 100)) and sung[i1 - 1] and sung[i1]: i1 += 1       # Whisper often ends a held word too early
        idx = np.where(sung[i0:i1])[0] + i0
        if len(idx) < 5:                                                           # spoken or shouted: no pitch
            if i1 - i0 >= 8 and db[i0:i1].max() > loud - 20: rows.append((i0, i1, None, syl[0] if len(syl) == 1 else "".join(syl), i))
            continue
        runs = [q for q in np.split(idx, np.where(np.diff(idx) > 6)[0] + 1) if len(q) >= 5] or [idx]; notes = []
        for q in runs:
            y = np.interp(np.arange(q[0], q[-1] + 1), q, midi[q]); y = ss.medfilt(y, 5) if len(y) > 5 else y
            notes += [(q[0] + s, q[0] + e, p) for s, e, p in plateaus(y)]
        while len(notes) < len(syl):                                                # more syllables than notes: split the longest
            k = max(range(len(notes)), key=lambda k: notes[k][1] - notes[k][0]); s, e, p = notes[k]
            if e - s < 10: syl = syl[:len(notes) - 1] + ["".join(syl[len(notes) - 1:])]; break
            notes[k:k + 1] = [(s, (s + e) // 2, p), ((s + e) // 2, e, p)]
        # the syllables go to the longest gaps or first notes; other notes are slides of the syllable before
        starts = {0} | set(sorted(range(1, len(notes)), key=lambda k: -(notes[k][0] - notes[k - 1][1]) * 100 - (notes[k][1] - notes[k][0]))[:len(syl) - 1]); s_i = 0
        for k, (s, e, p) in enumerate(notes):
            if k in starts: text = syl[s_i] + ("-" if s_i < len(syl) - 1 else ""); s_i += 1
            else: text = "+"
            rows.append((s, e, p, text, i))
    rows.sort(key=lambda z: z[0]); phrases = []
    for z in rows:
        new_word = z[3] != "+" and (not phrases or phrases[-1][-1][4] != z[4])
        gap = z[0] - phrases[-1][-1][1] if phrases else 1e9; long = z[0] - phrases[-1][0][0] if phrases else 0
        if not phrases or (new_word and (gap > 70 or (gap > 25 and long > 350) or long > 700)): phrases.append([])
        phrases[-1].append(z)
    return [[(s / 100, e / 100, p, t) for s, e, p, t, _ in ph] for ph in phrases]

# ---------------------------------------------------------------- writing
def part(name, ev): t = mido.MidiTrack(); t.append(mido.MetaMessage("track_name", name=name, time=0)); g._emit(t, ev); return t
def note(ev, tick, length, n): ev += [(int(tick), 1, mido.Message("note_on", note=int(n), velocity=100)), (int(tick + length), 0, mido.Message("note_off", note=int(n), velocity=0))]

def five_fret(name, ev, lead):
    out = []
    for e, sh, l in zip(ev, lanes(ev), lengths(ev)):
        for f in sh: note(out, lead + e.pos * Q // 12, l, 96 + f)
    return part(name, out)

RANGES = {0: (48, 64), 2: (50, 65), 4: (52, 67), 5: (53, 69), 7: (55, 71), 9: (57, 72)}
def pro_keys(ev, lead):
    """The real keys, moved by octaves onto the two octaves that YARG shows, with the visible range shifting along"""
    fold = []
    for e in ev:
        ps = e.pitches[-4:]; best = min(range(-5, 6), key=lambda o: sum(max(0, 48 - p - 12 * o, p + 12 * o - 72) for p in ps) * 10 + abs(np.mean(ps) + 12 * o - 60))
        fold.append(sorted({p + 12 * best for p in ps if 48 <= p + 12 * best <= 72}))
        while fold[-1] and fold[-1][-1] - fold[-1][0] > 14: fold[-1].pop(0)          # what one hand can reach
    R = list(RANGES); out = []
    if not ev: return part("PART REAL_KEYS_X", out)
    S = np.array([[-20.0 * sum(not RANGES[k][0] <= p <= RANGES[k][1] for p in f) for k in R] for f in fold])
    path = r.viterbi(S, 6.0 * (1 - np.eye(len(R)))); cur = None
    for e, f, l, k in zip(ev, fold, lengths(ev), path):
        t = lead + e.pos * Q // 12
        if k != cur: note(out, max(before + 1, t - Q) if cur is not None else 0, 20, R[k]); cur = k      # not before the last note of the old range
        before = t
        for p in f: note(out, t, l, p)
    return part("PART REAL_KEYS_X", out)

def vocal_part(phrases, tick):
    out = []; last = 0
    for i, ph in enumerate(phrases):
        a = max(last, tick(ph[0][0]) - Q // 4); nxt = tick(phrases[i + 1][0][0]) - Q // 4 if i + 1 < len(phrases) else 1e9; b = int(min(tick(ph[-1][1]) + Q // 4, nxt))
        note(out, a, b - a, 105); last = b; busy = a
        for s, e, p, text in ph:
            s, e = max(busy, tick(s)), min(b, tick(e))
            if e - s < 10: e = min(b, s + 10)
            if e <= s: continue
            out.append((s, 0, mido.MetaMessage("lyrics", text=text if p is not None else text + "#")))
            note(out, s, e - s, np.clip(round(p), 36, 84) if p is not None else 60); busy = e + 1
    return part("PART VOCALS", out)

def write_audio(W, folder, parts=("bass", "guitar", "keys", "vocals")):
    """Every instrument in its own file, at the same loudness and with the same limiter as the drum converter uses"""
    import listen, pyloudnorm
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    from concurrent.futures import ThreadPoolExecutor
    mix, sr = sf.read(W + "/mix.wav", dtype="float32"); S = {k: sf.read(listen.stem(W, k), dtype="float32")[0] for k in ("bass", "guitar", "piano", "other", "vocals")}
    S["drums"] = sf.read(next(f for f in (W + "/drums.flac", W + "/drums.wav") if os.path.exists(f)), dtype="float32")[0]; m = min(map(len, [mix, *S.values()])); mix = mix[:m]
    S = {k: v[:m] for k, v in S.items()}; S["keys"] = S.pop("piano") + S.pop("other"); S = {k: v for k, v in S.items() if k == "drums" or k in parts}; S["song"] = mix - sum(S.values())
    meter = pyloudnorm.Meter(sr); G = 1.0; peak0 = np.max([abs(mix).max(1)] + [abs(v).max(1) for v in S.values()], 0); w = int(.005 * sr) | 1
    for _ in range(4):
        curve = uniform_filter1d(minimum_filter1d(np.minimum(1, .89 / np.maximum(peak0 * G, 1e-9)), 2 * w + 1), w)
        G = min(8.0, G * 10 ** ((r.TARGET_LUFS - meter.integrated_loudness(mix * (G * curve)[:, None])) / 20))
    k = (G * curve)[:, None].astype(np.float32)
    def enc(name):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-", "-c:a", "libopus", "-b:a", "128k", f"{folder}/{name}.opus"], input=(S[name] * k).astype(np.float32).tobytes(), check=True)
    list(ThreadPoolExecutor(6).map(enc, S)); return m / sr

def build(W):
    d = pickle.load(open(W + "/notes.pkl", "rb")); beats = np.array(d["beats"]); H = {k: pickle.load(open(f"{W}/{k}_heard.pkl", "rb")) for k in ("notes", "pitch", "words", "bassline")}
    N = H["notes"]; keys = {k: np.concatenate([N["piano"][k], N["other"][k]]) for k in N["other"]}
    P = dict(bass=bass_events(H["bassline"], N["bass"], beats), guitar=settle(events(N["guitar"], beats, GUITAR_CONF, 38, 88)), keys=settle(events(keys, beats, KEYS_CONF, 36, 96)))
    P = {k: too_fast(v, beats, {"bass": 9, "guitar": 10, "keys": 9}[k]) for k, v in P.items()}
    return d, beats, P, vocals(W, H["words"], H["pitch"])
GUITAR_CONF, KEYS_CONF = .4, .4

def make(W, artist, title, folder, source, label, built=None, audio=True, least=20):
    """Writes the whole song. Instruments that hardly play (or aren't there) get no part, and their sound stays in the backing track"""
    d, beats, P, voc = built or build(W); os.makedirs(folder, exist_ok=True); has = {k: len(v) >= least for k, v in P.items()}; has["vocals"] = sum(p is not None for ph in voc for _, _, p, _ in ph) >= least
    # tempo map, drums and events: exactly as the drum converter writes them, then the new parts are added
    beat = float(np.median(np.diff(beats))); B = beats.copy()
    lead = 0 if B[0] < .3 * beat else max(1, round(B[0] / beat))
    if not lead: B[0] = 0
    src = mido.MidiFile(source + "/notes.mid")
    tk = np.arange(len(B)) * Q + lead * Q; T0, K0 = (np.r_[0, B], np.r_[0, tk]) if lead else (B, tk); tick = lambda s: int(np.interp(s, T0, K0)); new = []
    if has["guitar"]: new.append(five_fret("PART GUITAR", P["guitar"], lead * Q))
    if has["bass"]: new.append(five_fret("PART BASS", P["bass"], lead * Q))
    if has["keys"]: new += [five_fret("PART KEYS", P["keys"], lead * Q), pro_keys(P["keys"], lead * Q)]
    if has["vocals"]: new.append(vocal_part(voc, tick))
    src.tracks[-1:-1] = new; src.save(folder + "/notes.mid"); sec = write_audio(W, folder, [k for k in has if has[k]]) if audio else sf.info(W + "/mix.wav").duration; diff = lambda k: 3 if has[k] else -1
    with open(folder + "/song.ini", "w") as fh:
        fh.write(f"[song]\nname = {title} ({label})\nartist = {artist}\ncharter = rec2yarg (transcribed from the recording)\npro_drums = True\n"
                 f"diff_drums = 3\ndiff_elite_drums = 3\ndiff_guitar = {diff('guitar')}\ndiff_bass = {diff('bass')}\ndiff_keys = {diff('keys')}\ndiff_keys_real = {diff('keys')}\ndiff_vocals = {diff('vocals')}\n"
                 f"song_length = {int(sec * 1000)}\ndelay = 0\nloading_phrase = All parts transcribed by computer from the recording.\n")
    print({k: len(v) for k, v in P.items()}, "phrases", len(voc), "sung notes", sum(map(len, voc)), "| left out:", [k for k in has if not has[k]] or "nothing"); return has

if __name__ == "__main__":
    W, artist, title = sys.argv[1:4]; songs = os.path.join(libs.HERE, "..", "YARG Songs"); name = lambda x: os.path.join(songs, g.safe(f"{artist} - {title} ({x})"))
    make(W, artist, title, name("full band trial"), name("from recording"), "full band trial", audio="--no-audio" not in sys.argv)
