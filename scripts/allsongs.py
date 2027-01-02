"""Full band versions of every "(from recording)" song that doesn't have one yet, about 5 minutes each. Safe to stop and start again.

    allsongs.py SONGS-FOLDER MP3-FOLDER              makes and adds the songs
    allsongs.py SONGS-FOLDER MP3-FOLDER --renew      writes the vocals and bass of the added songs again, after a change to the converter
    allsongs.py SONGS-FOLDER MP3-FOLDER --finish     only adds songs that were made but not added

It uses the MP3 if it lines up with the song's drums, otherwise the song's own sound. The songs that are there aren't changed.
What was heard is kept in the converter's work folder, so the vocals and bass can be written again in seconds."""

import argparse
import configparser
import glob
import os
import shutil
import subprocess
import sys
import time
import traceback

import converter  # noqa: F401, it has to come first
import numpy as np
import soundfile as sf
from prepare import songs as recordings
from songmaker import places
from songmaker.fullband.listened import build
from songmaker.fullband.song import renew_bass, renew_vocals, write_song
from songmaker.guitar.song import write_strings
from songmaker.recording.separation import find_in, separate_instruments, sound_file

LOG = os.path.join(places.WORK, "allsongs.log")
DRUMS_ONLY = " (from recording)"
LEAST_DISK = 25e9


def say(text):
    print(text, flush=True)
    with open(LOG, "a") as file:
        file.write(time.strftime("%H:%M:%S ") + text + "\n")


