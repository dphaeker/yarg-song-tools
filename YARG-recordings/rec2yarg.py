#!/usr/bin/env python3
"""Make a YARG song from a recording: separate the drums, transcribe them, write the chart.

    .venv/bin/python rec2yarg.py "song.mp3" --artist "Steely Dan" --title "My Old School"

Everything runs on this Mac. Steps (results are cached in work/<name>/):
  1. BS-Roformer-SW (audio-separator)     drums apart from the rest of the band
  2. MDX23C DrumSep (audio-separator)     kick / snare / toms / hi-hat / ride / crash apart
  3. ADTOF and dettato                    two drum transcribers, checked against the sound of step 2
  4. Beat This!                           beats, so the sheet music follows the band's real tempo
The song folder gets song.opus (band without drums) and drums.opus (original drums).
"""
import argparse, glob, os, pickle, subprocess, sys
import numpy as np, soundfile as sf, scipy.signal as ss
import learned

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "YARG-drums"))
os.environ.setdefault("AUDIO_SEPARATOR_MODEL_DIR", os.path.join(HERE, "models"))
KIT = ["kick", "snare", "toms", "hh", "ride", "crash"]
KICK, SNARE, CLOSED, OPEN, CRASH, RIDE = 36, 38, 42, 46, 49, 51


def snd(pattern):
    """A cached sound file, whether still .wav or packed to .flac"""
    base = pattern[:-4] if pattern.endswith(".wav") else pattern
    f = glob.glob(glob.escape(os.path.dirname(base)) + "/" + os.path.basename(base) + ".wav") or glob.glob(glob.escape(os.path.dirname(base)) + "/" + os.path.basename(base) + ".flac")
    return f[0] if f else None


def separate(src, model, out):
    subprocess.run([os.path.join(HERE, ".venv/bin/audio-separator"), src, "-m", model, "--output_dir", out,
                    "--output_format", "WAV", "--log_level", "error"], check=True)


def from_tracks(files, drums, W):
    """The song already comes as separate tracks: mix them, no separation needed."""
    os.makedirs(W, exist_ok=True)
    def load(f):
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-ar", "44100", "-ac", "2", "-f", "f32le", "-"], check=True, capture_output=True)
        return np.frombuffer(r.stdout, np.float32).reshape(-1, 2)
    d = load(drums); mix = d.copy()
    for f in files:
        x = load(f); m = min(len(x), len(mix)); mix = mix[:m] + x[:m]
    d = d[:len(mix)]; gain = min(1, .98 / max(abs(mix).max(), abs(mix - d).max(), abs(d).max()))
    sf.write(W + "/mix.wav", mix * gain, 44100, subtype="PCM_24"); sf.write(W + "/drums.wav", d * gain, 44100, subtype="PCM_24")


def analyse(mp3, W):
    os.makedirs(W, exist_ok=True)
    if not os.path.exists(W + "/mix.wav"):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-ar", "44100", "-ac", "2", W + "/mix.wav"], check=True)
    if not snd(W + "/drums.wav"):
        separate(W + "/mix.wav", "BS-Roformer-SW.ckpt", W + "/stems")
        os.rename(glob.glob(W + "/stems/*(drums)*")[0], W + "/drums.wav")
    if not snd(W + "/kit/*crash*"):
        separate(snd(W + "/drums.wav"), "MDX23C-DrumSep-aufr33-jarredou.ckpt", W + "/kit")
    if not os.path.exists(W + "/raw.pkl"):
        from adtof_pytorch import transcribe_to_midi
        from dettato.drums.infer import DrumTranscriber
        from beat_this.inference import File2Beats
        drums = snd(W + "/drums.wav")
        x, sr = sf.read(drums, dtype="float32")
        raw = {"adtof": transcribe_to_midi(drums, W + "/a.mid", return_activations=True, device="cpu")[0],
               "dt_stem": DrumTranscriber.from_pretrained("mps").transcribe(x.mean(1), sr)}
        raw["beats"], raw["down"] = File2Beats(checkpoint_path="final0", device="mps", dbn=False)(W + "/mix.wav")
        pickle.dump(raw, open(W + "/raw.tmp", "wb")); os.rename(W + "/raw.tmp", W + "/raw.pkl")
    return pickle.load(open(W + "/raw.pkl", "rb"))


def pack(W):
    """Shrink the cached sound of a finished song (lossless); the mix can be made again from the recording."""
    for f in [W + "/drums.wav"] + glob.glob(glob.escape(W) + "/kit/*.wav"):
        if os.path.exists(f):
            x, sr = sf.read(f, dtype="float32")
            sf.write(f[:-4] + ".tmp", x, sr, format="FLAC", subtype="PCM_24"); os.rename(f[:-4] + ".tmp", f[:-4] + ".flac"); os.remove(f)
    for f in glob.glob(glob.escape(W) + "/stems/*") + [W + "/mix.wav"]:
        if os.path.exists(f): os.remove(f)


