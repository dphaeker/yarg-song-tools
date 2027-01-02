"""Shows where the beat tracker stumbles: beats that are more than 12% longer or shorter than the others.

    stumbles.py WORKFOLDER..."""

import os
import sys

import converter
import numpy as np

for work in sys.argv[1:]:
    beats = np.array(converter.read_kept(work, "notes.pkl")["beats"])
    lengths = np.diff(beats)
    usual = np.median(lengths)
    print(os.path.basename(os.path.normpath(work)), f"| {len(beats)} beats, usually {usual:.3f} s")
    for index in np.flatnonzero(abs(lengths / usual - 1) > 0.12)[:40]:
        print(f"  beat {index + 1} at {beats[index]:.2f} s is {lengths[index] / usual:.2f} times as long")
