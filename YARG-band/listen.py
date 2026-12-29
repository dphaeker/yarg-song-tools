"""Slow part: listen to the separated tracks. listen.py WORKFOLDER notes|pitch|words|bassline   (each result is cached there)
notes: dettato's transcriber on bass, guitar, piano and other.  pitch: FCPE on the vocals.  words: Whisper on the vocals."""
import libs, sys, os, glob, pickle, numpy as np, soundfile as sf

def stem(W, name):
    return glob.glob(f"{glob.escape(W)}/stems/*({name})*")[0]

def load(W, name, sr):
    import soxr
    x, r = sf.read(stem(W, name), dtype="float32")
    return soxr.resample(x.mean(1), r, sr).astype(np.float32)

def notes(W):
    from dettato.transcriber import Transcriber
    t = Transcriber.from_pretrained("mps"); out = {}
    for s in ("bass", "guitar", "piano", "other"):
        maps, _ = t.run(load(W, s, 16000)); n = t.notes(maps); f = maps["frame"]
        out[s] = {k: n[k] for k in ("onset", "offset", "pitch", "conf")}; print(s, len(n["onset"]))
    return out

def pitch(W):
    import torch
    from torchfcpe import spawn_bundled_infer_model
    x = load(W, "vocals", 16000); m = spawn_bundled_infer_model("cpu"); out = []
    for i in range(0, len(x), 16000 * 30):                       # half a minute at a time
        a = x[i:i + 16000 * 30]; n = len(a) // 160
        if n < 20: break
        with torch.no_grad():
            f = m.infer(torch.from_numpy(a)[None, :, None], sr=16000, decoder_mode="local_argmax", threshold=.006, f0_min=70, f0_max=1000, interp_uv=False, output_interp_target_length=n)
        out.append(f.squeeze().numpy())
    f = np.concatenate(out); print("sung share", (f > 0).mean()); return f       # Hz every 10 ms, 0 = nothing sung

def words(W):
    import mlx_whisper
    r = mlx_whisper.transcribe(load(W, "vocals", 16000), path_or_hf_repo="mlx-community/whisper-large-v3-turbo", word_timestamps=True, condition_on_previous_text=False, hallucination_silence_threshold=2.0)
    w = [(x["word"].strip(), float(x["start"]), float(x["end"]), float(x["probability"])) for s in r["segments"] for x in s["words"]]
    print(len(w), "words, sure of", sum(x[3] > .5 for x in w)); return w

def bassline(W):
    """The bass plays one note at a time, so follow its pitch (pYIN), and measure how strongly it is plucked"""
    import librosa
    f, v, _ = librosa.pyin(load(W, "bass", 11025), fmin=29, fmax=260, sr=11025, frame_length=2048, hop_length=110, resolution=.2)
    o = librosa.onset.onset_strength(y=load(W, "bass", 22050), sr=22050, hop_length=220, n_mels=96, fmin=40, fmax=5000)
    return dict(midi=np.where(v, 69 + 12 * np.log2(np.maximum(f, 1) / 440), np.nan), pluck=o, fps=22050 / 220)

if __name__ == "__main__":
    W, what = sys.argv[1:3]; P = f"{W}/{what}_heard.pkl"
    if not os.path.exists(P): pickle.dump(globals()[what](W), open(P, "wb"))