def distance(mix, drums):
    """-> how many milliseconds the drums are away from the same drums in the mix, and how alike they are"""
    mix, rate = sf.read(mix, dtype="float32")
    drums, _ = sf.read(drums, dtype="float32")
    size = 2**21
    found = []
    for part in (0.25, 0.5, 0.75):
        start = int(part * min(len(mix), len(drums)))
        one, other = (sound[start : start + 20 * rate].mean(1) for sound in (mix, drums))
        match = np.fft.irfft(np.fft.rfft(one, size) * np.conj(np.fft.rfft(other, size)))
        best = int(np.argmax(match))
        alike = match[best] / (np.linalg.norm(one) * np.linalg.norm(other) + 1e-9)
        found.append(((best - size if best > size // 2 else best) * 1000 / rate, alike))
    return max(found, key=lambda pair: pair[1])


def ffmpeg(*arguments):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *arguments], check=True)


def make_mix(work, song, recording):
    """-> what the mix was made from"""
    mix = work + "/mix.wav"
    drums = sound_file(work + "/drums.wav")
    if recording:
        ffmpeg("-i", recording, "-ar", "44100", "-ac", "2", mix)
        late, alike = distance(mix, drums)
        if abs(late) < 5 and alike > 0.1:
            return "the MP3"
    both = ("-i", song + "/song.opus", "-i", song + "/drums.opus")
    ffmpeg(*both, "-filter_complex", "amix=inputs=2:normalize=0,volume=0.7", "-ar", "44100", "-ac", "2", mix)
    late, _ = distance(mix, drums)
    if abs(late) > 8:
        raise ValueError(f"the sound is {late:.0f} ms away from the drums")
    return "the song's own sound"


def run(*arguments):
    """A part of the converter in a program of its own"""
    command = [sys.executable, *arguments]
    return subprocess.Popen(
        command, cwd=places.CONVERTER, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )


def listen(work, *instruments):
    listeners = {what: run("-m", "songmaker.listening", work, what) for what in instruments}
    said = {what: process.communicate()[0] for what, process in listeners.items()}
    for what, process in listeners.items():
        if process.returncode:
            raise RuntimeError(f"{what}: {said[what][-600:]}")


def check(folder, work):
    last_line = run("check.py", folder, work).communicate()[0].strip().split("\n")[-1]
    if not last_line.startswith("OK"):
        raise ValueError("check: " + last_line)


class Song:
    """drums_only: the "(from recording)" song. folder: the full band version. draft: that version while it's being made"""

    def __init__(self, source, out):
        ini = configparser.ConfigParser(interpolation=None, strict=False)
        ini.read(source + "/song.ini", encoding="utf-8-sig")
        description = ini[ini.sections()[0]]
        self.artist = description["artist"]
        self.title = description["name"].removesuffix(DRUMS_ONLY)
        self.name = os.path.basename(source).removesuffix(DRUMS_ONLY)
        self.drums_only = source
        self.folder = os.path.join(out, self.name)
        self.work = places.work_folder_of(self.artist, self.title)
        self.draft = os.path.join(self.work, self.name)
        self.was_made = os.path.exists(self.work + "/fullband-ready")

    def make(self, recording):
        started = time.time()
        os.makedirs(self.work + "/stems", exist_ok=True)
        made_from = make_mix(self.work, self.drums_only, recording)
        if not find_in(self.work, "stems/*(vocals)*"):
            separate_instruments(self.work)
        separated = time.time()
        listen(self.work, "notes", "pitch", "words", "bassline")
        listen(self.work, "basstune")  # needs the bass line
        heard = time.time()
        shutil.rmtree(self.draft, ignore_errors=True)
        listened = build(self.work)
        write_song(self.work, self.artist, self.title, self.draft, self.drums_only, listened=listened)
        write_strings(self.work, self.draft, listened)
        open(self.work + "/fullband-ready", "w").close()
        # made here, and quick to make again
        shutil.rmtree(self.work + "/stems")
        os.remove(self.work + "/mix.wav")
        say(
            f"HEARD {self.name} | from {made_from} | separating {separated - started:.0f} s, "
            f"listening {heard - separated:.0f} s, writing {time.time() - heard:.0f} s"
        )
        self.add()

    def write_again(self):
        """Vocals and bass -> how many bass notes"""
        renew_vocals(self.work, self.draft)
        count = renew_bass(self.work, self.draft)
        check(self.draft, self.work)
        return count

    def add(self):
        self.write_again()
        if os.path.exists(self.folder):
            raise ValueError("the song is there already")
        shutil.copytree(self.draft, self.folder)
        say(f"ADDED {self.name}")

    def renew(self):
        if places.was_edited(self.folder):
            say(f"KEPT {self.name}, it was changed in the studio")
            return
        count = self.write_again()
        for name in ("notes.mid", "realguitar-tab.json"):
            if os.path.exists(f"{self.draft}/{name}"):
                shutil.copyfile(f"{self.draft}/{name}", f"{self.folder}/{name}")
        say(f"RENEWED {self.name}, {count} bass notes")


def read_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("songs")
    parser.add_argument("mp3s")
    parser.add_argument("--source", help='where the "(from recording)" songs are, if not in the first folder')
    parser.add_argument("--limit", type=int, default=999)
    parser.add_argument("--only", default="", help="only songs with this in their name")
    parser.add_argument("--first", default="", help="songs to start with, with commas between them")
    parser.add_argument("--part", default="0/1", help="0/2 and 1/2 make two halves, to work on two songs at a time")
    what = parser.add_mutually_exclusive_group()
    what.add_argument("--finish", action="store_true")
    what.add_argument("--renew", action="store_true")
    return parser.parse_args()


def songs_to_do(given):
    folder, ending = (given.songs, "") if given.renew else (given.source or given.songs, DRUMS_ONLY)
    first = [name for name in given.first.split(",") if name]
    found = sorted(
        glob.glob(glob.escape(folder) + "/*" + ending),
        key=lambda path: (not any(name in path for name in first), path),
    )
    part, parts = map(int, given.part.split("/"))
    for path in found[part::parts]:
        if given.only not in path or not places.was_made_here(path):
            continue
        if given.renew and path.endswith(DRUMS_ONLY):
            continue
        song = Song(path, given.songs)
        if not given.renew and os.path.exists(song.folder):
            continue
        if song.was_made == (given.finish or given.renew):
            yield song


def main():
    given = read_arguments()
    files = {places.work_folder_of(artist, title): file for file, artist, title in recordings(given.mp3s)}
    count = 0
    os.makedirs(places.WORK, exist_ok=True)
    for song in songs_to_do(given):
        if shutil.disk_usage(given.songs).free < LEAST_DISK:
            say("STOPPED: less than 25 GB of disk left")
            break
        if count >= given.limit:
            break
        count += 1
        try:
            if given.renew:
                song.renew()
            elif given.finish:
                song.add()
            else:
                song.make(files.get(song.work))
        except Exception as error:
            say(f"FAILED {song.name}: {error!r}"[:900])
            traceback.print_exc()
    say(f"finished this run, {count} songs")


if __name__ == "__main__":
    main()
