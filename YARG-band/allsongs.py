"""Full band versions of every "(from recording)" song that doesn't have one yet. Safe to stop and start again.
    allsongs.py "YARG Songs" MP3-FOLDER [--limit N] [--only TEXT] [--first TEXT,TEXT] [--part 0/2]      makes and adds the songs, about 5 minutes each
    allsongs.py "YARG Songs" MP3-FOLDER --renew                                 writes the vocals and bass of the added songs again, after a change here
    allsongs.py "YARG Songs" MP3-FOLDER --finish                                only adds songs that were made but not added, with the vocals and bass written again
Uses the MP3 if it lines up with the song's drums, otherwise the song's own audio. The existing songs aren't changed.
What was heard is kept in work/, so the vocals and bass can be written again in seconds after a change."""
import libs, sys, os, glob, argparse, subprocess, time, shutil, configparser, traceback, contextlib
import numpy as np, soundfile as sf
import rec2yarg as r, gp2yarg as g, band, fingering
LOG = os.path.join(libs.HERE, "work", "allsongs.log"); REC = os.path.join(libs.REC, ".venv", "bin")

def say(text):
    print(text, flush=True); open(LOG, "a").write(time.strftime("%H:%M:%S ") + text + "\n")

def off_by(mix, drums):
    """-> milliseconds between the drums and the same drums in the mix, and how alike they are"""
    m, rate = sf.read(mix, dtype="float32"); d, _ = sf.read(drums, dtype="float32"); found = []
    for part in (.25, .5, .75):
        a = int(part * min(len(m), len(d))); x, y = (z[a:a + 20 * rate].mean(1) for z in (m, d)); n = 2 ** 21
        c = np.fft.irfft(np.fft.rfft(x, n) * np.conj(np.fft.rfft(y, n))); k = int(np.argmax(c)); like = c[k] / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-9)
        found.append(((k - n if k > n // 2 else k) * 1000 / rate, like))
    return max(found, key=lambda f: f[1])

def ff(*args): subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

def make_mix(W, song, mp3):
    mix = W + "/mix.wav"
    if mp3:
        ff("-i", mp3, "-ar", "44100", "-ac", "2", mix); ms, like = off_by(mix, W + "/drums.flac")
        if abs(ms) < 5 and like > .1: return "MP3"
    ff("-i", song + "/song.opus", "-i", song + "/drums.opus", "-filter_complex", "amix=inputs=2:normalize=0,volume=0.7", "-ar", "44100", "-ac", "2", mix)
    ms, like = off_by(mix, W + "/drums.flac")
    if abs(ms) > 8: raise ValueError(f"the audio is {ms:.0f} ms away from the drums")
    return "song's own audio"

def listen(song, artist, title, mp3, out):
    t = time.time(); done = r.workdir(artist, title); W = os.path.join(libs.HERE, "work", os.path.basename(done)); os.makedirs(W + "/stems", exist_ok=True)
    shutil.copy(done + "/notes.pkl", W); drums = W + "/drums.flac"
    if os.path.islink(drums): os.remove(drums)
    if not os.path.exists(drums): os.symlink(next(f for f in (done + "/drums.flac", done + "/drums.wav") if os.path.exists(f)), drums)   # read by what's in it, not by its name
    kind = make_mix(W, song, mp3)
    if len(glob.glob(glob.escape(W) + "/stems/*(vocals)*")) == 0:
        subprocess.run([REC + "/audio-separator", W + "/mix.wav", "-m", "BS-Roformer-SW.ckpt", "--model_file_dir", libs.REC + "/models", "--output_dir", W + "/stems", "--output_format", "WAV", "--log_level", "error"], check=True, capture_output=True)
    t1 = time.time(); P = [(k, subprocess.Popen([sys.executable, libs.HERE + "/listen.py", W, k], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)) for k in ("notes", "pitch", "words", "bassline")]
    for k, p in P:
        text = p.communicate()[0]
        if p.returncode: raise RuntimeError(f"{k}: {text[-600:]}")
    t2 = time.time(); name = os.path.basename(out); new = W + "/" + name; shutil.rmtree(new, ignore_errors=True)
    built = band.build(W); band.make(W, artist, title, new, song, "full band", built); fingering.make(W, new, built); open(W + "/ready", "w").close()
    shutil.rmtree(W + "/stems"); os.remove(W + "/mix.wav")                     # made here, and quick to make again
    say(f"HEARD {name} | from the {kind} | separating {t1 - t:.0f} s, listening {t2 - t1:.0f} s, sound {time.time() - t2:.0f} s"); finish(song, artist, title, mp3, out)

def finish(song, artist, title, mp3, out):
    W = os.path.join(libs.HERE, "work", os.path.basename(r.workdir(artist, title))); new = W + "/" + os.path.basename(out)
    band.renew_vocals(W, new); band.renew_bass(W, new)
    check = subprocess.run([sys.executable, libs.HERE + "/check.py", new, W], capture_output=True, text=True).stdout.strip().split("\n")[-1]
    if not check.startswith("OK"): raise ValueError("check: " + check)
    if os.path.exists(out): raise ValueError("the song is there already")
    subprocess.run(["cp", "-cR", new, out], check=True); say(f"ADDED {os.path.basename(out)}")

def renew(name, artist, title, out):
    """The vocals and bass of a song that was added before, written again after a change here"""
    if libs.edited(out): return say(f"KEPT {os.path.basename(out)}, it was changed in the chart editor")
    W = os.path.join(libs.HERE, "work", os.path.basename(r.workdir(artist, title))); new = W + "/" + os.path.basename(out); band.renew_vocals(W, new); n = band.renew_bass(W, new)
    check = subprocess.run([sys.executable, libs.HERE + "/check.py", new, W], capture_output=True, text=True).stdout.strip().split("\n")[-1]
    if not check.startswith("OK"): raise ValueError("check: " + check)
    for f in ("notes.mid", "realguitar-tab.json"):
        if os.path.exists(new + "/" + f): shutil.copyfile(new + "/" + f, out + "/" + f)
    say(f"RENEWED {os.path.basename(out)}, {n} bass notes")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("songs"); ap.add_argument("mp3s"); ap.add_argument("--limit", type=int, default=999); ap.add_argument("--only", default=""); ap.add_argument("--first", default=""); ap.add_argument("--part", default="0/1"); ap.add_argument("--finish", action="store_true"); ap.add_argument("--renew", action="store_true"); ap.add_argument("--source", help="where the \"(from recording)\" songs are, if not in the first folder"); a = ap.parse_args()
    mp3s = {os.path.basename(r.workdir(*os.path.basename(f)[:-4].split(" - ", 1))): f for f in glob.glob(glob.escape(os.path.expanduser(a.mp3s)) + "/* - *.mp3")}; n = 0
    k, parts = map(int, a.part.split("/"))
    kind = "(full band)" if a.renew else "(from recording)"
    for song in sorted(glob.glob(glob.escape(a.songs if a.renew else a.source or a.songs) + "/*" + kind), key=lambda x: (not any(f and f in x for f in a.first.split(",")), x))[k::parts]:
        name = os.path.basename(song)[:-len(kind)]; out = os.path.join(a.songs, name + "(full band)")
        if a.only not in song: continue
        if not a.renew and glob.glob(glob.escape(os.path.join(a.songs, name)) + "(full band*)"): continue
        ini = configparser.ConfigParser(interpolation=None, strict=False); ini.read(song + "/song.ini", encoding="utf-8-sig"); s = ini[ini.sections()[0]]
        artist, title = s["artist"], s["name"].replace(" " + kind, "")
        if shutil.disk_usage(a.songs).free < 25e9: say("STOPPED: less than 25 GB of disk left"); break
        if n >= a.limit: break
        if os.path.exists(os.path.join(libs.HERE, "work", os.path.basename(r.workdir(artist, title)), "ready")) != (a.finish or a.renew): continue
        n += 1
        try: renew(song, artist, title, out) if a.renew else (finish if a.finish else listen)(song, artist, title, mp3s.get(os.path.basename(r.workdir(artist, title))), out)
        except Exception as e: say(f"FAILED {os.path.basename(song)}: {e!r}"[:900]); traceback.print_exc()
    say(f"finished this run, {n} songs")
