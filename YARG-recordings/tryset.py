"""tryset.py OUT [NAME=value ...] [work names]: re-chart songs with other settings into OUT/, leaving work/ alone (for tabcheck.py OUT)."""
import sys, os, pickle
from concurrent.futures import ProcessPoolExecutor
import rec2yarg as R
DEF = "billyidol-dancingwithmyself billyidol-rebelyell billyidol-whitewedding bryanadams-summerof69 cheaptrick-surrender davidbowie-heroes foofighters-everlong foofighters-myhero greenday-americanidiot vanhalen-youreallygotme".split()
def one(a):
    W, out, st = a
    for k, v in st: setattr(R, k, eval(v))
    b, bars, n, s = R.transcribe("work/" + W, pickle.load(open(f"work/{W}/raw.pkl", "rb"))); pickle.dump(dict(beats=b, bars=bars, notes=n, stats=s), open(f"{out}/{W}.pkl", "wb"))
    return W, s.get("tom_pairs", 0)
if __name__ == "__main__":
    out = sys.argv[1]; os.makedirs(out, exist_ok=True); st = [a.split("=") for a in sys.argv[2:] if "=" in a]; names = [a for a in sys.argv[2:] if "=" not in a] or DEF
    with ProcessPoolExecutor(5) as ex: print("tom pairs", dict(ex.map(one, [(w, out, st) for w in names])))
