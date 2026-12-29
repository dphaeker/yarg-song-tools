"""Slow part for a whole folder of "Artist - Title.mp3": separate and analyse. Safe to stop and start again.
    prepare.py FOLDER [part/parts] [--limit N]"""
import glob, os, sys, time, traceback, logging, shutil
import rec2yarg as r
HAVE = {"David Bowie - Heroes", "Foo Fighters - Everlong", "T. Rex - Bang a Gong (Get It On)", "Van Halen - Dance the Night Away", "Led Zeppelin - Rock and Roll"}

def songs(folder):
    for f in sorted(glob.glob(glob.escape(os.path.expanduser(folder)) + "/*.mp3")):
        n = os.path.basename(f)[:-4]
        if n not in HAVE:
            artist, title = n.split(" - ", 1); yield f, artist, title

if __name__ == "__main__":
    from audio_separator.separator import Separator
    loaded = {}
    def separate(src, model, out):
        if model not in loaded:
            loaded[model] = Separator(output_dir=out, output_format="WAV", log_level=logging.ERROR, model_file_dir=os.path.join(r.HERE, "models")); loaded[model].load_model(model)
        s = loaded[model]; s.output_dir = out; s.model_instance.output_dir = out; os.makedirs(out, exist_ok=True); s.separate(src)
    r.separate = separate
    k, n = map(int, (sys.argv[2] if len(sys.argv) > 2 else "0/1").split("/"))
    first = ["White Lion - Radar Love", "ZZ Top - La Grange", "Stray Cats - Rock This Town", "Steely Dan - My Old School", "Sweet - Ballroom Blitz", "Steely Dan - Babylon Sisters"]
    todo = sorted(songs(sys.argv[1]), key=lambda x: (f"{x[1]} - {x[2]}" not in first))
    for f, artist, title in todo[k::n]:
        W = r.workdir(artist, title); t = time.time()
        if os.path.exists(W + "/ready"): continue
        if shutil.disk_usage(r.HERE).free < 15e9: sys.exit("stopping: less than 15 GB of disk left")
        try:
            r.analyse(f, W); r.pack(W); open(W + "/ready", "w").close(); print(f"READY {time.time()-t:.0f}s {artist} - {title}", flush=True)
        except Exception as e:
            print(f"FAILED {artist} - {title}: {e!r}", flush=True); traceback.print_exc()
