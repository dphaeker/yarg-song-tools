"""The drums of a finished full band song written again after a change to the drum converter. Everything else in the chart stays.
    newdrums.py "YARG Songs/SONG (full band)" WORK-NAME OUT-FOLDER [--from BAR]     --from: keep the drums before this bar as they are
OUT-FOLDER gets a whole copy of the song; the song itself isn't changed."""
import libs, sys, os, shutil, pickle, configparser, tempfile, mido
import rec2yarg as r, gp2yarg as g

def drum_chart(d):
    """-> the MIDI file rec2yarg writes for these notes, without the sound"""
    keep = r.loud, r.sf, r.subprocess; tmp = tempfile.mkdtemp(); made = []
    class Stop(Exception): pass
    def write(sc, dr, path, *a): made.append(path); real(sc, dr, path, *a); raise Stop
    real = g.write_chart; g.write_chart = write
    try: r.write_song("", d["beats"], d["bars"], d["notes"], "x", "x", tmp)
    except Stop: return mido.MidiFile(made[0])
    finally: g.write_chart = real; shutil.rmtree(tmp, ignore_errors=True)

def absolute(track):
    t = 0; out = []
    for m in track: t += m.time; out.append((t, m))
    return out

def tempo(m): return [(t, x.type, getattr(x, "tempo", None), getattr(x, "numerator", None)) for t, x in absolute(m.tracks[0]) if x.type in ("set_tempo", "time_signature")]

def bar_tick(m, bar):
    sig = [(t, 4 * m.ticks_per_beat * x.numerator // x.denominator) for t, x in absolute(m.tracks[0]) if x.type == "time_signature"]; t = 0
    for _ in range(bar - 1): t += [l for a, l in sig if a <= t][-1]
    return t

def merge(old, new, cut):
    """The old track up to tick `cut`, the new one from there"""
    text = [(t, m) for t, m in absolute(old) if m.is_meta and m.type != "end_of_track" or m.type == "sysex"]; pick = lambda track, ok: [n for n in notes(track) if ok(n[0])]
    ev = [(t, 0, m) for t, m in text]
    for t, l, n, v in pick(old, lambda t: t < cut) + pick(new, lambda t: t >= cut): ev += [(t, 2, mido.Message("note_on", note=n, velocity=v)), (t + l, 1, mido.Message("note_off", note=n, velocity=0))]
    out = mido.MidiTrack(); last = 0
    for t, _, m in sorted(ev, key=lambda e: e[:2]): out.append(m.copy(time=t - last)); last = t
    out.append(mido.MetaMessage("end_of_track", time=1)); return out

def notes(track):
    on = {}; out = []
    for t, m in absolute(track):
        if m.type not in ("note_on", "note_off"): continue
        if m.note in on: a, v = on.pop(m.note); out.append((a, t - a, m.note, v))
        if m.type == "note_on" and m.velocity: on[m.note] = (t, m.velocity)
    return out

def renew(song, d, out, first=1):
    m = mido.MidiFile(song + "/notes.mid"); new = drum_chart(d); assert m.ticks_per_beat == new.ticks_per_beat and tempo(m) == tempo(new), "the beats of the two charts differ"
    cut = bar_tick(m, first); N = {t.name: t for t in new.tracks}
    for i, t in enumerate(m.tracks):
        if t.name in ("PART DRUMS", "PART ELITE_DRUMS"): m.tracks[i] = merge(t, N[t.name], cut)
    if os.path.abspath(out) != os.path.abspath(song): shutil.copytree(song, out)
    m.save(out + "/notes.mid")

if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]; first = int(a.pop(a.index(sys.argv[sys.argv.index("--from") + 1]))) if "--from" in sys.argv else 1
    W = libs.REC + "/work/" + a[1]; b, bars, n, s = r.transcribe(W, pickle.load(open(W + "/raw.pkl", "rb")))
    renew(a[0], dict(beats=b, bars=bars, notes=n), a[2], first)
