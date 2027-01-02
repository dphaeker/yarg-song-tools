"""Writes the drums of a finished full band song again after a change to the drum converter. Everything else in the chart stays.

    newdrums.py SONG-FOLDER WORKNAME OUT-FOLDER [--from BAR]

OUT-FOLDER becomes a copy of the whole song with the new drums; the song itself isn't changed.
--from keeps the drums before that bar as they are, for a song that was partly corrected by hand."""

import argparse
import os
import shutil
import tempfile

import converter
import mido
from songmaker import places
from songmaker.drums.song import drum_score
from songmaker.drums.transcribe import transcribe
from songmaker.songfile.chart import write_chart
from songmaker.songfile.playable import make_playable

DRUM_TRACKS = ("PART DRUMS", "PART ELITE_DRUMS")


def drum_chart(beats, bars, notes):
    """-> the MIDI file that the converter writes for these notes"""
    score, drums = drum_score(beats, bars, notes, "", "")
    make_playable(score, drums)
    with tempfile.TemporaryDirectory() as folder:
        write_chart(score, drums, folder + "/notes.mid", 0)
        return mido.MidiFile(folder + "/notes.mid")


def with_ticks(track):
    tick = 0
    for message in track:
        tick += message.time
        yield tick, message


def tempo_of(midi):
    return [
        (tick, message.type, getattr(message, "tempo", None), getattr(message, "numerator", None))
        for tick, message in with_ticks(midi.tracks[0])
        if message.type in ("set_tempo", "time_signature")
    ]


def tick_of_bar(midi, bar):
    """bar: counted from 1"""
    lengths = [
        (tick, 4 * midi.ticks_per_beat * message.numerator // message.denominator)
        for tick, message in with_ticks(midi.tracks[0])
        if message.type == "time_signature"
    ]
    tick = 0
    for _ in range(bar - 1):
        tick += [length for since, length in lengths if since <= tick][-1]
    return tick


def notes_of(track):
    """-> [(start, length, number, strength)]"""
    held = {}
    notes = []
    for tick, message in with_ticks(track):
        if message.type not in ("note_on", "note_off"):
            continue
        if message.note in held:
            start, strength = held.pop(message.note)
            notes.append((start, tick - start, message.note, strength))
        if message.type == "note_on" and message.velocity:
            held[message.note] = (tick, message.velocity)
    return notes


def merge(old, new, cut):
    """-> the old track up to the tick `cut`, and the new one from there. Names and texts come from the old one"""
    events = [
        (tick, 0, message)
        for tick, message in with_ticks(old)
        if (message.is_meta and message.type != "end_of_track") or message.type == "sysex"
    ]
    kept = [note for note in notes_of(old) if note[0] < cut]
    added = [note for note in notes_of(new) if note[0] >= cut]
    for start, length, number, strength in kept + added:
        events.append((start, 2, mido.Message("note_on", note=number, velocity=strength)))
        events.append((start + length, 1, mido.Message("note_off", note=number, velocity=0)))
    track = mido.MidiTrack()
    last = 0
    for tick, _, message in sorted(events, key=lambda event: event[:2]):
        track.append(message.copy(time=tick - last))
        last = tick
    track.append(mido.MetaMessage("end_of_track", time=1))
    return track


def renew(song, beats, bars, notes, out, first_bar):
    midi = mido.MidiFile(song + "/notes.mid")
    new = drum_chart(beats, bars, notes)
    assert midi.ticks_per_beat == new.ticks_per_beat and tempo_of(midi) == tempo_of(new), "The beats of the two charts differ"
    cut = tick_of_bar(midi, first_bar)
    new_tracks = {track.name: track for track in new.tracks}
    for number, track in enumerate(midi.tracks):
        if track.name in DRUM_TRACKS:
            midi.tracks[number] = merge(track, new_tracks[track.name], cut)
    shutil.copytree(song, out)
    midi.save(out + "/notes.mid")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("song")
    parser.add_argument("work_name")
    parser.add_argument("out")
    parser.add_argument("--from", type=int, default=1, dest="first_bar")
    given = parser.parse_args()
    work = os.path.join(places.WORK, given.work_name)
    beats, bars, notes, _ = transcribe(work, converter.analysed(work))
    renew(given.song, beats, bars, notes, given.out, given.first_bar)


if __name__ == "__main__":
    main()
