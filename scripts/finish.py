"""Makes a song with drums of every recording that prepare.py is done with, and checks it.

    finish.py MP3-FOLDER [--out SONGS-FOLDER] [--follow] [--again]

--follow goes on while prepare.py runs. --again also writes the songs again that were done before.
The results go into results.json in the converter's work folder; table.py shows them."""

import argparse
import json
import os
import subprocess
import time
import traceback
from concurrent.futures import ProcessPoolExecutor

import converter
from prepare import songs
from report import check
from songmaker import places
from songmaker.drums.song import write_drum_song
from songmaker.recording.separation import analyse

RESULTS = os.path.join(places.WORK, "results.json")


def finish(file, artist, title, out):
    """-> the song's name, and what there is to say about it"""
    name = f"{artist} - {title}"
    try:
        work = places.work_folder_of(artist, title)
        analyse(file, work)  # only makes the mix again, the rest is there
        beats, bars, notes = converter.write_notes(work)
        _, remarks = write_drum_song(work, beats, bars, notes, artist, title, out)
        os.remove(work + "/mix.wav")
        return name, check(work) | {"remarks": remarks}
    except Exception as error:
        traceback.print_exc()
        return name, {"error": repr(error)}


def is_preparing():
    return subprocess.run(["pgrep", "-f", "prepare.py"], capture_output=True).returncode == 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mp3s")
    parser.add_argument("--out", default=places.SONGS)
    parser.add_argument("--follow", action="store_true")
    parser.add_argument("--again", action="store_true")
    given = parser.parse_args()
    done = {}
    if os.path.exists(RESULTS) and not given.again:
        with open(RESULTS) as file:
            done = json.load(file)
    with ProcessPoolExecutor(3) as workers:
        while True:
            still_preparing = is_preparing()
            todo = [
                (*song, given.out)
                for song in songs(given.mp3s)
                if f"{song[1]} - {song[2]}" not in done
                and os.path.exists(places.work_folder_of(song[1], song[2]) + "/ready")
            ]
            for name, result in workers.map(finish, *zip(*todo)) if todo else []:
                done[name] = result
                with open(RESULTS, "w") as file:
                    json.dump(done, file, indent=1, default=float)
                print(name, result.get("error", "ok"), flush=True)
            if not todo and not (still_preparing and given.follow):
                break
            if not todo:
                time.sleep(20)


if __name__ == "__main__":
    main()
