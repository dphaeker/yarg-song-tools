"""One recording -> a YARG song with drums, guitar, bass, keys and vocals, and Real Guitar and Bass charts.
fullband.py "song.mp3" --artist "Artist" --title "Title" [--out FOLDER]
Runs the drum converter first (../YARG-recordings), then listens to the other instruments. Slow results are kept in that
converter's work folder, so a second run is quick."""
import libs, sys, os, argparse, subprocess, time
import rec2yarg as r, gp2yarg as g
ap = argparse.ArgumentParser(); ap.add_argument("audio"); ap.add_argument("--artist", required=True); ap.add_argument("--title", required=True)
ap.add_argument("--out", default=os.path.join(libs.HERE, "..", "YARG Songs")); a = ap.parse_args(); t0 = time.time()
folder = os.path.join(a.out, g.safe(f"{a.artist} - {a.title}"))
if os.path.isdir(folder) and libs.edited(folder):
    sys.exit("This song was changed in the chart editor, and making it again would undo that. Use another --title, or move its folder out of ../YARG-studio/backups first.")
if os.path.isdir(folder) and not libs.ours(folder): sys.exit(f"{folder} is there already and wasn't made by this program. Use another --title or --out.")
quiet = dict(stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
def run(cmd, what):
    p = subprocess.run(cmd, **quiet)
    if p.returncode: sys.exit(f"{what} failed:\n" + p.stdout[-3000:])
    print(f"{time.time() - t0:4.0f} s  {what}", flush=True)
rec = os.path.join(libs.REC, ".venv", "bin", "python"); W = r.workdir(a.artist, a.title); only = os.path.join(W, "drums only"); drums = os.path.join(only, g.safe(f"{a.artist} - {a.title} (from recording)"))
run([rec, os.path.join(libs.REC, "rec2yarg.py"), a.audio, "--artist", a.artist, "--title", a.title, "--out", only], "drums")
import glob
if len(glob.glob(glob.escape(W) + "/stems/*(vocals)*")) == 0:       # converted earlier, and the separated tracks were cleaned up since
    run([os.path.join(os.path.dirname(rec), "audio-separator"), W + "/mix.wav", "-m", "BS-Roformer-SW.ckpt", "--model_file_dir", os.path.join(libs.REC, "models"),
         "--output_dir", W + "/stems", "--output_format", "WAV", "--log_level", "error"], "separated the instruments")
P = [(k, subprocess.Popen([sys.executable, os.path.join(libs.HERE, "listen.py"), W, k], **quiet)) for k in ("notes", "pitch", "words", "bassline")]
bad = []
for k, p in P:
    out = p.communicate()[0]
    if p.returncode: bad.append(f"{k}: {out[-1500:]}")
if bad: sys.exit("listening failed:\n" + "\n".join(bad))
print(f"{time.time() - t0:4.0f} s  listened to guitar, bass, keys and vocals", flush=True)
import band, fingering
built = band.build(W)
band.make(W, a.artist, a.title, folder, drums, "", built); fingering.make(W, folder, built)
import shutil; shutil.rmtree(only)
print(f"{time.time() - t0:4.0f} s  written: {folder}")
