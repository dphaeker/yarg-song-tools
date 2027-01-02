"""Tries other settings of the drum converter on a few songs, to compare with tabcheck.py OUT. The songs and work folders stay as they are.

    tryset.py OUT [MODULE.NAME=VALUE ...] WORKNAME...      for example: tryset.py try cymbals.NO_RIDE=-15 billyidol-rebelyell

MODULE is a file in songmaker/drums of the converter, and NAME one of the settings at its top."""

import importlib
import os
import pickle
import sys
from ast import literal_eval
from concurrent.futures import ProcessPoolExecutor

import converter
from songmaker import places
from songmaker.drums.transcribe import transcribe


def try_song(name, out, settings):
    for setting, value in settings:
        module, constant = setting.split(".")
        module = importlib.import_module("songmaker.drums." + module)
        if not hasattr(module, constant):
            sys.exit(f"There's no setting {setting}")
        setattr(module, constant, literal_eval(value))
    work = os.path.join(places.WORK, name)
    beats, bars, notes, stats = transcribe(work, converter.analysed(work))
    with open(f"{out}/{name}.pkl", "wb") as file:
        pickle.dump(dict(beats=beats, bars=bars, notes=notes, stats=stats), file)
    return name, len(notes)


def main():
    out, *rest = sys.argv[1:]
    settings = [text.split("=") for text in rest if "=" in text]
    names = [text for text in rest if "=" not in text]
    os.makedirs(out, exist_ok=True)
    with ProcessPoolExecutor(4) as workers:
        for name, count in workers.map(try_song, names, [out] * len(names), [settings] * len(names)):
            print(name, count, "notes")


if __name__ == "__main__":
    main()
