"""Chart one work folder without writing the song: chart.py WORK..."""
import sys, pickle, rec2yarg as r
for W in sys.argv[1:]:
    raw = pickle.load(open(W + "/raw.pkl", "rb")); b, bars, n, st = r.transcribe(W, raw); st.pop("tom_hz", 0)
    pickle.dump(dict(beats=b, bars=bars, notes=n, stats=st), open(W + "/notes.pkl", "wb"))
