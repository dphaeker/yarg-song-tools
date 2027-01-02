"""Checks the drums of transcribed songs: the timing against the sound, the bar lines, triplets, and how often each drum is played.

    report.py [--bars] WORKFOLDER...

--bars also prints every bar, with 4 or 6 places a beat."""

import collections
import os
import sys

import converter
import numpy as np
from songmaker.drums.loudnesscurve import LoudnessCurve
from songmaker.drums.names import CLOSED_HAT, CRASH, FLOOR_TOM, HIGH_TOM, KICK, MIDDLE_TOM, OPEN_HAT, RIDE, SNARE
from songmaker.recording.separation import sound_file

NAMES = {
    KICK: "kick",
    SNARE: "snare",
    CLOSED_HAT: "closed",
    OPEN_HAT: "open",
    CRASH: "crash",
    RIDE: "ride",
    FLOOR_TOM: "floor tom",
    MIDDLE_TOM: "middle tom",
    HIGH_TOM: "high tom",
}
COUNTS = ("beats", "triplet_beats", "swung16_beats", "stumbles", "bars_agree", "odd_bars", "meter")
IN_BARS = {KICK: "k", SNARE: "s", CLOSED_HAT: "h", OPEN_HAT: "o", CRASH: "c", RIDE: "r"}


def check(work):
    """-> {what: value}. kick_ms and snare_ms: nine in ten are at most this far from the sound. missed_time: the share of the heard
    kicks and snares without a note within 35 ms. backbeat and on3: the share of the snares on the beat that are on 2 and 4, and on 3"""
    kept = converter.read_kept(work, "notes.pkl")
    beats, notes, stats = kept["beats"], kept["notes"], kept["stats"]

    def time_of(place):
        return np.interp(np.asarray(place) / 12, np.arange(len(beats)), beats)

    result = dict(
        bpm=round(60 / np.median(np.diff(beats))),
        seconds=round(float(time_of(notes[-1][0]))),
        notes=len(notes),
        **{name: stats[name] for name in COUNTS},
    )
    for name, number, lowest in (("kick", KICK, 30), ("snare", SNARE, 200)):
        curve = LoudnessCurve(sound_file(f"{work}/kit/*({name})*"), lowest)
        late = [abs(1000 * curve.hit(time_of(place))[2]) for place, drum, _ in notes if drum == number]
        result[name + "_ms"] = round(np.percentile(late, 90)) if late else None
    result["missed_time"] = missed(converter.analysed(work)["dt_stem"], beats, notes, time_of)

    on_beat = collections.Counter()
    starts = np.array(kept["bars"])
    for place, drum, _ in notes:
        if drum == SNARE and place % 12 == 0:
            beat = place // 12
            on_beat[int(beat - starts[starts <= beat][-1]) + 1] += 1
    total = max(1, sum(on_beat[beat] for beat in (1, 2, 3, 4)))
    result["backbeat"] = round((on_beat[2] + on_beat[4]) / total, 2)
    result["on3"] = round(on_beat[3] / total, 2)
    counts = collections.Counter(drum for _, drum, _ in notes)
    result["drums"] = {name: counts[number] for number, name in NAMES.items()}
    return result


def missed(heard, beats, notes, time_of):
    times = np.array([hit["onset"] for hit in heard if hit["pitch"] in (36, 38, 40)])
    times = times[(times > beats[0]) & (times < beats[-1])] if len(times) else times
    if not len(times):
        return None
    places = sorted({place for place, drum, _ in notes if drum in (KICK, SNARE)})
    written = time_of(places) if places else np.array([0.0])
    return round(float(np.mean([abs(written - time).min() > 0.035 for time in times])), 3)


def print_bars(work):
    kept = converter.read_kept(work, "notes.pkl")
    played = {(place, drum) for place, drum, _ in kept["notes"]}
    places = {place for place, _ in played}
    for number, (start, end) in enumerate(zip(kept["bars"], kept["bars"][1:]), 1):
        rows = []
        for drum, letter in IN_BARS.items():
            row = []
            for beat in range(start, end):
                in_six = any(beat * 12 + part in places for part in (2, 4, 8, 10))
                parts = range(0, 12, 2 if in_six else 3)
                row.append("".join(letter if (beat * 12 + part, drum) in played else "." for part in parts))
            rows.append("|".join(row))
        print(f"{number:3d} {kept['beats'][start]:6.1f}", "  ".join(rows))


if __name__ == "__main__":
    for folder in [argument for argument in sys.argv[1:] if not argument.startswith("-")]:
        print(os.path.basename(os.path.normpath(folder)), check(folder))
        if "--bars" in sys.argv:
            print_bars(folder)
