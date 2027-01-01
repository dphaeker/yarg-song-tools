"""Makes versions of a song where the music stops and you play on alone.   gapsongs.py "David Bowie - Heroes" ... [--levels 1234] [--out FOLDER]
Only for songs in YARG Songs with a steady tempo (steady.txt lists them). The song itself isn't changed.
1: the music stops for each fill, the click stays.  2: the same without the click.  3: 2 bars alone.  4: 4 bars alone, notes hidden."""
import argparse, os, shutil, sys
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from common import *
LEVELS = {1: (1, True, False, "fills, click stays"), 2: (1, False, False, "fills alone"), 3: (2, False, False, "2 bars alone"), 4: (4, False, True, "4 bars alone, no notes")}
ARTIST = "Time Course Songs"


class Chart:
    def __init__(self, folder):
        self.mid = m = mido.MidiFile(folder + "/notes.mid"); self.tpb = m.ticks_per_beat; now = 0; self.tempo = []; self.sig = []; self.end = 0
        for x in m.tracks[0]:
            now += x.time
            if x.type == "set_tempo": self.tempo.append((now, x.tempo))
            elif x.type == "time_signature": self.sig.append((now, x.numerator * 4 * self.tpb // x.denominator))
        el = next(t for t in m.tracks if t.name == "PART ELITE_DRUMS"); now = 0; self.hits = []
        for x in el:
            now += x.time
            if x.type == "note_on" and x.velocity > 0 and 74 <= x.note <= 82: self.hits.append((now, x.note - 74))
        self.last = max(t for t, _ in self.hits); self.k = np.array([t for t, _ in self.tempo]); self.s = [0.]
        for (a, v), (b2, _) in zip(self.tempo, self.tempo[1:]): self.s.append(self.s[-1] + (b2 - a) * v / 1e6 / self.tpb)
        self.bars = []
        for (a, L), b2 in zip(self.sig, [t for t, _ in self.sig[1:]] + [self.last + 1]): self.bars += list(range(a, b2, L))
        self.bars.append(self.bars[-1] + self.sig[-1][1])

    def sec(self, tick):
        i = np.searchsorted(self.k, tick, side="right") - 1
        return self.s[i] + (tick - self.k[i]) * self.tempo[i][1] / 1e6 / self.tpb

    def even_out(self):
        """Beat times come from single drum hits, so they wobble by some ms. Draw a smooth line through them, for a click that doesn't.
        A band that speeds up and slows down gets a shorter line, or none, so that the notes stay with the recording."""
        first = self.sig[1][0] if len(self.sig) > 1 and self.sig[1][0] == self.sig[0][1] != self.sig[1][1] else 0      # a short first bar before the song
        ticks = np.arange(first, self.bars[-1] + 1, self.tpb); t = np.array([self.sec(x) for x in ticks]); n = np.arange(len(t))
        for wide in (12, 6, 3, 2, 0):
            new = t.copy()
            for i in n if wide else ():
                w = n[max(0, i - wide):i + wide + 1]; c = np.ones(len(w))
                for _ in range(5): p = np.polyfit(w - i, t[w], 1, w=np.sqrt(c)); e = t[w] - np.polyval(p, w - i); c = 1 / (1 + (e / .012) ** 2)
                new[i] = p[1]
            if np.percentile(abs(new - t), 97) <= .014: break
        new = np.clip(new, t - .02, t + .02)
        if first == 0: new[0] = 0.
        lead = [(0, int(round(new[0] * 1e6 * self.tpb / first)))] if first else []
        self.tempo = lead + [(int(a), int(round(d * 1e6))) for a, d in zip(ticks, np.diff(new))]
        self.k = np.array([a for a, _ in self.tempo]); self.s = [0.]
        for (a, v), (b2, _) in zip(self.tempo, self.tempo[1:]): self.s.append(self.s[-1] + (b2 - a) * v / 1e6 / self.tpb)
        keep = [(a, 1, x) for a, x in self._meta() if x.type == "time_signature"] + [(a, 0, mido.MetaMessage("set_tempo", tempo=v)) for a, v in self.tempo]
        new0 = mido.MidiTrack([mido.MetaMessage("track_name", name=self.mid.tracks[0].name, time=0)]); g._emit(new0, keep); self.mid.tracks[0] = new0
        return 1000 * np.percentile(abs(new - t), [50, 98]), 60 / np.diff(new)

    def _meta(self):
        now = 0
        for x in self.mid.tracks[0]:
            now += x.time; yield now, x

    def fills(self):
        """Bars with at least three toms, or clearly more snare than usual, before a bar without."""
        n = len(self.bars) - 1; T, S, N = np.zeros(n), np.zeros(n), np.zeros(n)
        for t, p in self.hits:
            i = np.searchsorted(self.bars, t, side="right") - 1
            if i < n: T[i] += p in (4, 5, 6); S[i] += p == 1; N[i] += 1
        f = (T >= 3) | (T + S >= np.median(S[N > 3]) + 3); groove = f.mean() > .4      # toms all the time: that's the groove
        if groove: f = T + S >= np.percentile(T + S, 85)
        return [i for i in range(n - 1) if f[i] and not f[i + 1]], N


def choose(fills, N, length):
    """Stretches of `length` bars ending with a fill, with music in between; long parts without a fill get one at the end of a phrase."""
    n = len(N); rest = max(3, length); out = []; i = 4; ok = lambda e: e - length + 1 >= 4 and e < n - 3 and all(N[max(0, e - length - 1):e + 2] >= 4)
    last = 3
    for e in range(4, n - 3):
        room = e - length + 1 - last > rest
        if ok(e) and room and (e in fills or (e - last - length >= 8 and (e + 1) % 4 == 0 and not any(e < f <= e + 4 for f in fills))): out.append((e - length + 1, e + 1)); last = e
    return out


def make(name, levels, out, src=SONGS):
    folder = f"{src}/{name}"; c = Chart(folder); off, bpm = c.even_out(); fills, N = c.fills()
    title = name.split(" - ", 1)[1]; stems = [f for f in os.listdir(folder) if f.endswith((".opus", ".ogg")) and not f.startswith("drums")]
    band = None
    for f in stems:
        x = decode(f"{folder}/{f}"); m = len(x) if band is None else min(len(x), len(band)); band = x[:m].copy() if band is None else band[:m] + x[:m]
    drums = decode(f"{folder}/drums.opus"); m = min(len(band), len(drums)); band, drums = band[:m], drums[:m]; T = [c.sec(t) for t in c.bars]; lines = []
    hi, lo = click(True), click(False); loud = float(np.sqrt((band ** 2).mean() * 2 + (drums ** 2).mean() * 2)); gain = min(1.2, max(.5, 3.2 * loud))
    for L in levels:
        length, keep, hide, label = LEVELS[L]; G = choose(fills, N, length)
        if len(G) < 3: lines.append(f"{title} {L}: only {len(G)} places, left out"); continue
        vol = np.ones(m, np.float32); clk = np.zeros(m, np.float32); d = int(.01 * SR); alone = set()
        for a, e in G:
            i, j = int((T[a] - .02) * SR), int((T[e] - .015) * SR); vol[i:j] = 0; vol[i - d:i] = np.linspace(1, 0, d); vol[j:j + d] = np.linspace(0, 1, d); alone |= set(range(a, e))
        beats = [(t, b2) for b2 in range(len(T) - 1) for t in range(c.bars[b2], c.bars[b2 + 1], c.tpb)]
        for t, b2 in beats:
            if keep or b2 not in alone: put(clk, c.sec(t), gain * (hi if t == c.bars[b2] else lo))
        new = f"{title} {L} - {label}"; to = f"{out}/{g.safe(f'{ARTIST} - {new}')}"; shutil.rmtree(to, ignore_errors=True); os.makedirs(to)
        opus(band * vol[:, None], to + "/song.opus", "128k"); opus(drums * vol[:, None], to + "/drums.opus", "112k"); opus(clk, to + "/keys.opus", "48k")
        mid = mido.MidiFile(ticks_per_beat=c.tpb); mid.tracks = [t for t in c.mid.tracks if t.name not in ("PART GUITAR", "PART BASS", "PART KEYS", "PART VOCALS", "PART REAL_KEYS_X", "PART REAL_KEYS_H") and not t.name.startswith(("PART REAL", "HARM"))]
        mid.tracks = [mido.MidiTrack(t) for t in mid.tracks]; marks = [(0, OWN_CLICK)] + (sum(([(c.bars[a], ALONE), (c.bars[e], TOGETHER)] for a, e in G), []) if hide else [])
        add_marks(mid, marks); mid.save(to + "/notes.mid"); hard = min(6, L + 1)
        ini(to, name=new, artist=ARTIST, album=title, genre="Practice", charter="Time course", year=2027, album_track=L, diff_drums=hard, diff_elite_drums=hard, diff_band=hard,
            song_length=int(m / SR * 1000), loading_phrase="Play on when the music stops. Play to the end, so your hits are saved.")
        spans = []; at = 0
        for a, e in G + [(len(T) - 1, None)]:
            if a > at: spans.append(dict(kind="click", loud=None, start=T[at], end=T[a], bars=a - at))
            if e: spans.append(dict(kind="alone" if not keep else "thin", loud=None, start=T[a], end=T[e], bars=e - a, fill=e - 1 in fills)); at = e
        info(to, title=new, part=title, bpm=float(np.median(bpm)), spans=spans)
        lines.append(f"{new}: {len(G)} places, {sum(e - 1 in fills for _, e in G)} with a fill")
    return f"{name}  beats moved {off[0]:.0f} ms (at most about {off[1]:.0f}), {np.percentile(bpm, 5):.1f}-{np.percentile(bpm, 95):.1f} BPM\n   " + "\n   ".join(lines)


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("songs", nargs="+"); a.add_argument("--levels", default="1234"); a.add_argument("--out", default=SONGS); a = a.parse_args()
    with ThreadPoolExecutor(3) as pool:
        for r in pool.map(lambda n: make(n, [int(x) for x in a.levels], a.out), a.songs): print(r, flush=True)
