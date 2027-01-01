"""Reads what was played from YARG's replay files: every hit, when, on which drum and how hard."""
import struct, datetime
DRUM = {0: "kick", 3: "snare", 4: "hat", 5: "hat", 6: "hat", 7: "crash", 12: "crash", 8: "tom1", 9: "tom2", 10: "tom3", 11: "ride",
        100: "snare", 101: "tom1", 102: "tom2", 103: "tom3", 104: "hat", 105: "ride", 106: "crash"}
OPEN = 6
GM = {"kick": 36, "snare": 38, "hat": 42, "crash": 49, "ride": 51, "tom1": 50, "tom2": 47, "tom3": 43}


def header(b):
    if b[:8] != b"YAREPLAY": raise ValueError("not a YARG replay")
    p = 8 + 20 + 4; version = struct.unpack_from("<i", b, p)[0]; p += 8 + 20; out = []
    for _ in range(3):
        n = shift = 0
        while True:
            c = b[p]; p += 1; n |= (c & 127) << shift; shift += 7
            if c < 128: break
        out.append(b[p:p + n].decode("utf-8", "replace")); p += n
    p += 20; ticks = struct.unpack_from("<q", b, p)[0] & 0x3FFFFFFFFFFFFFFF; p += 8; speed = struct.unpack_from("<f", b, p)[0]
    return dict(title=out[0], artist=out[1], date=datetime.datetime(1, 1, 1) + datetime.timedelta(microseconds=ticks // 10), speed=speed, version=version)


def frames(b):
    """For each player the recorded inputs (time, action, value). They are found by their shape, so that changes elsewhere in the format don't matter."""
    out = []; p = 0; n = len(b)
    while (p := b.find(b"RPFM", p)) >= 0:
        best = None
        for q in range(p + 4, min(n - 4, p + 6000)):
            c = struct.unpack_from("<i", b, q)[0]
            if not 4 <= c < 300000 or q + 4 + c * 16 > n: continue
            T = [struct.unpack_from("<di", b, q + 4 + 16 * i) for i in range(min(c, 12))]
            if not (all(-10 < t < 7200 and 0 <= a < 300 for t, a in T) and all(x[0] <= y[0] + .05 for x, y in zip(T, T[1:])) and T[-1][0] > .01): continue
            R = [struct.unpack_from("<dif", b, q + 4 + 16 * i) for i in range(c)]
            if all(-10 < t < 7200 for t, _, _ in R) and all(x[0] <= y[0] + .05 for x, y in zip(R, R[1:])): best = R; p = q + 4 + 16 * c; break
        if best: out.append(best)
        else: p += 4
    return out


def drum_hits(rows):
    """[(time, drum, how hard 0-1)]. One hit of a kit comes in under several names at the same moment: counted once."""
    out = []; last = {}
    for t, a, v in rows:
        d = DRUM.get(a)
        if d is None or not v > .001 or v > 1.5: continue
        if t - last.get(d, -9) < .012: continue
        last[d] = t; out.append((t, d, float(v)))
    return out


def read(path):
    b = open(path, "rb").read(); h = header(b); best = max((drum_hits(f) for f in frames(b)), key=len, default=[]); return h, best
