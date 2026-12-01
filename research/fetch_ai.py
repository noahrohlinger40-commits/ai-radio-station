"""AI-host baseline: NotebookLM-style two-host YouTube uploads. No captions have speaker labels, so we
transcribe locally (faster-whisper, word times) and split the two voices by pitch (numpy autocorrelation,
2-means). Voices are one lower, one higher. Rerun: python fetch_ai.py  (needs yt-dlp, ffmpeg)."""
import json, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "corpus", "notebooklm"); os.makedirs(OUT, exist_ok=True)
YT = os.path.join(os.path.dirname(sys.executable), "yt-dlp.exe")
VIDEOS = [("kKuPbptk6RQ", "Goal Encoding in LLMs"), ("Y8YI8O8FdSw", "GEO: Generative Engine Optimization"),
          ("KdhSopjKBcs", "Updates to the Gemini Notebook Deep Dive voices")]
SECS = 900  # first 15 minutes


def f0_track(y, sr=16000, fl=640, hop=320):
    """Crude f0 per 20ms hop via autocorrelation; 0 = unvoiced."""
    out = []
    lo, hi = sr // 330, sr // 70
    for i in range(0, len(y) - fl, hop):
        x = y[i:i + fl] - y[i:i + fl].mean()
        if np.sqrt((x ** 2).mean()) < 0.01: out.append(0); continue
        ac = np.correlate(x, x, "full")[fl - 1:]
        k = lo + int(np.argmax(ac[lo:hi]))
        out.append(sr / k if ac[k] > 0.45 * ac[0] else 0)
    return np.array(out)


def run(vid, title):
    dest = os.path.join(OUT, vid + ".json")
    if os.path.exists(dest): return
    wav = os.path.join(HERE, "work", vid + ".wav"); os.makedirs(os.path.dirname(wav), exist_ok=True)
    if not os.path.exists(wav):
        subprocess.run([YT, "-x", "--audio-format", "wav", "-o", wav[:-4] + ".%(ext)s",
                        "--postprocessor-args", f"-ar 16000 -ac 1 -t {SECS}", f"https://www.youtube.com/watch?v={vid}"], check=True)
    from faster_whisper import WhisperModel
    segs, _ = WhisperModel("base.en", device="cpu", compute_type="int8").transcribe(wav, word_timestamps=True)
    words = [(w.start, w.end, w.word.strip()) for s in segs for w in s.words]
    raw = np.frombuffer(subprocess.run(["ffmpeg", "-v", "quiet", "-i", wav, "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                                       capture_output=True).stdout, np.int16).astype(np.float32) / 32768
    f0 = f0_track(raw)
    pw = []
    for s, e, _ in words:
        v = f0[int(s * 50):int(e * 50) + 1]; v = v[v > 0]
        pw.append(np.median(v) if len(v) >= 3 else np.nan)
    pw = np.array(pw); ok = ~np.isnan(pw)
    c = np.percentile(pw[ok], [25, 75])
    for _ in range(20):  # 1D 2-means
        lab = np.abs(pw - c[0]) < np.abs(pw - c[1])
        c = [np.nanmean(pw[lab & ok]), np.nanmean(pw[~lab & ok])]
    lab = np.abs(pw - c[0]) < np.abs(pw - c[1]); lab[~ok] = False
    # fill unvoiced words with neighbour, then 5-word median filter against flicker
    idx = np.where(ok)[0]; cur = lab.copy()
    for i in range(len(words)):
        if not ok[i]: cur[i] = lab[idx[np.argmin(abs(idx - i))]]
    sm = np.array([np.round(cur[max(0, i - 2):i + 3].mean()) for i in range(len(cur))]).astype(bool)
    names = {True: "Host A (lower voice)", False: "Host B (higher voice)"} if c[0] < c[1] else {True: "Host B (higher voice)", False: "Host A (lower voice)"}
    turns = []
    for (s, e, w), l in zip(words, sm):
        sp = names[bool(l)]
        if turns and turns[-1]["speaker"] == sp: turns[-1]["text"] += " " + w
        else: turns.append({"speaker": sp, "text": w, "t": round(s, 1)})
    json.dump(dict(show="notebooklm", title=title, url=f"https://www.youtube.com/watch?v={vid}", date="", source="diarized",
                   pitch_centers_hz=[round(float(x)) for x in c], turns=turns), open(dest, "w", encoding="utf8"), ensure_ascii=False)
    print(vid, len(turns), "turns, pitch centers", [round(float(x)) for x in c])


if __name__ == "__main__":
    for v, t in VIDEOS: run(v, t)
