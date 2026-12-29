#!/usr/bin/env python3
"""Convert a Guitar Pro file (.gp3/.gp4/.gp5/.gp/.gpx*) into a YARG / Clone Hero song folder.

The drum track becomes a pro-drums chart (notes.mid, PART DRUMS, Expert) and the full
Elite Drums part (PART ELITE_DRUMS, Expert): every cymbal, open/closed hi-hat, hi-hat pedal,
three toms, ghost notes and accents.
The other tracks become a backing track (song.ogg), rendered with macOS's built-in
General MIDI synth, so you only hear your own kit for the drum part.

Usage:
    .venv/bin/python gp2yarg.py "~/Desktop/GuitarPro/Some Song.gp" [--out "~/Desktop/python/YARG/YARG Songs"]

(*) .gpx (Guitar Pro 6) is not supported yet.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from fractions import Fraction

import mido

PPQ = 480
HERE = os.path.dirname(os.path.abspath(__file__))


# --------------------------------------------------------------------------- model

@dataclass
class Note:
    tick: int
    dur: int
    pitch: int
    vel: int = 100
    accent: bool = False
    ghost: bool = False


@dataclass
class Track:
    name: str
    is_drum: bool
    program: int = 0
    notes: list[Note] = field(default_factory=list)
    tom_pads: dict[int, int] | None = None     # GM tom -> Elite tom, if already decided


@dataclass
class Bar:
    num: int
    den: int
    repeat_open: bool = False
    repeat_plays: int = 0          # total times to play, 0 = no repeat close
    alts: frozenset = frozenset()   # alternate ending numbers this bar belongs to
    section: str | None = None


@dataclass
class Score:
    title: str
    artist: str
    bars: list[Bar]
    tracks: list[Track]
    tempos: list[tuple[int, float]]          # (tick, quarter-note bpm), ticks are in UNROLLED time
    sections: list[tuple[int, str]] = field(default_factory=list)
    timesigs: list[tuple[int, int, int]] = field(default_factory=list)
    end_tick: int = 0
    warnings: list[str] = field(default_factory=list)


def bar_len(b: Bar) -> int:
    return PPQ * 4 * b.num // b.den


def unroll(bars: list[Bar]) -> list[int]:
    """Return the play order of bar indices, expanding repeats and alternate endings."""
    order, i, rep_start, cur_pass = [], 0, 0, 1
    jumped = False
    while i < len(bars) and len(order) < 5000:
        b = bars[i]
        if b.repeat_open and not jumped:
            rep_start, cur_pass = i, 1
        jumped = False
        if b.alts and cur_pass not in b.alts:
            i += 1
            continue
        order.append(i)
        if b.repeat_plays and cur_pass < b.repeat_plays:
            cur_pass += 1
            i, jumped = rep_start, True
            continue
        i += 1
    return order


# --------------------------------------------------------------------------- GP3/4/5

def load_gp345(path: str) -> Score:
    import guitarpro
    from guitarpro.models import NoteType

    song = guitarpro.parse(path)
    bars = []
    for h in song.measureHeaders:
        alts = frozenset(n + 1 for n in range(8) if h.repeatAlternative & (1 << n))
        bars.append(Bar(h.timeSignature.numerator, h.timeSignature.denominator.value,
                        repeat_open=h.isRepeatOpen,
                        repeat_plays=(h.repeatClose + 1) if h.repeatClose > -1 else 0,
                        alts=alts,
                        section=h.marker.title if h.marker else None))
    order = unroll(bars)
    sc = Score(song.title or os.path.splitext(os.path.basename(path))[0], song.artist or "", bars, [], [])
    if any(h.direction or h.fromDirection for h in song.measureHeaders):
        sc.warnings.append("Score uses D.S./coda jumps, which are ignored (played straight through).")

    # bar start ticks in unrolled time
    starts, t = [], 0
    for bi in order:
        starts.append(t)
        t += bar_len(bars[bi])
    sc.end_tick = t

    sc.tempos.append((0, float(song.tempo)))
    tempo_marks: dict[tuple[int, int], float] = {}   # (bar index, offset ticks) -> bpm

    for gtrack in song.tracks:
        tr = Track(gtrack.name, gtrack.isPercussionTrack, gtrack.channel.instrument)
        tuning = {s.number: s.value for s in gtrack.strings}
        for pos, bi in enumerate(order):
            m = gtrack.measures[bi]
            hstart = m.header.start
            for voice in m.voices:
                for beat in voice.beats:
                    off = (beat.start - hstart) * PPQ // 960
                    mt = beat.effect.mixTableChange if beat.effect else None
                    if mt and mt.tempo and mt.tempo.value:
                        tempo_marks[(pos, off)] = float(mt.tempo.value)
                    dur = beat.duration.time * PPQ // 960
                    for n in beat.notes:
                        if n.type == NoteType.dead and not tr.is_drum:
                            continue
                        if n.type == NoteType.rest:
                            continue
                        pitch = n.value if tr.is_drum else tuning.get(n.string, 40) + n.value + gtrack.offset
                        tick = starts[pos] + off
                        if n.type == NoteType.tie and not tr.is_drum:
                            prev = next((x for x in reversed(tr.notes) if x.pitch == pitch), None)
                            if prev:
                                prev.dur = tick + dur - prev.tick
                            continue
                        if n.type == NoteType.tie:
                            continue
                        tr.notes.append(Note(tick, dur, pitch, max(1, min(127, n.velocity)),
                                             accent=n.effect.accentuatedNote or n.effect.heavyAccentuatedNote,
                                             ghost=n.effect.ghostNote))
        sc.tracks.append(tr)

    for (pos, off), bpm in sorted(tempo_marks.items()):
        sc.tempos.append((starts[pos] + off, bpm))
    _bar_meta(sc, order, starts)
    return sc


# --------------------------------------------------------------------------- GP7/8 (.gp)

NOTE_VALUES = {"Whole": 1, "Half": 2, "Quarter": 4, "Eighth": 8, "16th": 16,
               "32nd": 32, "64th": 64, "128th": 128}
STEPS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
ACC = {"": 0, "#": 1, "##": 2, "b": -1, "bb": -2}
TEMPO_UNIT = {1: Fraction(1, 2), 2: Fraction(1), 3: Fraction(3, 2), 4: Fraction(2), 5: Fraction(3)}


def _txt(e, path, default=""):
    v = e.findtext(path)
    return v.strip() if v is not None else default


def load_gpif(path: str) -> Score:
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("Content/score.gpif"))

    def index(tag, child):
        return {e.get("id"): e for e in root.find(tag).findall(child)}

    bars_x, voices_x = index("Bars", "Bar"), index("Voices", "Voice")
    beats_x, notes_x, rhythms_x = index("Beats", "Beat"), index("Notes", "Note"), index("Rhythms", "Rhythm")

    score_e = root.find("Score")
    title, artist = _txt(score_e, "Title"), _txt(score_e, "Artist")

    bars: list[Bar] = []
    mbar_bars: list[list[str]] = []
    for mb in root.find("MasterBars").findall("MasterBar"):
        num, den = (int(x) for x in _txt(mb, "Time", "4/4").split("/"))
        rep = mb.find("Repeat")
        alts = frozenset(int(x) for x in _txt(mb, "AlternateEndings").split()) if mb.find("AlternateEndings") is not None else frozenset()
        sec = mb.find("Section")
        sec_name = (_txt(sec, "Text") or _txt(sec, "Letter")) if sec is not None else None
        bars.append(Bar(num, den,
                        repeat_open=rep is not None and rep.get("start") == "true",
                        repeat_plays=int(rep.get("count", "2")) if rep is not None and rep.get("end") == "true" else 0,
                        alts=alts, section=sec_name or None))
        mbar_bars.append(_txt(mb, "Bars").split())
        if mb.find("Directions") is not None:
            pass
    order = unroll(bars)
    sc = Score(title or os.path.splitext(os.path.basename(path))[0], artist, bars, [], [])
    if root.find("MasterBars").find("MasterBar/Directions") is not None:
        sc.warnings.append("Score uses D.S./coda jumps, which are ignored (played straight through).")

    starts, t = [], 0
    for bi in order:
        starts.append(t)
        t += bar_len(bars[bi])
    sc.end_tick = t

    # tempo automations live on original bar numbers; place them at every play of that bar
    tempo_by_bar: dict[int, list[tuple[float, float]]] = {}
    for a in root.find("MasterTrack").iter("Automation"):
        if _txt(a, "Type") != "Tempo":
            continue
        val = _txt(a, "Value").split()
        bpm = float(val[0]) * float(TEMPO_UNIT.get(int(val[1]) if len(val) > 1 else 2, 1))
        tempo_by_bar.setdefault(int(_txt(a, "Bar", "0")), []).append((float(_txt(a, "Position", "0")), bpm))
    first = True
    for pos, bi in enumerate(order):
        for frac, bpm in tempo_by_bar.get(bi, []):
            sc.tempos.append((starts[pos] + int(frac * bar_len(bars[bi])), bpm))
            first = False
    if not sc.tempos or sc.tempos[0][0] != 0:
        sc.tempos.insert(0, (0, 120.0))

    def rhythm_ticks(rid: str) -> int:
        r = rhythms_x[rid]
        d = Fraction(PPQ * 4, NOTE_VALUES[_txt(r, "NoteValue", "Quarter")])
        dot = r.find("AugmentationDot")
        if dot is not None:
            n = int(dot.get("count", "1"))
            d = d * (2 - Fraction(1, 2 ** n))
        tup = r.find("PrimaryTuplet")
        if tup is not None:
            d = d * int(tup.get("den")) / int(tup.get("num"))
        return int(d)

    for ti, t_e in enumerate(root.find("Tracks").findall("Track")):
        iset = t_e.find("InstrumentSet")
        is_drum = iset is not None and _txt(iset, "Type") == "drumKit"
        prog_e = t_e.find("Sounds/Sound/MIDI/Program")
        tr = Track(_txt(t_e, "Name"), is_drum, int(prog_e.text) if prog_e is not None else 0)
        articulations = []
        if is_drum:
            for el in iset.iter("Element"):
                for ar in el.iter("Articulation"):
                    articulations.append(int(_txt(ar, "OutputMidiNumber", "38")))
        tuning, capo = [], 0
        for p in t_e.iter("Property"):
            if p.get("name") == "Tuning" and not tuning:
                tuning = [int(x) for x in _txt(p, "Pitches").split()]
            if p.get("name") == "CapoFret":
                capo = int(_txt(p, "Fret", "0"))
        transpose = int(_txt(t_e, "Transpose/Octave", "0")) * 12 + int(_txt(t_e, "Transpose/Chromatic", "0"))

        for pos, bi in enumerate(order):
            bar_e = bars_x[mbar_bars[bi][ti]]
            for vid in _txt(bar_e, "Voices").split():
                if vid == "-1":
                    continue
                off = 0
                for beid in _txt(voices_x[vid], "Beats").split():
                    be = beats_x[beid]
                    dur = rhythm_ticks(be.find("Rhythm").get("ref"))
                    if be.find("GraceNotes") is not None:
                        continue   # flams / grace notes take no time; skip them
                    for nid in _txt(be, "Notes").split():
                        n = notes_x[nid]
                        props = {p.get("name"): p for p in n.iter("Property")}
                        tie = n.find("Tie")
                        tied_dest = tie is not None and tie.get("destination") == "true"
                        if is_drum:
                            if tied_dest:
                                continue
                            ia = n.findtext("InstrumentArticulation")
                            if ia is not None and int(ia) < len(articulations):
                                pitch = articulations[int(ia)]
                            elif "Midi" in props:
                                pitch = int(_txt(props["Midi"], "Number"))
                            else:
                                continue
                        else:
                            if "Fret" in props and "String" in props and tuning:
                                s_i = int(_txt(props["String"], "String"))
                                pitch = tuning[s_i] + int(_txt(props["Fret"], "Fret")) + capo
                            elif "ConcertPitch" in props:
                                cp = props["ConcertPitch"].find("Pitch")
                                pitch = 12 * (int(_txt(cp, "Octave")) + 1) + STEPS[_txt(cp, "Step")] + ACC.get(_txt(cp, "Accidental"), 0)
                            elif "Midi" in props:
                                pitch = int(_txt(props["Midi"], "Number"))
                            else:
                                continue
                            # (Transpose is notation only; fret and concert pitch are already real pitch)
                            if "Muted" in props:
                                continue
                        tick = starts[pos] + off
                        if tied_dest and not is_drum:
                            prev = next((x for x in reversed(tr.notes) if x.pitch == pitch), None)
                            if prev:
                                prev.dur = tick + dur - prev.tick
                                continue
                        accent = n.find("Accent") is not None and _txt(n, "Accent") not in ("", "0")
                        tr.notes.append(Note(tick, dur, pitch, 100, accent=accent,
                                             ghost=n.find("AntiAccent") is not None))
                    off += dur
        sc.tracks.append(tr)

    _bar_meta(sc, order, starts)
    return sc


def _bar_meta(sc: Score, order, starts):
    last_ts = None
    for pos, bi in enumerate(order):
        b = sc.bars[bi]
        if (b.num, b.den) != last_ts:
            sc.timesigs.append((starts[pos], b.num, b.den))
            last_ts = (b.num, b.den)
        if b.section:
            sc.sections.append((starts[pos], b.section))


# --------------------------------------------------------------------------- drums -> pro drums

KICK, RED, YEL, BLU, GRN = 96, 97, 98, 99, 100
TOM_MARK = {YEL: 110, BLU: 111, GRN: 112}

# GM drum note -> (lane, is_cymbal). Pads not listed are ignored.
GM_TO_LANE = {
    35: (KICK, False), 36: (KICK, False),
    37: (RED, False), 38: (RED, False), 40: (RED, False), 39: (RED, False),
    42: (YEL, True), 46: (YEL, True), 26: (YEL, True),           # hi-hat
    51: (BLU, True), 53: (BLU, True), 59: (BLU, True),           # ride
    49: (GRN, True), 52: (GRN, True), 55: (GRN, True),           # crash, china, splash
    57: (GRN, True),                                             # crash 2 (all crashes are green, the ride is blue)
    48: (YEL, False), 50: (YEL, False),                          # high toms
    45: (BLU, False), 47: (BLU, False),                          # mid toms
    41: (GRN, False), 43: (GRN, False),                          # floor toms
}


def drum_hits(track: Track) -> dict[int, dict[int, bool]]:
    """tick -> {lane: is_cymbal}"""
    hits: dict[int, dict[int, bool]] = {}
    for n in sorted(track.notes, key=lambda n: n.tick):
        if n.pitch not in GM_TO_LANE:
            continue
        lane, cym = GM_TO_LANE[n.pitch]
        slot = hits.setdefault(n.tick, {})
        if lane in slot and slot[lane] != cym:
            # cymbal and tom want the same colour: move the tom to a free tom lane
            if not cym:
                for alt in (BLU, GRN, YEL):
                    if alt not in slot:
                        lane = alt
                        break
                else:
                    continue
            else:
                tom_lane = lane
                for alt in (BLU, GRN, YEL):
                    if alt not in slot:
                        slot[alt] = False
                        break
                slot[tom_lane] = True
                continue
        elif lane in slot:
            if cym:
                # two cymbals on one colour (e.g. hat + crash on green): spread out
                for alt in (GRN, BLU, YEL):
                    if alt not in slot:
                        lane = alt
                        break
                else:
                    continue
            else:
                continue
        slot[lane] = cym
    return hits


# --------------------------------------------------------------------------- drums -> elite drums

# Elite Drums (PART ELITE_DRUMS), Expert. Pad offsets from the difficulty start note (74).
ELITE_EXPERT = 74
E_PEDAL, E_KICK, E_SNARE, E_HAT, E_LCRASH, E_TOM1, E_TOM2, E_TOM3, E_RIDE, E_RCRASH = -2, 0, 1, 2, 3, 4, 5, 6, 7, 8
E_FLAM = 13
GHOST_VEL, ACCENT_VEL = 1, 127

# GM drum note -> Elite pad. Toms are handled by elite_tom_map.
GM_TO_ELITE = {
    35: E_KICK, 36: E_KICK,
    37: E_SNARE, 38: E_SNARE, 39: E_SNARE, 40: E_SNARE,          # side stick, snare, clap, electric snare
    42: E_HAT, 46: E_HAT, 26: E_HAT,                              # closed, open, half-open hi-hat
    44: E_PEDAL,                                                  # hi-hat pedal
    49: E_LCRASH, 55: E_LCRASH,                                   # crash 1, splash
    57: E_RCRASH, 52: E_RCRASH,                                   # crash 2, china
    51: E_RIDE, 59: E_RIDE, 53: E_RIDE,                           # ride, ride 2, ride bell
}
GM_TOMS = [50, 48, 47, 45, 43, 41]   # high to low
GM_NAMES = {0: "silent note 0", 31: "sticks", 54: "tambourine", 56: "cowbell", 39: "hand clap", 75: "claves",
            76: "woodblock", 77: "woodblock", 70: "maracas", 69: "cabasa", 81: "triangle"}
OPEN_HATS = {46, 26}


def elite_tom_map(pitches: set[int]) -> dict[int, int]:
    """Give the toms the song uses to Elite's three toms, high to low. A song with more than
    three toms has its extra toms merged with the nearest one."""
    used = [p for p in GM_TOMS if p in pitches]
    if len(used) <= 3:
        pads = {1: [E_TOM2], 2: [E_TOM1, E_TOM3], 3: [E_TOM1, E_TOM2, E_TOM3]}.get(len(used), [])
        return dict(zip(used, pads))
    # standard pairs: high (50, 48), mid (47, 45), floor (43, 41)
    return {50: E_TOM1, 48: E_TOM1, 47: E_TOM2, 45: E_TOM2, 43: E_TOM3, 41: E_TOM3}


def elite_hits(track: Track) -> list[tuple[int, int, int, bool]]:
    """(tick, pad offset, velocity, closed hat) for every Elite note, one per pad and tick."""
    toms = track.tom_pads or elite_tom_map({n.pitch for n in track.notes})
    out: dict[tuple[int, int], tuple[int, bool]] = {}
    for n in sorted(track.notes, key=lambda n: n.tick):
        pad = GM_TO_ELITE.get(n.pitch, toms.get(n.pitch))
        if pad is None:
            continue
        vel = GHOST_VEL if n.ghost else ACCENT_VEL if n.accent else 100
        closed = pad == E_HAT and n.pitch not in OPEN_HATS
        key = (n.tick, pad)
        if key in out:
            # two GM notes on one Elite pad: keep a closed hat over an open one
            closed = closed or out[key][1]
        out[key] = (vel, closed)
    return [(t, p, v, c) for (t, p), (v, c) in sorted(out.items())]


def write_elite_track(mid: mido.MidiFile, drums: Track, lead: int):
    t = mido.MidiTrack()
    t.append(mido.MetaMessage("track_name", name="PART ELITE_DRUMS", time=0))
    # Hi-hats are open unless a hat pedal note covers them; a velocity-1 pedal closes them without a stomp gem
    ev = []
    L = PPQ // 8
    hits = elite_hits(drums)
    stomps = {tick for tick, pad, _, _ in hits if pad == E_PEDAL}
    for tick, pad, vel, closed in hits:
        tick += lead
        if pad == E_PEDAL:
            continue
        ev.append((tick, 1, mido.Message("note_on", note=ELITE_EXPERT + pad, velocity=vel)))
        ev.append((tick + L, 0, mido.Message("note_off", note=ELITE_EXPERT + pad, velocity=0)))
        if closed and (tick - lead) not in stomps:
            ev.append((tick, 1, mido.Message("note_on", note=ELITE_EXPERT + E_PEDAL, velocity=GHOST_VEL)))
            ev.append((tick + 1, 0, mido.Message("note_off", note=ELITE_EXPERT + E_PEDAL, velocity=0)))
    for tick in stomps:
        tick += lead
        ev.append((tick, 1, mido.Message("note_on", note=ELITE_EXPERT + E_PEDAL, velocity=100)))
        ev.append((tick + L, 0, mido.Message("note_off", note=ELITE_EXPERT + E_PEDAL, velocity=0)))
    _emit(t, ev)
    mid.tracks.append(t)


# --------------------------------------------------------------------------- playability

CLOSED_HAT, PEDAL = 42, 44
HATS, RIDES, SPLASH = {42, 46, 26}, {51, 53, 59}, {55}
CRASHES, SNARES = {49, 57, 52}, {37, 38, 39, 40}
RUN = 8                       # this many evenly spaced pedal notes are a hi-hat groove, not foot work
MAX_ONE_HAND_RATE = 8.0       # hits per second one hand can keep up on the hi-hat (sixteenths at 120 bpm)


def make_playable(sc: Score, drums: Track):
    """Limit the drum part to two hands and two feet. Fan-made tabs often stack more than that."""
    toms = drums.tom_pads = elite_tom_map({n.pitch for n in drums.notes})
    by_tick: dict[int, list[Note]] = {}
    for n in drums.notes:
        by_tick.setdefault(n.tick, []).append(n)
    ticks = sorted(by_tick)

    def pad(n: Note):
        return GM_TO_ELITE.get(n.pitch, toms.get(n.pitch))

    def hands(notes: list[Note]) -> set[int]:
        return {pad(n) for n in notes} - {None, E_KICK, E_PEDAL}

    def having(notes: list[Note], pitches) -> list[Note]:
        return [n for n in notes if n.pitch in pitches]

    def drop(tick: int, gone: list[Note]):
        by_tick[tick] = [n for n in by_tick[tick] if not any(n is g for g in gone)]

    # The same cymbal written twice at once is one hit (closed hi-hats win over open ones, like in elite_hits)
    for t in ticks:
        for cymbal in (E_HAT, E_RIDE, E_LCRASH, E_RCRASH):
            same = sorted((n for n in by_tick[t] if pad(n) == cymbal), key=lambda n: n.pitch in OPEN_HATS)
            drop(t, same[1:])

    # A steady run of eighths or faster written on the hi-hat pedal is really the hi-hat groove
    pedals = [t for t in ticks if having(by_tick[t], {PEDAL})]
    grooves, run = set(), pedals[:1]
    for t in pedals[1:] + [None]:
        if t is not None and t - run[-1] <= PPQ // 2:
            run.append(t)
            continue
        if len(run) >= RUN:
            grooves.update(run)
        run = [t]
    if grooves and not any(n.pitch == CLOSED_HAT for n in drums.notes):
        grooves = set(pedals)       # the tab has no closed hi-hat at all, so the pedal is the hi-hat
    moved = 0
    for t in sorted(grooves):
        if len(hands(by_tick[t]) | {E_HAT}) <= 2:
            for n in having(by_tick[t], {PEDAL}):
                n.pitch = CLOSED_HAT
                moved += 1

    clashes = [t for t in ticks if len(hands(by_tick[t])) > 2]

    # Two time-keeping cymbals written on top of each other all song: keep one of them everywhere,
    # so the groove doesn't change between the beats that clash and the ones that don't
    for extra, main_part in ((SPLASH, HATS), (HATS, RIDES)):
        both = [t for t in ticks if having(by_tick[t], extra) and having(by_tick[t], main_part)]
        clashing = set(clashes) & set(both)
        if len(both) >= 16 and len(clashing) >= len(both) / 4:
            for t in both:
                drop(t, having(by_tick[t], extra))

    # Whatever still needs a third hand
    for t in clashes:
        while len(hands(by_tick[t])) > 2:
            notes = by_tick[t]
            tom = sorted(having(notes, GM_TOMS), key=lambda n: n.pitch)
            crash = having(notes, CRASHES)
            splash, hat, ride, snare = (having(notes, x) for x in (SPLASH, HATS, RIDES, SNARES))
            if len({pad(n) for n in tom}) > 1:
                gone = [n for n in tom if pad(n) != pad(tom[0])]      # keep the lowest tom
            elif splash and (crash or hat or ride):
                gone = splash
            elif len({pad(n) for n in crash}) > 1:
                gone = [n for n in crash if pad(n) != pad(crash[0])]
            elif hat and (crash or ride):
                gone = hat
            elif ride and crash:
                gone = ride
            elif tom and snare:
                gone = tom
            else:
                break
            drop(t, gone)

    # Fast hi-hat sixteenths are played with both hands, so the hand that hits the snare leaves the hi-hat
    fast = 0
    hats = [t for t in ticks if having(by_tick[t], HATS)]
    for before, t, after in zip(hats, hats[1:], hats[2:]):
        if having(by_tick[t], SNARES) and max(t - before, after - t) <= PPQ // 4:
            if 2 / (seconds_at(sc, after, 0) - seconds_at(sc, before, 0)) > MAX_ONE_HAND_RATE:
                drop(t, having(by_tick[t], HATS))
                fast += 1

    drums.notes = [n for t in ticks for n in by_tick[t]]
    if moved:
        sc.warnings.append(f"Moved a hi-hat part written for the foot to the hi-hat x{moved}.")
    if clashes:
        sc.warnings.append(f"Simplified moments that needed three or more hands x{len(clashes)}.")
    if fast:
        sc.warnings.append(f"Left out hi-hats under the snare in fast sixteenths x{fast}.")


# --------------------------------------------------------------------------- writers

def write_tempo_track(mid: mido.MidiFile, sc: Score, lead: int, name: str | None = None):
    t = mido.MidiTrack()
    # the lead-in bar uses the first tempo and time signature; everything else shifts with the notes
    events = [(tick + lead if tick else 0, 0, mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm))) for tick, bpm in sc.tempos]
    for tick, num, den in sc.timesigs:
        events.append((tick + lead if tick else 0, 1, mido.MetaMessage("time_signature", numerator=num, denominator=den)))
    if name:
        t.append(mido.MetaMessage("track_name", name=name, time=0))
    _emit(t, events)
    mid.tracks.append(t)


def _emit(track: mido.MidiTrack, events):
    events.sort(key=lambda e: (e[0], e[1]))
    last = 0
    for tick, _, msg in events:
        track.append(msg.copy(time=tick - last))
        last = tick
    track.append(mido.MetaMessage("end_of_track", time=0))


def write_chart(sc: Score, drums: Track, path: str, lead: int):
    mid = mido.MidiFile(ticks_per_beat=PPQ)
    write_tempo_track(mid, sc, lead, sc.title)

    t = mido.MidiTrack()
    t.append(mido.MetaMessage("track_name", name="PART DRUMS", time=0))
    ev = []
    L = PPQ // 8
    for tick, slot in drum_hits(drums).items():
        tick += lead
        for lane, cym in slot.items():
            ev.append((tick, 1, mido.Message("note_on", note=lane, velocity=100)))
            ev.append((tick + L, 0, mido.Message("note_off", note=lane, velocity=0)))
            if lane in TOM_MARK and not cym:
                m = TOM_MARK[lane]
                ev.append((tick, 1, mido.Message("note_on", note=m, velocity=100)))
                ev.append((tick + L, 0, mido.Message("note_off", note=m, velocity=0)))
    _emit(t, ev)
    mid.tracks.append(t)
    write_elite_track(mid, drums, lead)

    e = mido.MidiTrack()
    e.append(mido.MetaMessage("track_name", name="EVENTS", time=0))
    ev = [(lead + tick, 1, mido.MetaMessage("text", text=f"[section {re.sub(r'[^A-Za-z0-9 ]', '', name).strip().lower().replace(' ', '_')}]"))
          for tick, name in sc.sections]
    ev.append((lead + sc.end_tick, 2, mido.MetaMessage("text", text="[end]")))
    _emit(e, ev)
    mid.tracks.append(e)
    mid.save(path)


def write_backing_midi(sc: Score, tracks: list[Track], path: str, lead: int):
    mid = mido.MidiFile(ticks_per_beat=PPQ)
    write_tempo_track(mid, sc, lead)
    ch = 0
    for tr in tracks:
        if ch == 9:
            ch += 1
        if ch > 15:
            break
        t = mido.MidiTrack()
        t.append(mido.MetaMessage("track_name", name=tr.name, time=0))
        ev = [(0, 0, mido.Message("program_change", channel=ch, program=tr.program)),
              (0, 0, mido.Message("control_change", channel=ch, control=7, value=100))]
        for n in tr.notes:
            if not 0 <= n.pitch <= 127:
                continue
            ev.append((lead + n.tick, 2, mido.Message("note_on", channel=ch, note=n.pitch, velocity=min(127, n.vel))))
            ev.append((lead + n.tick + max(1, n.dur - 2), 1, mido.Message("note_off", channel=ch, note=n.pitch, velocity=0)))
        _emit(t, ev)
        mid.tracks.append(t)
        ch += 1
    mid.save(path)


def seconds_at(sc: Score, tick: int, lead: int) -> float:
    tempos = [(0, sc.tempos[0][1])] + [(t + lead, b) for t, b in sc.tempos]
    s, last_t, last_bpm = 0.0, 0, tempos[0][1]
    for t, bpm in tempos:
        if t > tick:
            break
        s += (t - last_t) / PPQ * 60 / last_bpm
        last_t, last_bpm = t, bpm
    return s + (tick - last_t) / PPQ * 60 / last_bpm


def render_audio(midi_path: str, out_file: str, seconds: float):
    renderer = os.path.join(HERE, "render_midi")
    src = os.path.join(HERE, "render_midi.swift")
    if not os.path.exists(renderer) or os.path.getmtime(renderer) < os.path.getmtime(src):
        subprocess.run(["swiftc", "-O", src, "-o", renderer], check=True)
    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, "song.caf")
        subprocess.run([renderer, midi_path, wav, f"{seconds + 3:.2f}"], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-c:a", "libopus", "-b:a", "160k", out_file], check=True)


def safe(s: str) -> str:
    return re.sub(r'[/:\\?*"<>|]', "-", s).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", default=os.path.expanduser("~/Desktop/python/YARG/YARG Songs"))
    ap.add_argument("--drum-track", help="name (or part of it) of the drum track, if there are several")
    ap.add_argument("--as-written", action="store_true", help="keep the tab's drum part as it is, even if it needs more than two hands")
    ap.add_argument("--no-audio", action="store_true")
    args = ap.parse_args()

    for f in args.files:
        f = os.path.expanduser(f)
        ext = os.path.splitext(f)[1].lower()
        if ext in (".gp3", ".gp4", ".gp5"):
            sc = load_gp345(f)
        elif ext == ".gp":
            sc = load_gpif(f)
        else:
            print(f"skip {f}: {ext} not supported yet")
            continue
        drums_all = [t for t in sc.tracks if t.is_drum and t.notes]
        if args.drum_track:
            drums_all = [t for t in drums_all if args.drum_track.lower() in t.name.lower()]
        if not drums_all:
            print(f"skip {f}: no drum track found")
            continue
        drums = max(drums_all, key=lambda t: len(t.notes))
        pitches = {n.pitch for n in drums.notes}
        if 54 in pitches and not pitches & {42, 46, 26}:
            # some tabs write the hi-hat part as tambourine; a kit plays it on the hi-hat
            for n in drums.notes:
                if n.pitch == 54:
                    n.pitch = 42
            sc.warnings.append("No hi-hat in the tab, so its tambourine part is played on the closed hi-hat.")
        dropped = {p: sum(1 for n in drums.notes if n.pitch == p) for p in pitches
                   if p not in GM_TO_ELITE and p not in GM_TOMS and p != 54}
        if dropped:
            sc.warnings.append("Left out notes with no drum on a kit: " +
                               ", ".join(f"{GM_NAMES.get(p, f'note {p}')} x{c}" for p, c in sorted(dropped.items())))
        if 54 in {n.pitch for n in drums.notes}:
            sc.warnings.append(f"Left out tambourine x{sum(1 for n in drums.notes if n.pitch == 54)} (the tab also has a hi-hat part).")
        if not args.as_written:
            make_playable(sc, drums)
        backing = [t for t in sc.tracks if not t.is_drum and t.notes and "not in" not in t.name.lower()]

        # Ultimate Guitar names its downloads "Artist - Title (ver 2 by someone)", which is more reliable
        # than the tags inside the tab (often empty, or the title of another song)
        m = re.match(r"^(.+?) - (.+?)(?: \(ver \d+[^)]*\))?(?: \(\d+\))?$", os.path.splitext(os.path.basename(f))[0])
        if m:
            sc.artist, sc.title = m.group(1).strip(), m.group(2).strip()
        artist = sc.artist or "Unknown"
        folder = os.path.join(args.out, safe(f"{artist} - {sc.title}"))
        os.makedirs(folder, exist_ok=True)
        lead = bar_len(sc.bars[0]) if sc.bars else PPQ * 4   # one empty bar before the song starts
        sc.end_tick += 0
        write_chart(sc, drums, os.path.join(folder, "notes.mid"), lead)
        length = seconds_at(sc, sc.end_tick + lead, lead)
        if not args.no_audio:
            bmid = os.path.join(folder, "backing.mid")
            write_backing_midi(sc, backing, bmid, lead)
            render_audio(bmid, os.path.join(folder, "song.opus"), length)
            os.remove(bmid)
        with open(os.path.join(folder, "song.ini"), "w") as fh:
            fh.write("[song]\n")
            fh.write(f"name = {sc.title}\nartist = {artist}\n")
            fh.write("charter = gp2yarg (from Guitar Pro tab)\n")
            fh.write("pro_drums = True\ndiff_drums = 3\ndiff_elite_drums = 3\ndiff_guitar = -1\ndiff_bass = -1\ndiff_keys = -1\n")
            fh.write(f"song_length = {int(length * 1000)}\ndelay = 0\n")
            fh.write("loading_phrase = Converted from a Guitar Pro tab. Backing audio is MIDI, drums are yours.\n")
        hits = drum_hits(drums)
        print(f"OK  {artist} - {sc.title}: drum track '{drums.name}', {sum(len(s) for s in hits.values())} drum notes, "
              f"{len(backing)} backing tracks, {length/60:.1f} min -> {folder}")
        for w in sc.warnings:
            print("    warning:", w)


if __name__ == "__main__":
    main()
