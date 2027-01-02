"""A last check of every "(from recording)" song in a folder: the length of its sound and chart, the loudness, and two hands at most.

    verify.py SONGS-FOLDER [--all]

It shows the songs that look wrong, or with --all every song."""

import collections
import configparser
import glob
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import converter  # noqa: F401, it has to come first
import mido

KICK = 74  # the lowest number that counts in the PART ELITE_DRUMS track
FEWEST_NOTES = 400


def seconds_of(path):
    command = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]
    return float(subprocess.run(command, capture_output=True, text=True, check=True).stdout)


def loudness_of(folder):
    """Of the band and the drums together (LUFS)"""
    command = ["ffmpeg", "-nostdin", "-hide_banner", "-i", folder + "/song.opus", "-i", folder + "/drums.opus"]
    command += ["-filter_complex", "amix=inputs=2:normalize=0,ebur128", "-f", "null", "-"]
    said = subprocess.run(command, capture_output=True, text=True, check=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+)", said)[-1])


def read_drums(midi):
    """-> how many notes there are, and how often three hands would be needed"""
    hands = collections.Counter()
    count = tick = 0
    for message in next(track for track in midi.tracks if track.name == "PART ELITE_DRUMS"):
        tick += message.time
        if message.type == "note_on" and message.velocity and message.note >= KICK:
            count += 1
            hands[tick] += message.note > KICK
    return count, sum(number > 2 for number in hands.values())


def verify(folder):
    """-> a line about the song, and whether something looks wrong"""
    band, drums = seconds_of(folder + "/song.opus"), seconds_of(folder + "/drums.opus")
    loudness = loudness_of(folder)
    midi = mido.MidiFile(folder + "/notes.mid")
    count, three_hands = read_drums(midi)
    description = configparser.ConfigParser(interpolation=None, strict=False)
    description.read(folder + "/song.ini", encoding="utf-8-sig")
    written = int(description["song"]["song_length"]) / 1000
    is_wrong = (
        abs(band - drums) > 1
        or abs(written - band) > 2
        or midi.length > band + 3
        or not -12.5 < loudness < -8
        or three_hands > 0
        or count < FEWEST_NOTES
    )
    line = (
        f"{os.path.basename(folder)[:50]:50} band {band:.0f} s, drums {drums:.0f} s, chart {midi.length:.0f} s, song.ini {written:.0f} s, "
        f"{loudness} LUFS, {count} notes, three hands {three_hands} times"
    )
    return line, is_wrong


def main():
    folders = sorted(glob.glob(glob.escape(sys.argv[1]) + "/* (from recording)"))
    wrong = 0
    with ThreadPoolExecutor(6) as workers:
        for line, is_wrong in workers.map(verify, folders):
            wrong += is_wrong
            if is_wrong or "--all" in sys.argv:
                print("! " if is_wrong else "  ", line)
    print(f"{len(folders)} songs checked, {wrong} look wrong")


if __name__ == "__main__":
    main()
