"""Turn every prepared song of a folder into a YARG song and check it. finish.py FOLDER [--follow] [--again]
Results in work/results.json. --follow keeps going while prepare.py runs."""
import sys, os, json, time, pickle, shutil, subprocess, traceback
from concurrent.futures import ProcessPoolExecutor
from prepare import songs
import rec2yarg as r
OUT = os.path.join(r.HERE, "..", "YARG Songs")

def one(f, artist, title):
    from report import check
    try:
        W = r.workdir(artist, title); raw = r.analyse(f, W)
        beats, bars, notes, st = r.transcribe(W, raw); st.pop("tom_hz", 0)
        pickle.dump(dict(beats=beats, bars=bars, notes=notes, stats=st), open(W + "/notes.pkl", "wb"))
        folder, warn = r.write_song(W, beats, bars, notes, artist, title, OUT)
        os.remove(W + "/mix.wav"); res = check(W)[1]; res["warn"] = warn
    except Exception as e:
        traceback.print_exc(); return f"{artist} - {title}", {"error": repr(e)}
    return f"{artist} - {title}", res

if __name__ == "__main__":
    P = os.path.join(r.HERE, "work", "results.json"); done = json.load(open(P)) if os.path.exists(P) and "--again" not in sys.argv else {}
    with ProcessPoolExecutor(3) as ex:
        while True:
            busy = subprocess.run(["pgrep", "-f", "prepare.py"], capture_output=True).returncode == 0
            todo = [s for s in songs(sys.argv[1]) if f"{s[1]} - {s[2]}" not in done and os.path.exists(r.workdir(s[1], s[2]) + "/ready")]
            for name, res in ex.map(one, *zip(*todo)) if todo else []:
                done[name] = res; json.dump(done, open(P, "w"), indent=1, default=float); print(name, res.get("error", "ok"), flush=True)
            if not todo and (not busy or "--follow" not in sys.argv): break
            if not todo: time.sleep(20)
