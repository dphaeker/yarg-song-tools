"""Makes the time course: lessons for YARG where the click goes away.   course.py [--out FOLDER]"""
import argparse, os, shutil
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from common import *
ARTIST = "Time Course"
K, S, H, O, C, R, T1, T2, T3 = 36, 38, 42, 46, 49, 51, 50, 47, 43
Q = 12                                   # places per beat: eighths at 6, sixteenths at 3, triplets at 4


def groove(kicks, hat=H, step=6, snares=(12, 36), accent=False):
    return [(p, hat, accent and p % 12 == 0) for p in range(0, 48, step)] + [(p, K, False) for p in kicks] + [(p, S, accent) for p in snares]


G1 = groove((0, 24)); G2 = groove((0, 18, 24)); G3 = groove((0, 24, 30)); SLOW = groove((0, 24), step=3)
SHUF = [(p, H, False) for p in (0, 8, 12, 20, 24, 32, 36, 44)] + [(0, K, False), (24, K, False), (12, S, False), (36, S, False)]
SOFT = groove((0, 24)); LOUD = groove((0, 18, 24), hat=C, step=12, accent=True)
run = lambda start, step, drums: [(start + i * step, d, False) for i, d in enumerate(drums)]
half = lambda fill: [n for n in G1 if n[0] < 24] + fill
F8 = run(0, 6, [S, S, T1, T1, T2, T2, T3, T3]); F8H = half(run(24, 6, [S, T1, T2, T3]))
F16 = run(0, 3, [S] * 4 + [T1] * 4 + [T2] * 4 + [T3] * 4); F16H = half(run(24, 3, [S] * 4 + [T1, T1, T3, T3]))
F3 = run(0, 4, [S] * 3 + [T1] * 3 + [T2] * 3 + [T3] * 3); F3S = [(p, K, False) for p in (0, 12, 24, 36)] + F3
MIX = run(0, 6, [S, S]) + run(12, 3, [S, S, S, S]) + run(24, 6, [T1, T1]) + run(36, 3, [T3] * 4)
LONG1, LONG2 = run(0, 6, [S, S, T1, T1, S, S, T2, T2]), F16


def b(pattern, click="all", alone=False, hide=True, crash=False, loud=None):
    """One bar. click: all, 24 (two and four), 1 (beat one), and (between the beats), off. alone: nothing sounds but you."""
    return dict(p=pattern, click="off" if alone else click, alone=alone, hide=alone and hide, crash=crash, loud=loud)


def gaps(pattern, on, off, times, hide=True): return ([b(pattern)] * on + [b(pattern, alone=True, hide=hide)] * off) * times


def fills(groove, fill, times, bars=4, **k):
    """Groove with a fill at the end of every `bars`; the bar after a fill starts with a crash."""
    fill = fill if isinstance(fill[0], list) else [fill]; out = []
    for i in range(times): out += [b(groove, crash=i > 0 and j == 0) for j in range(bars - len(fill))] + [b(f, **k) for f in fill]
    return out


def thin(pattern, mode, on, thinned, times):
    return ([b(pattern)] * on + [dict(b(pattern, click=mode), hide=True) for _ in range(thinned)]) * times


def after(groove, fill, times, alone):
    """Three bars of groove, a fill, and `alone - 1` more bars of groove, all without the click from the fill on."""
    return sum(([b(groove, crash=i > 0)] + [b(groove)] * 2 + [b(fill, alone=True)] + [b(groove, alone=True, crash=j == 0) for j in range(alone - 1)] for i in range(times)), [])


def build(times):
    """Quiet, louder, fill, loud chorus. The click stays away from the build until the chorus has gone on for a while."""
    out = []
    for _ in range(times):
        out += [b(SOFT, loud="soft")] * 4 + [b(G2, alone=True, loud="build")] * 3 + [b(MIX, alone=True, loud="build")]
        out += [b(LOUD, alone=True, crash=True, loud="loud")] + [b(LOUD, alone=True, loud="loud")] * 3 + [b(LOUD, loud="loud")] * 2
    return out


