"""Are the bar lines in the right place? Shows on which beat of the bar the tracker heard the first beats, and where the crashes fall.

    barlines.py WORKFOLDER..."""

import collections
import os
import sys

import converter
import numpy as np
from songmaker.drums.names import CRASH

for work in sys.argv[1:]:
    kept = converter.read_kept(work, "notes.pkl")
    beats, bars = kept["beats"], np.array(kept["bars"])

    def beat_in_bar(beat):
        return int(beat - bars[bars <= beat][-1]) + 1

    firsts = [int(np.argmin(abs(beats - time))) for time in converter.analysed(work)["down"] if time < beats[-1]]
    heard = collections.Counter(beat_in_bar(beat) for beat in firsts if beat >= bars[0])
    crashes = collections.Counter(
        beat_in_bar(place // 12) + place % 12 / 12 for place, drum, _ in kept["notes"] if drum == CRASH
    )
    print(
        os.path.basename(os.path.normpath(work)),
        "| first beats heard on",
        sorted(heard.items()),
        "| crashes on",
        [(round(beat, 2), count) for beat, count in crashes.most_common(4)],
        f"| first bar at {beats[bars[0]]:.2f} s",
    )
