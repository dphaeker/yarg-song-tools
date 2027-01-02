"""The slow part for a whole folder of "Artist - Title.mp3": takes the recordings apart and listens to the drums.

    prepare.py MP3-FOLDER [PART/PARTS]

About 80 seconds a song. It can be stopped and started again. Run it with 0/2 and with 1/2 to work on two songs at a time.
Then finish.py writes the songs."""

import glob
import logging
import os
import shutil
import sys
import time
import traceback

import converter  # noqa: F401, it has to come first
from songmaker import places
from songmaker.recording import separation

LEAST_DISK = 15e9


def songs(folder):
    """-> (file, artist, title) of every recording"""
    for file in sorted(glob.glob(glob.escape(os.path.expanduser(folder)) + "/* - *.mp3")):
        artist, title = os.path.basename(file)[:-4].split(" - ", 1)
        yield file, artist, title


def separate_with_kept_models():
    """Loading a model takes a while, so each stays in memory for the next song"""
    from audio_separator.separator import Separator

    loaded = {}

    def separate(recording, model, folder):
        os.makedirs(folder, exist_ok=True)
        if model not in loaded:
            loaded[model] = Separator(
                output_dir=folder, output_format="WAV", log_level=logging.ERROR, model_file_dir=places.MODELS
            )
            loaded[model].load_model(model)
        separator = loaded[model]
        separator.output_dir = separator.model_instance.output_dir = folder
        separator.separate(recording)

    separation.separate = separate


def prepare(file, work):
    separation.analyse(file, work)
    separation.pack(work)
    open(work + "/ready", "w").close()


def main():
    separate_with_kept_models()
    part, parts = map(int, (sys.argv[2] if len(sys.argv) > 2 else "0/1").split("/"))
    for file, artist, title in list(songs(sys.argv[1]))[part::parts]:
        work = places.work_folder_of(artist, title)
        if os.path.exists(work + "/ready"):
            continue
        if shutil.disk_usage(places.CONVERTER).free < LEAST_DISK:
            sys.exit("Stopped: less than 15 GB of disk left")
        started = time.time()
        try:
            prepare(file, work)
            print(f"READY {time.time() - started:.0f} s {artist} - {title}", flush=True)
        except Exception as error:
            print(f"FAILED {artist} - {title}: {error!r}", flush=True)
            traceback.print_exc()


if __name__ == "__main__":
    main()