def workdir(artist, title):
    return os.path.join(HERE, "work", "".join(c for c in (artist + "-" + title).lower() if c.isalnum() or c == "-"))


class Env:
    """Loudness curve of one separated drum."""
    def __init__(self, path, hp, hop=110):
        x, sr = sf.read(path, dtype="float32")
        x = ss.sosfilt(ss.butter(4, hp, "hp", fs=sr, output="sos"), x.mean(1))
        n = len(x) // hop
        self.e = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-12)
        self.fps = sr / hop

    def hit(self, t, w=.05):
        """(peak, rise over what came before, timing offset) of the strongest onset near t"""
        f, i = self.fps, int(t * self.fps)
        a = int(w * f)
        if i - a - 12 < 0 or i + a + 9 > len(self.e):
            return 0., 1., 0.
        c = np.concatenate([[0], np.cumsum(self.e)])
        j = np.arange(i - a, i + a + 1)
        pre = (c[j - 2] - c[j - 12]) / 10
        k = int((self.e[j] - pre).argmax())
        pk = self.e[j[k]:j[k] + 8].max()
        return float(pk), float(pk / (pre[k] + 1e-6)), (j[k] - i) / f

    def db(self, t, a, b):
        s = self.e[max(0, int((t + a) * self.fps)):int((t + b) * self.fps) + 1]
        return float(20 * np.log10(np.sqrt((s ** 2).mean()) + 1e-6)) if len(s) else -120.


def one_level(beats, down):
    """The beat tracker may count a stretch at half or double the speed of the rest of the song. Count everything the
    way most beats are counted: put a beat between the slow ones, or keep every second of the fast ones."""
    x = ss.medfilt(np.log2(np.diff(beats)), 15); main = x[np.argmax([(abs(x - t) < .12).sum() for t in x])]
    if (abs(x - main + 1) < .2).mean() > .2: main -= 1      # a good part counted twice as fast: that has room for every note
    level = np.where(abs(x - main - 1) < .2, 1, np.where(abs(x - main + 1) < .2, -1, 0)); out, i, n = [], 0, len(level)
    while i < n:
        j = i
        while j < n and level[j] == level[i]: j += 1
        part = beats[i:j]
        if level[i] and j - i < 8: pass                      # a fill or a break: left to steady()
        elif level[i] == 1: part = np.sort(np.r_[part, (beats[i:j] + beats[i + 1:j + 1]) / 2])
        elif level[i] == -1:
            near = [sum(abs(beats[i + o:j:2] - t).min() < .05 for t in down if beats[i] - .05 < t < beats[j - 1]) for o in (0, 1)]
            part = part[int(near[1] > near[0])::2]
        out += list(part); i = j
    return np.array(out + [beats[-1]])