TEST = [b(G2)] * 8 + sum(([b(G2 if i % 2 == 0 else LOUD, alone=True, crash=i > 0, loud="soft" if i % 2 == 0 else "loud")] + [b(G2 if i % 2 == 0 else LOUD, alone=True, loud="soft" if i % 2 == 0 else "loud")] * 6
                            + [b([F8, MIX, F16, F3][i], alone=True, loud="soft" if i % 2 == 0 else "loud")] for i in range(4)), []) + [b(G2, crash=True)] + [b(G2)] * 7
LESSONS = [  # part, name, speed, bars, stars of difficulty
    ("Losing the click", "Click all the way", 90, [b(G1)] * 32, 0),
    ("Losing the click", "3 bars on, 1 off", 90, gaps(G1, 3, 1, 10, hide=False), 0),
    ("Losing the click", "3 on, 1 off, no notes", 90, gaps(G1, 3, 1, 12), 1),
    ("Losing the click", "2 on, 2 off", 95, gaps(G1, 2, 2, 12), 1),
    ("Losing the click", "1 on, 3 off", 95, gaps(G1, 1, 3, 12), 2),
    ("Losing the click", "4 on, 4 off", 100, gaps(G2, 4, 4, 8), 2),
    ("Losing the click", "4 on, 8 off", 100, gaps(G2, 4, 8, 6), 3),
    ("Losing the click", "4 on, 16 off", 105, gaps(G2, 4, 16, 4), 4),
    ("Fewer clicks", "Click on 2 and 4", 100, thin(G1, "24", 4, 12, 4), 1),
    ("Fewer clicks", "Click on beat 1", 100, thin(G1, "1", 4, 12, 4), 2),
    ("Fewer clicks", "Click on 1 of every other bar", 100, thin(G2, "1/2", 4, 12, 4), 3),
    ("Fewer clicks", "Click between the beats", 90, thin(G1, "and", 4, 12, 4), 4),
    ("Fills", "Eighth note fills, click stays", 95, fills(G1, F8H, 5) + fills(G1, F8, 8), 1),
    ("Fills", "Eighth note fills, click stops", 95, fills(G1, F8H, 4, alone=True, hide=False) + fills(G1, F8, 9, alone=True, hide=False), 2),
    ("Fills", "Sixteenth note fills, click stops", 90, fills(G1, F16H, 4, alone=True, hide=False) + fills(G1, F16, 9, alone=True, hide=False), 2),
    ("Fills", "Triplet fills, click stops", 90, fills(G1, F3S, 12, alone=True, hide=False), 3),
    ("Fills", "Two-bar fills, click stops", 100, fills(G2, [LONG1, LONG2], 9, bars=6, alone=True, hide=False), 3),
    ("Fills", "Fill, then 3 bars alone", 100, after(G2, MIX, 9, 4) + [b(G2, crash=True)] * 1 + [b(G2)] * 3, 4),
    ("Energy", "Soft and loud, click stays", 110, ([b(SOFT, loud="soft")] * 4 + [b(LOUD, loud="loud")] * 4) * 7, 1),
    ("Energy", "Soft with the click, loud alone", 110, ([b(SOFT, loud="soft")] * 4 + [b(LOUD, alone=True, loud="loud")] * 4) * 7 + [b(SOFT, loud="soft")] * 4, 3),
    ("Energy", "Build, fill and chorus alone", 120, build(5) + [b(SOFT, loud="soft")] * 4, 4),
    ("Speeds", "Slow, 2 on, 2 off", 60, gaps(SLOW, 2, 2, 9), 3),
    ("Speeds", "Shuffle, 4 on, 4 off", 110, gaps(SHUF, 4, 4, 8), 3),
    ("Speeds", "Fast, 4 on, 8 off", 168, gaps(G1, 4, 8, 8), 4),
    ("Test", "32 bars alone with fills", 112, TEST, 5),
]
CHORDS = [(45, (57, 60, 64)), (41, (57, 60, 65)), (48, (55, 60, 64)), (43, (55, 59, 62))]


