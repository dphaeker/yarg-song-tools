"""Finds the MP3 converter of Band Practice Studio, which all of these scripts use. Import this first.

It's looked for in a band-practice-studio folder next to this repository. Somewhere else? Set CONVERTER to its converter folder."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NEXT_TO_US = os.path.join(HERE, "..", "..", "band-practice-studio", "converter")
CONVERTER = os.path.abspath(os.path.expanduser(os.environ.get("CONVERTER", NEXT_TO_US)))

if not os.path.isdir(os.path.join(CONVERTER, "songmaker")):
    sys.exit(f"There's no converter in {CONVERTER}. Set CONVERTER to the converter folder of Band Practice Studio.")
sys.path.insert(0, CONVERTER)


def analysed(work):
    """What the transcribers and the beat tracker heard of a song (the slow part)"""
    return read_kept(work, "raw.pkl")


def read_kept(work, name):
    import pickle

    with open(os.path.join(work, name), "rb") as file:
        return pickle.load(file)


def write_notes(work):
    """Writes the drum notes of a song again from what was heard -> beats, bars, notes"""
    import pickle

    from songmaker.drums.transcribe import transcribe

    beats, bars, notes, stats = transcribe(work, analysed(work))
    with open(os.path.join(work, "notes.pkl"), "wb") as file:
        pickle.dump(dict(beats=beats, bars=bars, notes=notes, stats=stats), file)
    return beats, bars, notes