def steady(beats):
    """The beat tracker sometimes counts double, or slips a beat, in fills and breaks. Where the gap between beats
    suddenly differs from the song's tempo, lay evenly spaced beats across that stretch instead."""
    d = np.diff(beats)
    med = np.array([np.median(d[max(0, i - 48):i + 49]) for i in range(len(d))])       # the tempo around here
    odd = np.where(abs(d / med - 1) > .12)[0]
    if not len(odd):
        return beats, 0
    runs = [[odd[0], odd[0]]]
    for i in odd[1:]:
        if i - runs[-1][1] <= 3: runs[-1][1] = i
        else: runs.append([i, i])
    out, pos = [], 0
    for a, b in runs:
        out += list(beats[pos:a])
        k = max(1, round((beats[b + 1] - beats[a]) / med[(a + b) // 2]))
        out += list(np.linspace(beats[a], beats[b + 1], k + 1)[:-1]); pos = b + 1
    return np.array(out + list(beats[pos:])), len(runs)


# Notes sit at beat * 12 + one of these, so sixteenths and triplets both have a place.
STRAIGHT, TRIPLET, SIXTUPLET = (0, 3, 6, 9), (0, 4, 8), (0, 2, 4, 6, 8, 10)
GRIDS = [STRAIGHT, TRIPLET, SIXTUPLET]
MAIN = [(0, 6), (0, 4, 8), (0, 4, 6, 10)]        # where a cymbal is likely; elsewhere both transcribers must hear it


def viterbi(score, change):
    """Best path through score[time, state] when moving from state a to b costs change[a, b]"""
    n, k = score.shape; best = score[0].copy(); back = np.zeros((n, k), int)
    for t in range(1, n):
        c = best[:, None] - change; back[t] = c.argmax(0); best = c.max(0) + score[t]
    path = [int(best.argmax())]
    for t in range(n - 1, 0, -1): path.append(int(back[t][path[-1]]))
    return np.array(path[::-1])


def lateness(beats, times):
    """How far a detector's hits typically lie from the beats (seconds). It may hear everything a little early."""
    t = np.asarray(times); i = np.clip(np.searchsorted(beats, t), 1, len(beats) - 1)
    e = np.where(t - beats[i - 1] < beats[i] - t, t - beats[i - 1], t - beats[i]); e = e[abs(e) < .12 * np.median(np.diff(beats))]
    return float(np.clip(np.median(e), -.03, .03)) if len(e) > 20 else 0.0


def choose_grids(beats, onsets):
    """Straight sixteenths, triplets (shuffle) or sixtuplets (swung sixteenths) for each beat: whichever lies
    closest to the hits. Changing costs something, so one sloppy hit doesn't make a triplet."""
    x = np.interp(onsets, beats, np.arange(len(beats)), left=np.nan, right=np.nan); x = x[~np.isnan(x)]
    d = np.diff(beats); score = np.zeros((len(d), 3))
    for v in x:
        b = min(int(v), len(d) - 1); f = v - b; near_next = f > .92
        if near_next or f < .08: continue                     # on the beat: says nothing
        for k, g in enumerate(GRIDS):
            e = min(abs(f - q / 12) for q in g + (12,)) * d[b]
            score[b, k] -= min(e / .014, 3.5) ** 2 / 2 + np.log(len(g))
    score[:, 0] += .4                                         # when in doubt, straight
    change = 5.0 * (1 - np.eye(3)); mode = viterbi(score, change)
    says = score.min(1) < -.5                                 # only beats with hits between the beats say anything
    share = np.bincount(mode[says], minlength=3) / max(1, says.sum())
    if share.max() > .6:                                      # the song has a clear feel: leave it only for good reason
        score[:, share.argmax()] += 1.5; mode = viterbi(score, change)
    return mode


def find_bars(beats, down):
    """Beat numbers where bars start. Normally every 4 (or 3) beats, but a short bar is allowed
    where the beat tracker's downbeats clearly move."""
    n = len(beats); di = np.unique(np.clip(np.searchsorted(beats, np.array(down) - .05), 0, n - 1))
    gaps = np.diff(di); m = 3 if (gaps == 3).sum() > 1.5 * (gaps == 4).sum() and (gaps == 3).mean() > .5 else 4
    score = np.zeros((n, m)); score[:, 0] -= .25; score[di, 0] += 1.25
    change = np.full((m, m), 1e9)
    for a in range(m):
        change[a, 0] = 9.0
        change[a, (a + 1) % m] = 0
    ph = viterbi(score, change)
    starts = [i for i in range(n) if ph[i] == 0]
    starts = [i for j, i in enumerate(starts) if j == 0 or j + 1 == len(starts) or starts[j + 1] - i > 1]    # no one-beat bars: join them to the bar before
    return starts, m, float(np.mean(np.isin(di, starts))) if len(di) else 0.0


def alike(W, times, k=25):
    """For each cymbal hit the k hits of the song whose tone color is closest (itself included)."""
    import librosa
    def bands(x, sr):
        m = librosa.power_to_db(librosa.feature.melspectrogram(y=x, sr=sr, n_fft=2048, hop_length=sr // 100, n_mels=48, fmin=1500, fmax=16000), top_db=None)
        part = lambda a, b: np.array([m[:, min(int((t + a) * 100), m.shape[1] - 1):max(int((t + b) * 100), int((t + a) * 100) + 1)].mean(1) for t in times])
        return part(.01, .06), part(.08, .2)
    parts = [sf.read(snd(f"{W}/kit/*({s})*"), dtype="float32") for s in ("hh", "ride", "crash")]
    m = min(len(x) for x, _ in parts); hit, rest = bands(sum(x[:m].mean(1) for x, _ in parts), parts[0][1])
    x, sr = sf.read(snd(W + "/drums.wav"), dtype="float32"); full = bands(x.mean(1), sr)[1]
    level = lambda a: a.mean(1, keepdims=True)       # the color, without how loud it is, and how much it rings on
    v = np.clip(np.concatenate([rest - level(rest), .5 * (full - level(full)), 3 * (level(rest) - level(hit))], 1), -40, 40)
    far = (v ** 2).sum(1)[:, None] + (v ** 2).sum(1)[None] - 2 * v @ v.T
    return np.argsort(far, 1, kind="stable")[:, :k]


def tom_pitch(x, sr):
    """Where a tom's first overtone is louder than its tone, the tone counts."""
    s = abs(np.fft.rfft(x * np.hanning(len(x)), 65536)); f = np.fft.rfftfreq(65536, 1 / sr)
    def peak(a, b): m = (f > a) & (f < b); i = s[m].argmax(); return f[m][i], s[m][i]
    top, p = peak(50, 300); low, q = peak(top * .44, top * .56) if top > 84 else (0, 0)
    return low if q > .3 * p else top


def tom_names(pitches, gap=.18):
    """Every kit is tuned differently, so the song's own toms are sorted into up to three groups by pitch. -> pitch: note"""
    groups = [[v] for v in sorted(np.log(pitches))]
    while len(groups) > 1:
        apart = [np.mean(b) - np.mean(a) for a, b in zip(groups, groups[1:])]; i = int(np.argmin(apart))
        if apart[i] > gap and len(groups) <= 3: break
        groups[i] += groups.pop(i + 1)
    middle = [np.mean(g) for g in groups]
    return lambda h: (43, 47, 50)[int(np.argmin([abs(np.log(h) - m) for m in middle]))]


def transcribe(W, raw):
    from adtof_pytorch import PeakPicker
    kit = {s: Env(snd(f"{W}/kit/*({s})*"), {"kick": 30, "toms": 60}.get(s, 200)) for s in KIT}
    body = Env(snd(W + "/drums.wav"), 120); body_x, sr = sf.read(snd(W + "/drums.wav"), dtype="float32")
    lo = ss.sosfilt(ss.butter(4, [130, 250], "bp", fs=sr, output="sos"), body_x.mean(1))
    hi = ss.sosfilt(ss.butter(4, [700, 9000], "bp", fs=sr, output="sos"), body_x.mean(1))
    top = Env(snd(W + "/drums.wav"), 7000)
    beats = np.array(raw["beats"])
    while beats[-1] - beats[-2] > 1.5 * np.median(np.diff(beats)):
        beats = beats[:-1]
    beats, stumbles = steady(one_level(beats, raw["down"]))
    # pull each beat onto the kick/snare that marks it, then smooth: sheet music shouldn't wobble
    dev = []
    for t in beats:
        c = [(p, o) for p, r, o in (kit["kick"].hit(t), kit["snare"].hit(t)) if p > .05 and r > 2]
        dev.append(max(c)[1] if c else np.nan)
    dev = np.array(dev); ok = ~np.isnan(dev)
    dev = np.interp(np.arange(len(dev)), np.where(ok)[0], dev[ok])
    beats = ss.savgol_filter(beats + ss.medfilt(dev, 5), 7, 2)
    starts, meter, agree = find_bars(beats, raw["down"])
    beats = beats[starts[0]:]; bars = [i - starts[0] for i in starts]
    hits = np.array([h["onset"] for h in raw["dt_stem"]]); shift = lateness(beats, hits); hits = hits - shift
    mode = choose_grids(beats, hits)
    pos = np.array([b * 12 + f for b in range(len(beats) - 1) for f in GRIDS[mode[b]]])
    n = len(pos); at = {int(q): i for i, q in enumerate(pos)}
    T = np.interp(pos / 12, np.arange(len(beats)), beats)

    pk = PeakPicker(fps=100).pick(raw["adtof"])[0]
    def slots(times):
        s = np.interp(times, T, np.arange(n), left=-9, right=-9); return {int(round(x)) for x in s if x >= 0}
    late = late_a = lateness(beats, np.concatenate([pk[p] for p in (35, 38, 42)]))
    A = {k: slots(np.array(pk[p]) - late) for k, p in (("K", 35), ("S", 38), ("T", 47), ("H", 42), ("C", 49))}
    dt = lambda P: slots([h["onset"] - shift for h in raw["dt_stem"] if h["pitch"] in P])
    D = {"K": dt({35, 36}), "S": dt({37, 38, 40}), "T": dt({41, 43, 45, 47, 48, 50}), "H": dt({42, 46, 44}), "C": dt({49, 57, 55, 52}), "R": dt({51, 53, 59})}

    F = {s: np.array([kit[s].hit(t)[:2] for t in T]) for s in KIT}
    strong = {s: np.median(F[s][sorted(A[k] & D[k]), 0]) if A[k] & D[k] else .1 for s, k in (("kick", "K"), ("snare", "S"))}
    rms = lambda x, t: 20 * np.log10(np.sqrt((x[max(0, int((t - .01) * sr)):int((t + .06) * sr)] ** 2).mean()) + 1e-6)
    bodyness = np.array([rms(lo, t) - rms(hi, t) for t in T])
    ref_body = np.median(bodyness[sorted(A["S"] & D["S"])]) if A["S"] & D["S"] else 0
    notes, stats = [], dict(claps=0, filled=0, ghosts=0, stumbles=stumbles, meter=meter, bars_agree=round(agree, 2), odd_bars=int((np.diff(bars) != meter).sum()),
                              triplet_beats=int((mode == 1).sum()), swung16_beats=int((mode == 2).sum()), beats=len(mode), late_ms=[round(1000 * shift), round(1000 * late)])
    votes = lambda k, i: (i in A[k]) + (i in D[k])

    snare = set()
    for i in range(n):
        p, r = F["kick"][i]
        if (p > .3 * strong["kick"] and r > 2.5 and votes("K", i)) or votes("K", i) == 2:
            notes.append((i, KICK, "n"))
        p, r = F["snare"][i]
        if votes("S", i) and p > .06 * strong["snare"] and r > 1.8:
            if bodyness[i] < ref_body - 14:      # the crack of a snare without its body: hand claps
                stats["claps"] += 1; continue
            g = "g" if p < .3 * strong["snare"] else "a" if p > 1.5 * strong["snare"] else "n"
            stats["ghosts"] += g == "g"
            snare.add(i); notes.append((i, SNARE, g))
    tomref = np.percentile(F["toms"][:, 0], 99)
    P, Rise = F["toms"].T; both = np.array([votes("T", i) == 2 for i in range(n)])
    keep = {i for i in range(n) if votes("T", i) and P[i] > .3 * tomref and Rise[i] > 2.5 and (P[i] > .25 * F["snare"][i, 0] or both[i])}
    # Where the drummer plays the groove on the toms, the softer hits are easily missed by the transcribers. There the
    # separated tom track decides: between tom passages it is silent, so what stands out in it is a tom.
    sure = pos[sorted(i for i in keep if both[i] or Rise[i] > 6)]
    for i in range(n):
        if i in keep or pos[i] % 12 not in MAIN[mode[pos[i] // 12]]: continue
        if min((abs(sure - pos[i]) <= TOM_SPAN).sum(), 9) >= TOM_NEAR and P[i] > TOM_SOFT * tomref and Rise[i] > (1.8 if votes("T", i) else 4 if i in snare else TOM_RISE):
            keep.add(i)
    toms = sorted(keep)
    if toms:                                     # high / mid / floor from the pitch of each hit
        x, _ = sf.read(snd(W + "/kit/*(toms)*"), dtype="float32"); x = x.mean(1); freq = np.fft.rfftfreq(65536, 1 / sr); m = (freq > 55) & (freq < 350)
        def spec(t, size=4410):
            a = x[max(0, int(t * sr)):][:size]; return abs(np.fft.rfft(a * np.hanning(len(a)), 65536))[m]
        f0 = [tom_pitch(x[max(0, int((T[i] + .02) * sr)):][:sr // 5], sr) for i in toms]; which = tom_names(f0)
        for i, h0 in zip(toms, f0):
            new = np.maximum(spec(T[i] + .01) - .7 * spec(T[i] - .11), 0); h = freq[m][spec(T[i] + .01, 6615).argmax()]; notes.append((i, which(h0), "n"))
            # a second drum hit at the same time shows as another peak well away from the first
            far = (freq[m] < h / 1.25) | ((freq[m] > h * 1.25) & (freq[m] < h * 1.75)); far &= np.array([which(v) != which(h) for v in freq[m]])
            peaks = far & (new >= np.roll(new, 1)) & (new >= np.roll(new, -1))
            if both[i] and peaks.any() and (new * peaks).max() > TOM_PAIR * new.max() and i not in snare and which(freq[m][(new * peaks).argmax()]) != which(h0):
                notes.append((i, which(freq[m][(new * peaks).argmax()]), "n")); stats["tom_pairs"] = stats.get("tom_pairs", 0) + 1
        stats["tom_hz"] = sorted(np.round(f0).astype(int).tolist())

    count = {}
    for i, p, _ in notes:
        if p in (SNARE, 43, 47, 50): count[i] = count.get(i, 0) + 1
    busy = {i for i, c in count.items() if c > 1}     # both hands are on the drums

    # cymbals
    cym = {i for i in range(n) if (votes("H", i) or votes("C", i) or i in D["R"]) and i not in busy}
    cym = {i for i in cym if pos[i] % 12 in MAIN[mode[pos[i] // 12]] or votes("H", i) == 2}
    # The click of a kick or a tom looks like a hi-hat to one of the transcribers, but dies away at once; a cymbal
    # rings on. What only that one heard must ring about as long as the softer ones of the sure hi-hats around it.
    tail = np.array([top.db(t, .03, .08) for t in T]); sure = np.array(sorted(i for i in cym if votes("H", i) == 2), int); ringing = np.zeros(n)
    for i in range(n if len(sure) > 20 else 0):
        near = sure[abs(pos[sure] - pos[i]) <= 384]
        ringing[i] = tail[i] - np.percentile(tail[near if len(near) > 7 else sure], 10)
    drum = {i for i, p, _ in notes if p != SNARE}
    # In the middle of a hi-hat groove (sure hi-hats within two beats on both sides) a weak one is just a soft one.
    groove = np.array([((pos[sure] >= q - 24) & (pos[sure] < q)).sum() >= NEAR and ((pos[sure] > q) & (pos[sure] <= q + 24)).sum() >= NEAR for q in pos])
    cym = {i for i in cym if groove[i] or ringing[i] > -(RINGS if i in drum else SOFT) or i in A["H"] or i in A["C"]}
    ring = np.array([top.db(t, .10, .18) for t in T])
    base = np.median(ring[sorted(i for i in cym if pos[i] % 12 == 0 and votes("H", i) == 2)]) if any(pos[i] % 12 == 0 and votes("H", i) == 2 for i in cym) else -40
    # A hi-hat only counts as open if it can be heard ringing on, which needs a gap before the next hit
    order = sorted(cym); after = dict(zip(order, order[1:]))
    can_tell = lambda i: i not in after or T[after[i]] - T[i] > .16
    crash = set()
    for i in sorted(cym):
        wash = sum(votes("C", at[q]) > 0 for q in (pos[i] - 24, pos[i] - 12, pos[i] + 12, pos[i] + 24) if q in at)
        if votes("C", i) and wash <= 1 and ring[i] > base + CRASHY:
            crash.add(i)
    kinds = {i: ("crash" if i in crash else "open" if ring[i] > base + 6 and can_tell(i) else "closed") for i in cym}
    # Soft off-beat hi-hats get lost. Where the quarters are steady, at least a third of the off-beats around
    # them were heard and something rings there, write the whole run as eighths.
    offbeat = [at[b * 12 + (6, 8, 6)[m]] for b, m in enumerate(mode)]
    for b, i in enumerate(offbeat):
        heard = np.mean([j in cym for j in offbeat[max(0, b - 16):b + 17]])
        here, following = at[b * 12], at.get(b * 12 + 12)
        if i not in cym and i not in busy and (groove[i] or ringing[i] > -SOFT) and heard >= .33 and here in cym and (following is None or following in cym) and here not in crash:
            kinds[i] = "closed"; stats["filled"] += 1
    # Riding on a crash or an open hi-hat, one cymbal rings into the next and the off-beats seem to hold something.
    # Where nothing new is heard on them, the drummer plays quarters: drop the off-beats, and close gaps on the beat.
    fall = np.array([top.db(t, 0, .03) for t in T]) - ring; new = np.log(np.maximum(np.maximum(F["hh"][:, 1], F["crash"][:, 1]), 1))
    act = lambda c: np.array([raw["adtof"][max(0, int((t + late_a) * 100) - 3):int((t + late_a) * 100) + 5, c].max(initial=0) for t in T])
    hat, wash = act(3), act(4); was = dict(kinds); hitting = {i for i, p, _ in notes}
    for b in range(len(mode)):
        w = range(max(0, b - 4), min(len(mode), b + 5)); I = [at[x * 12] for x in w if at[x * 12] in was]; J = [offbeat[x] for x in w]
        if len(I) < .6 * len(w) or np.median(fall[I]) >= FALLS or np.mean([votes("H", j) == 2 for j in J]) >= .2 or np.median(new[J]) >= NEWS or np.mean([x in D["R"] for x in I]) > RIDES: continue
        i, j = at[b * 12], offbeat[b]
        if j in kinds and votes("H", j) < 2 and wash[j] < .5: del kinds[j]; stats["quarters"] = stats.get("quarters", 0) + 1
        if i not in kinds and i in hitting and i not in busy and sum(at.get(b * 12 + f) in snare for f in STRAIGHT) < 2:
            kinds[i] = "closed"; stats["filled"] += 1
    # Which cymbal is being ridden shows over a few beats: one transcriber hears "cymbal" instead of "hi-hat" on a crash.
    # It hears a ride as "cymbal" too, so there the other one decides. A ride that sounds like a hi-hat to the first one must
    # at least be louder than the hi-hat in the separated tracks. Where rides are only heard now and then, the ride track
    # must hold something too, or it's a crash.
    has = np.array(sorted(kinds), int); kit_db = {s: np.array([kit[s].db(t, .10, .18) for t in T]) for s in ("ride", "hh", "crash")}
    # A single hit is often unclear, so hits of the song that sound alike are judged together, and then the beats around.
    same = alike(W, T[has]) if len(has) else np.zeros((0, 1), int); here = [np.flatnonzero(abs(pos[has] - pos[i]) <= 48) for i in has]
    here = [b if len(b) > 2 else j for j in here for b in [j[pos[has[j]] % 12 == 0]]]
    more = np.median((wash - hat)[has][same], 1); more = np.array([np.median(more[j]) for j in here]) > WASH
    rode = np.array([i in D["R"] for i in has], float); rode = (rode + rode[same].mean(1)) / 2     # a ride part can be short
    # The next hit of any drum would pass for a hi-hat that rings on
    all_hits = np.array(sorted({i for i, _, _ in notes} | set(kinds)), int); gap = dict(zip(all_hits, np.append(np.diff(T[all_hits]), 9)))
    final = {}
    for x, i in enumerate(has):
        near, k = here[x], kinds[i]
        rides, big = rode[near].mean(), more[near].mean() > .5
        quiet = np.median((kit_db["ride"] - kit_db["crash"])[has[near]]) < NO_RIDE
        if k != "crash" and (rides > RIDES and big and (rides > .7 or not quiet) or rides > .6 and np.median((kit_db["ride"] - kit_db["hh"])[has[near]]) > 5): k = "ride"
        elif k == "crash" or big: k = "crash"
        elif k == "open" and (fall[i] >= 2.5 or fall[i] < -6 or gap[i] < OPEN_GAP): k = "closed"
        final[i] = k
    # Riding a crash on the beats, every kick between them seems to hit it too. A real hit there is heard as a cymbal, and
    # rings on like the ones on the beats around it, where a drum alone dies away. Neighbours are judged together.
    main = np.array([i for i in final if pos[i] % 12 == 0], int); maybe = np.array([i for i in sorted(final) if final[i] == "crash" and pos[i] % 12 in (6, 8)], int)
    if len(main) > 4 and len(maybe):
        near = [main[abs(pos[main] - pos[i]) <= 30] for i in maybe]
        real = wash[maybe] - DIES * np.array([fall[i] - np.median(fall[a if len(a) > 1 else main]) for i, a in zip(maybe, near)])
        real = (real + [np.median(real[abs(pos[maybe] - pos[i]) <= 24]) for i in maybe]) / 2
        for i in maybe[real < REAL]: del final[i]; stats["no_crash"] = stats.get("no_crash", 0) + 1
    notes += [(i, {"crash": CRASH, "open": OPEN, "closed": CLOSED, "ride": RIDE}[k], "n") for i, k in final.items()]
    notes = sorted((int(pos[i]), p, k) for i, p, k in notes)
    if learned.there(): notes = learned.better(W, raw, locals(), notes, stats, snd)      # which cymbal, which tom
    return beats, bars, notes, stats


# A tom passage: TOM_NEAR sure toms within TOM_SPAN (12 = a beat). In it, a tom needs TOM_SOFT of the loudest toms' level
# and to rise TOM_RISE times above what came before. TOM_PAIR: how strong the second of two toms hit together must be.
TOM_SPAN, TOM_NEAR, TOM_SOFT, TOM_RISE, TOM_PAIR = 36, 2, .2, 2.0, .5
NEAR = 1                  # sure hi-hats needed on each side
FALLS, NEWS = 3.5, .6      # riding quarters: a cymbal falls less than this (dB in .1 s), and what is new on the off-beats (log of the rise)
WASH = .2                 # riding a crash: how much more one transcriber hears a cymbal than a hi-hat
RIDES = .35               # share of the hits around that must be heard as a ride
DIES, REAL = .057, .307    # crash between the beats: what a dB of dying away faster costs, and the least that makes it real
NO_RIDE = -20             # ride track this much quieter than the crash track (dB): no ride there
OPEN_GAP = .22            # seconds without another hit that it takes to hear whether a hi-hat is open
CRASHY = 2.0              # dB: how much more than a hi-hat a crash rings
RINGS, SOFT = 3.0, 15.0   # dB: how much weaker a hi-hat may ring that one transcriber heard, or that is filled in by rule
TARGET_LUFS = -10.0       # as loud as a modern record


def loud(band, drums, sr):
    """Bring the song up to TARGET_LUFS. One limiter curve, worked out on the full mix, is used on both tracks,
    so the balance between band and drums stays as it was."""
    import pyloudnorm
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    meter = pyloudnorm.Meter(sr); g = 1.0
    for _ in range(4):                       # limiting costs a little loudness, so go round a few times
        peak = np.maximum(np.maximum(abs(band + drums).max(1), abs(band).max(1)), abs(drums).max(1)) * g
        w = int(.005 * sr) | 1
        curve = uniform_filter1d(minimum_filter1d(np.minimum(1, .89 / np.maximum(peak, 1e-9)), 2 * w + 1), w)
        out = (band + drums) * (g * curve)[:, None]
        g *= 10 ** ((TARGET_LUFS - meter.integrated_loudness(out)) / 20)
        g = min(g, 8.0)
    k = (g * curve)[:, None].astype(np.float32)
    print(f"volume {20 * np.log10(g):+.1f} dB, limiter busy {np.mean(curve < .8):.1%} of the time")
    return band * k, drums * k


def write_song(W, beats, bars, notes, artist, title, out, bitrate="192k"):
    import gp2yarg as g
    beat = float(np.median(np.diff(beats)))
    q = g.PPQ
    sc = g.Score(title, artist, [g.Bar(4, 4)], [], [])
    if beats[0] < .3 * beat:                             # the song starts right on the first downbeat
        lead_beats, beats = 0, np.concatenate([[0.0], beats[1:]])
    else:
        lead_beats = max(1, round(beats[0] / beat))      # whatever comes before the first downbeat
        sc.tempos.append((0, 60 * lead_beats / beats[0]))
        sc.timesigs.append((0, lead_beats, 4))
    sc.tempos += [((lead_beats + i) * q, 60 / d) for i, d in enumerate(np.diff(beats))]
    for a, b in zip(bars, bars[1:]):
        if not sc.timesigs or sc.timesigs[-1][1] != b - a: sc.timesigs.append(((lead_beats + a) * q, b - a, 4))
    sc.end_tick = (lead_beats + len(beats) - 1) * q
    dr = g.Track("Drums", True)
    dr.notes = [g.Note(lead_beats * q + i * q // 12, q // 8, p, accent=k == "a", ghost=k == "g") for i, p, k in notes]
    g.make_playable(sc, dr)
    folder = os.path.join(out, g.safe(f"{artist} - {title} (from recording)"))
    os.makedirs(folder, exist_ok=True)
    g.write_chart(sc, dr, folder + "/notes.mid", 0)
    # band = recording minus drums, so that both together are exactly the original
    a, sr = sf.read(W + "/mix.wav", dtype="float32"); d, sr2 = sf.read(snd(W + "/drums.wav"), dtype="float32")
    assert sr == sr2, "recording and drum track must have the same sample rate"
    m = min(len(a), len(d)); assert abs(len(a) - len(d)) < sr / 10, "recording and drum track differ in length"
    band, d = loud(a[:m] - d[:m], d[:m], sr)
    for name, x in (("song", band), ("drums", d)):
        tmp = f"{W}/_{name}_final.wav"
        sf.write(tmp, x, sr, subtype="PCM_24")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", tmp, "-c:a", "libopus", "-b:a", bitrate, f"{folder}/{name}.opus"], check=True)
        os.remove(tmp)
    with open(folder + "/song.ini", "w") as f:
        f.write(f"[song]\nname = {title} (from recording)\nartist = {artist}\ncharter = rec2yarg (transcribed from the recording)\n"
                "pro_drums = True\ndiff_drums = 3\ndiff_elite_drums = 3\ndiff_guitar = -1\ndiff_bass = -1\ndiff_keys = -1\n"
                f"song_length = {int(m / sr * 1000)}\ndelay = 0\nloading_phrase = Drums transcribed by computer from the recording.\n")
    return folder, sc.warnings


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("audio", nargs="+", help="a recording, or with --drums all the other tracks of the song")
    ap.add_argument("--drums", help="the song's own drum track, if it comes as separate tracks")
    ap.add_argument("--artist", required=True); ap.add_argument("--title", required=True)
    ap.add_argument("--out", default=os.path.join(HERE, "..", "YARG Songs"))
    a = ap.parse_args()
    W = workdir(a.artist, a.title)
    if a.drums and not snd(W + "/drums.wav"):
        from_tracks(a.audio, a.drums, W)
        open(W + "/own_drums", "w").close()          # so that a later run never swaps in separated drums
    elif not snd(W + "/drums.wav") and os.path.exists(W + "/own_drums"):
        sys.exit("The song's own drum track is missing from " + W + ": run again with the original files and --drums")
    raw = analyse(os.path.expanduser(a.audio[0]), W)
    beats, bars, notes, stats = transcribe(W, raw)
    pickle.dump(dict(beats=beats, bars=bars, notes=notes, stats=stats), open(W + "/notes.pkl", "wb"))
    print(stats); print(len(notes), "notes", {p: sum(x[1] == p for x in notes) for p in sorted({x[1] for x in notes})})
    folder, warn = write_song(W, beats, bars, notes, a.artist, a.title, a.out)
    print(folder); [print("  note:", w) for w in warn]
