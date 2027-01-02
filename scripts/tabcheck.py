"""Scores drum charts that were made from recordings against the same songs made from a tab, bar by bar.

    tabcheck.py TABS-FOLDER [FOLDER]

TABS-FOLDER has the songs that were made from tabs. FOLDER has the notes that tryset.py wrote; without it the work folders are used.
The bars are lined up by kick and snare. Tabs have mistakes too: use this to compare two versions of the converter."""

import collections
import glob
import os
import pickle
import re
import sys

import converter  # noqa: F401, it has to come first
import mido
import numpy as np
from songmaker import places
from songmaker.drums.names import CLOSED_HAT, CRASH, FLOOR_TOM, HIGH_TOM, KICK, MIDDLE_TOM, OPEN_HAT, RIDE, SNARE

KINDS = ("kick", "snare", "cymbal", "tom")
HEARD = {KICK: "kick", SNARE: "snare"}
HEARD |= dict.fromkeys((CLOSED_HAT, OPEN_HAT, CRASH, RIDE), "cymbal")
HEARD |= dict.fromkeys((FLOOR_TOM, MIDDLE_TOM, HIGH_TOM), "tom")
IN_TAB = {74: "kick", 75: "snare"}  # the numbers of the PART ELITE_DRUMS track
IN_TAB |= dict.fromkeys((76, 77, 81, 82), "cymbal")
IN_TAB |= dict.fromkeys((78, 79, 80), "tom")
SAME_BAR = 0.6  # bars that are less alike than this aren't compared


def key(name):
    return re.sub(r"[^a-z0-9]", "", name.lower().replace("(from recording)", ""))


def bars_of_tab(path):
    """-> for each bar {(sixteenth, kind)}"""
    midi = mido.MidiFile(path)
    quarter = midi.ticks_per_beat
    lengths = [(0, 4 * quarter)]
    tick = 0
    for message in midi.tracks[0]:
        tick += message.time
        if message.type == "time_signature":
            lengths.append((tick, 4 * quarter * message.numerator // message.denominator))
    hits = []
    tick = 0
    for message in next(track for track in midi.tracks if track.name == "PART ELITE_DRUMS"):
        tick += message.time
        if message.type == "note_on" and message.velocity and message.note in IN_TAB:
            hits.append((tick, IN_TAB[message.note]))
    starts = []
    start = 0
    while start <= tick:
        starts.append(start)
        start += [length for since, length in lengths if since <= start][-1]
    bars = [set() for _ in starts]
    for tick, kind in hits:
        number = np.searchsorted(starts, tick, side="right") - 1
        bars[number].add((round((tick - starts[number]) / quarter * 4), kind))
    return bars


def bars_heard(kept):
    starts = kept["bars"]
    bars = [set() for _ in starts]
    for place, drum, _ in kept["notes"]:
        number = np.searchsorted(starts, place // 12, side="right") - 1
        bars[number].add((round((place - starts[number] * 12) / 3), HEARD[drum]))
    return bars


def likeness(one, other):
    """How much alike the kicks and snares of two bars are"""
    one, other = ({hit for hit in bar if hit[1] in ("kick", "snare")} for bar in (one, other))
    return (2 * len(one & other) + 0.5) / (len(one) + len(other) + 1)


def line_up(heard, tab):
    """-> the pairs of bars that belong together"""
    best = np.zeros((len(heard) + 1, len(tab) + 1))
    came_from = np.zeros(best.shape, int)
    for i, bar in enumerate(heard):
        for j, other in enumerate(tab):
            ways = (best[i, j] + likeness(bar, other) - 0.3, best[i, j + 1] - 0.1, best[i + 1, j] - 0.1)
            came_from[i + 1, j + 1] = int(np.argmax(ways))
            best[i + 1, j + 1] = max(ways)
    i, j = len(heard), len(tab)
    while i and j:
        way = came_from[i, j]
        if way == 0 and likeness(heard[i - 1], tab[j - 1]) > SAME_BAR:
            yield heard[i - 1], tab[j - 1]
        i -= way != 2
        j -= way != 1


def count(pairs):
    """-> {kind: [right, extra, missing]}"""
    counts = {kind: np.zeros(3, int) for kind in KINDS}
    for heard, tab in pairs:
        for kind in KINDS:
            one, other = ({hit for hit in bar if hit[1] == kind} for bar in (heard, tab))
            counts[kind] += (len(one & other), len(one - other), len(other - one))
    return counts


def show(counts):
    return " ".join(f"{kind} {right}+{extra}-{missing}" for kind, (right, extra, missing) in counts.items())


def find_notes(folder):
    """-> {key of the song: file with its notes}"""
    if folder:
        return {key(os.path.basename(file)[:-4]): file for file in glob.glob(folder + "/*.pkl")}
    files = glob.glob(glob.escape(places.WORK) + "/*/notes.pkl")
    return {key(os.path.basename(os.path.dirname(file))): file for file in files}


def main():
    tabs = sys.argv[1]
    files = find_notes(sys.argv[2] if len(sys.argv) > 2 else None)
    total = {kind: np.zeros(3, int) for kind in KINDS}
    for folder in sorted(glob.glob(glob.escape(tabs) + "/*/")):
        file = files.get(key(os.path.basename(folder[:-1])))
        if not file or not os.path.exists(folder + "notes.mid") or places.was_made_here(folder):
            continue
        with open(file, "rb") as opened:
            heard = bars_heard(pickle.load(opened))
        pairs = list(line_up(heard, bars_of_tab(folder + "notes.mid")))
        name = os.path.basename(folder[:-1])[:40].ljust(41)
        if len(pairs) < 0.4 * len(heard):
            print(name, f"{len(pairs)}/{len(heard)} bars line up: skipped")
            continue
        counts = count(pairs)
        for kind in KINDS:
            total[kind] += counts[kind]
        print(name, f"{len(pairs)}/{len(heard)}", show(counts))
    print("TOTAL (right + extra - missing)", show(total))


if __name__ == "__main__":
    main()
