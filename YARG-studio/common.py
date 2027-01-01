"""Shared by course.py, gapsongs.py and grade.py: sounds, writing song folders, the "you play alone" marks."""
import os, sys, json, subprocess
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); BASE = os.path.dirname(HERE)
SONGS = os.environ.get("YARG_SONGS", BASE + "/YARG Songs"); SR = 48000
sys.path.insert(0, BASE + "/YARG-drums")
import gp2yarg as g, mido
PPQ = g.PPQ
ALONE, TOGETHER, OWN_CLICK = "play_alone", "play_together", "own_click"      # marks that YARG dev v14 and later understand


def click(high):
    t = np.arange(int(.035 * SR)) / SR
    return (np.sin(2 * np.pi * (1760 if high else 1175) * t) * np.exp(-t * 130) * (.75 if high else .5)).astype(np.float32)


def pluck(midi, dur, level=.3, bright=3.):
    t = np.arange(int(dur * SR)) / SR; f = 440 * 2 ** ((midi - 69) / 12)
    x = sum(np.sin(2 * np.pi * f * k * t) * np.exp(-t * (1.5 + k * bright)) / k for k in range(1, 7))
    x[:96] *= np.linspace(0, 1, 96); m = min(len(x), 480); x[-m:] *= np.linspace(1, 0, m)
    return (level * x).astype(np.float32)


def put(track, t, sound):
    i = int(round(t * SR)); m = min(len(sound), len(track) - i)
    if i >= 0 and m > 0: track[i:i + m] += sound[:m]


def opus(x, path, rate="96k"):
    x = np.asarray(x, np.float32); ch = 1 if x.ndim == 1 else x.shape[1]
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", str(ch), "-i", "-", "-c:a", "libopus", "-b:a", rate, path],
                   input=x.tobytes(), check=True)


def decode(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], check=True, capture_output=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2)


def ini(folder, **k):
    d = dict(pro_drums=True, diff_drums=2, diff_elite_drums=2, diff_guitar=-1, diff_bass=-1, diff_keys=-1, diff_vocals=-1, delay=0); d.update(k)
    with open(folder + "/song.ini", "w") as f: f.write("[song]\n" + "".join(f"{a} = {b}\n" for a, b in d.items()))


def add_marks(midi, marks):
    """marks: [(tick, text)] into the EVENTS track of an open midi file"""
    t = next(t for t in midi.tracks if t.name == "EVENTS"); now = 0; ev = []
    for m in t:
        now += m.time
        if m.type not in ("track_name", "end_of_track"): ev.append((now, 1, m))
    new = mido.MidiTrack([mido.MetaMessage("track_name", name="EVENTS", time=0)])
    g._emit(new, ev + [(a, 0, mido.MetaMessage("text", text=f"[{b}]")) for a, b in marks])
    midi.tracks[midi.tracks.index(t)] = new


def info(folder, **k):
    """course.json: what grade.py needs to know. Times in seconds of the song."""
    json.dump(k, open(folder + "/course.json", "w"))