def lesson(n, part, name, bpm, bars, hard, out):
    beat = 60 / bpm; bars = [b([])] + bars + ([b([(0, K, False), (0, C, False)])] if not bars[-1]["alone"] else [b([(0, K, False), (0, C, False)], crash=True)] + [b([])]); N = len(bars)
    length = N * 4 * beat + 1.5; clk = np.zeros(int(length * SR), np.float32); band = np.zeros_like(clk); notes, marks, spans = [], [(0, OWN_CLICK)], []
    hi, lo = click(True), click(False); hidden = False
    for i, x in enumerate(bars):
        t0 = i * 4 * beat; tick = i * 4 * PPQ
        for q in range(4):
            on = {"all": True, "24": q in (1, 3), "1": q == 0, "1/2": q == 0 and i % 2 == 1, "and": False, "off": False}[x["click"]]
            if on: put(clk, t0 + q * beat, hi if q == 0 else lo)
            if x["click"] == "and": put(clk, t0 + (q + .5) * beat, lo)
        if x["click"] == "all" and i:                                       # a little bass and keys; they stop with the click
            root, keys = CHORDS[((i - 1) // 2) % 4]
            for q in (0, 1.5, 2) if beat > .4 else (0, 2): put(band, t0 + q * beat, pluck(root, beat * (.9 if q != 1.5 else .45), .22))
            for k in keys: put(band, t0, pluck(k, min(4 * beat, 2.5) * .97, .05, 1.2))
        if x["hide"] != hidden: marks.append((tick, ALONE if x["hide"] else TOGETHER)); hidden = x["hide"]
        kind = "alone" if x["alone"] else "thin" if x["click"] != "all" else "click"
        if spans and spans[-1]["kind"] == kind and spans[-1]["loud"] == x["loud"]: spans[-1]["end"] = t0 + 4 * beat; spans[-1]["bars"] += 1
        else: spans.append(dict(kind=kind, loud=x["loud"], start=t0, end=t0 + 4 * beat, bars=1))
        pat = [m for m in x["p"] if not (x["crash"] and m[0] == 0 and m[1] in (H, O, R))] + ([(0, C, False)] if x["crash"] else [])
        have = set()
        for p, d, acc in pat:
            if (p, d) in have: continue
            have.add((p, d)); notes.append(g.Note(tick + p * PPQ // Q, 60, d, accent=acc))
    title = f"{n:02} {name}"; folder = f"{out}/{g.safe(f'{ARTIST} - {title}')}"; shutil.rmtree(folder, ignore_errors=True); os.makedirs(folder)
    sc = g.Score(title, ARTIST, [g.Bar(4, 4)], [], [(0, bpm)]); sc.timesigs = [(0, 4, 4)]; sc.end_tick = N * 4 * PPQ
    tr = g.Track("Drums", True); tr.notes = sorted(notes, key=lambda m: (m.tick, m.pitch)); tr.tom_pads = {T1: g.E_TOM1, T2: g.E_TOM2, T3: g.E_TOM3}
    last = None; sec = []
    for s in spans:
        label = {"alone": "you alone", "thin": "fewer clicks", "click": "with the click"}[s["kind"]] + (f" {s['loud']}" if s["loud"] else "")
        sec.append((int(round(s["start"] / beat)) * PPQ, label))
    sc.sections = sec; g.write_chart(sc, tr, folder + "/notes.mid", 0)
    m = mido.MidiFile(folder + "/notes.mid"); add_marks(m, marks); m.save(folder + "/notes.mid")
    opus(clk, folder + "/song.opus"); opus(band, folder + "/bass.opus")
    ini(folder, name=title, artist=ARTIST, album=part, genre="Practice", charter="Time course", year=2027, album_track=n, diff_drums=hard, diff_elite_drums=hard, diff_band=hard,
        song_length=int(length * 1000), preview_start_time=int(4 * beat * 1000), loading_phrase="Play on when the click stops. Play to the end, so your hits are saved.")
    info(folder, title=title, part=part, bpm=bpm, spans=spans)
    return title, length


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--out", default=SONGS); a = a.parse_args(); total = 0
    with ThreadPoolExecutor(3) as pool:
        for t, s in pool.map(lambda x: lesson(x[0], *x[1], a.out), enumerate(LESSONS, 1)): total += s; print(f"{t:45} {int(s // 60)}:{int(s % 60):02}")
    print(f"{total / 60:.0f} minutes")
