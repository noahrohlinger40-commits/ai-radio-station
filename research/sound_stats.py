"""Timing and delivery stats for a two-host audio clip (real show, NotebookLM, or our own station output).
Usage: python sound_stats.py FILE [FILE...] [--start S] [--dur D] [--model small.en]
Results merge into work/sound_stats.json under the file's base name. Needs ffmpeg on PATH, numpy, faster-whisper.
Method: whisper word times (fillers kept via initial_prompt) -> per-word median f0 (f0_track from fetch_ai.py)
-> 1D 2-means into two voices -> turns -> stats. Crude on purpose; see LIMITS in the report."""
import json, os, re, subprocess, sys
import numpy as np
from fetch_ai import f0_track

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "work", "sound_stats.json")
PROMPT = "Um, uh, yeah, mm-hm, right, like, you know."
FILLED = re.compile(r"^(u+m+|u+h+|e+r+m*|h+m+|m+m+|ah+m*)$")      # um uh er erm hmm mm
BACK = re.compile(r"^(mm+-?h+m+|m+h+m+|uh-?huh|uh-?uh|huh)$")       # mm-hm, mhm, uh-huh
SR = 16000


def load(path, start, dur):
    cmd = ["ffmpeg", "-v", "quiet", "-ss", str(start)] + (["-t", str(dur)] if dur else []) + \
          ["-i", path, "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.int16).astype(np.float32) / 32768


def ebur128(path, start, dur):
    cmd = ["ffmpeg", "-nostats", "-ss", str(start)] + (["-t", str(dur)] if dur else []) + \
          ["-i", path, "-af", "ebur128", "-f", "null", "-"]
    err = subprocess.run(cmd, capture_output=True, text=True).stderr.split("Summary:")[-1]
    g = lambda k: float(re.search(k + r":\s+(-?[\d.]+)", err).group(1))
    return g("I"), g("LRA")


def pct(a, q): return float(np.percentile(a, q)) if len(a) else None


def split_voices(pw, ok):
    """1D 2-means on per-word median f0. Returns labels (True = lower voice), centers, separation D."""
    c = np.percentile(pw[ok], [25, 75])
    for _ in range(30):
        lab = np.abs(pw - c[0]) < np.abs(pw - c[1])
        c = [np.nanmean(pw[lab & ok]), np.nanmean(pw[~lab & ok])]
    lab = np.abs(pw - c[0]) < np.abs(pw - c[1])
    lo, hi = np.log2(pw[ok & lab]), np.log2(pw[ok & ~lab])
    # Ashman's D on log-f0: > 2 means the two groups barely overlap
    D = np.sqrt(2) * abs(lo.mean() - hi.mean()) / np.sqrt(lo.var() + hi.var())
    if c[0] > c[1]: lab = ~lab; c = c[::-1]   # make True the lower-pitched group
    return lab, c, float(D), float(min(lab[ok].mean(), 1 - lab[ok].mean()))


def measure(path, start=0, dur=300, model="small.en"):
    y = load(path, start, dur)
    total = len(y) / SR
    from faster_whisper import WhisperModel
    segs, _ = WhisperModel(model, device="cpu", compute_type="int8").transcribe(
        y, word_timestamps=True, initial_prompt=PROMPT, condition_on_previous_text=False, vad_filter=False)
    words = [(w.start, w.end, w.word.strip()) for s in segs for w in s.words]
    f0 = f0_track(y)
    pw = np.array([np.median(v[v > 0]) if (v := f0[int(s * 50):int(e * 50) + 1]).size and (v > 0).sum() >= 3 else np.nan
                   for s, e, _ in words])
    ok = ~np.isnan(pw)
    lab, c, D, minor = split_voices(pw, ok)
    res = dict(file=os.path.basename(path), start_s=start, clip_s=round(total, 1), n_words=len(words),
               pitch_centers_hz=[round(float(x)) for x in c], split_D=round(D, 2), minor_share=round(minor, 2))
    res["split_ok"] = bool(D >= 2.0 and minor >= 0.15)
    # ponytail: fills unvoiced words from the nearest voiced word, then 5-word median filter (same as fetch_ai)
    idx = np.where(ok)[0]
    cur = np.array([lab[i] if ok[i] else lab[idx[np.argmin(abs(idx - i))]] for i in range(len(words))])
    sm = np.array([np.round(cur[max(0, i - 2):i + 3].mean()) for i in range(len(cur))]).astype(bool)
    # turns: runs of one speaker; speaker 0 = lower voice
    turns = []   # [spk, start, end, n_words]
    for (s, e, _), l in zip(words, sm):
        spk = 0 if l else 1
        if turns and turns[-1][0] == spk: turns[-1][2] = e; turns[-1][3] += 1
        else: turns.append([spk, s, e, 1])
    mins = total / 60
    # whisper stretches word ends into silence, so re-snap turn edges and find pauses by energy:
    # 10 ms hop, active = within 35 dB of the clip's 95th-percentile frame level
    H = SR // 100
    fdb = np.array([20 * np.log10(max(np.sqrt((y[i:i + 2 * H] ** 2).mean()), 1e-6)) for i in range(0, len(y) - 2 * H, H)])
    act = fdb > np.percentile(fdb, 95) - 35
    pauses = 0
    for t in turns:
        a, b = max(int((t[1] - .03) * 100), 0), min(int((t[2] + .03) * 100) + 1, len(act))   # trim inward, +-30 ms slack
        on = np.where(act[a:b])[0]
        if len(on): t[1], t[2] = (a + on[0]) / 100, (a + on[-1] + 1) / 100
        run = 0
        for v in act[int(t[1] * 100):int(t[2] * 100)]:      # in-turn silent runs over 250 ms
            run = 0 if v else run + 1
            pauses += run == 26
    gaps = np.array([b[1] - a[2] for a, b in zip(turns, turns[1:])])
    res["turns"] = len(turns)
    res["turn_gap_ms"] = dict(n=len(gaps), median=round(pct(gaps, 50) * 1000), p10=round(pct(gaps, 10) * 1000),
                              p90=round(pct(gaps, 90) * 1000), under200=round(float((gaps < .2).mean()), 2),
                              over700=round(float((gaps > .7).mean()), 2), negative=round(float((gaps < 0).mean()), 2)) if len(gaps) else None
    res["short_turns_per_min"] = round(sum(t[3] <= 3 for t in turns) / mins, 1)
    toks = [re.sub(r"[^a-z'-]", "", w.lower()) for _, _, w in words]
    res["filled_pauses_per_100w"] = round(100 * sum(bool(FILLED.match(t)) for t in toks) / max(len(toks), 1), 2)
    res["backchannel_per_100w"] = round(100 * sum(bool(BACK.match(t)) for t in toks) / max(len(toks), 1), 2)
    res["inturn_pauses_over250ms_per_min"] = round(pauses / mins, 1)
    # per speaker
    spk_of = np.where(sm, 0, 1)
    res["speakers"] = {}
    for k, name in ((0, "lower"), (1, "higher")):
        tt = [t for t in turns if t[0] == k]
        talk = sum(t[2] - t[1] for t in tt)
        semis = []
        for (s, e, _), sp in zip(words, spk_of):
            if sp == k:
                v = f0[int(s * 50):int(e * 50) + 1]; semis += list(12 * np.log2(v[v > 0] / 100))
        semis = np.array(semis)
        res["speakers"][name] = dict(words=sum(t[3] for t in tt), talk_s=round(talk, 1),
                                     wpm=round(sum(t[3] for t in tt) / (talk / 60), 1) if talk else None,
                                     pitch_span_st_p5_p95=round(pct(semis, 95) - pct(semis, 5), 1) if len(semis) > 20 else None,
                                     pitch_sd_st=round(float(semis.std()), 2) if len(semis) > 20 else None,
                                     median_f0_hz=round(float(100 * 2 ** (np.median(semis) / 12))) if len(semis) else None)
    # noise floor: dBFS of inactive frames inside silent runs >= 150 ms (30 ms trimmed each side)
    rms, i = [], 0
    while i < len(act):
        if act[i]: i += 1; continue
        j = i
        while j < len(act) and not act[j]: j += 1
        if j - i >= 15: rms += list(fdb[i + 3:j - 3])
        i = j
    res["gap_noise_dbfs"] = dict(n_windows=len(rms), median=round(pct(rms, 50), 1), p10=round(pct(rms, 10), 1)) if rms else None
    res["gap_noise_kind"] = None if not rms else ("digital silence" if pct(rms, 50) <= -100 else
                                                  "room tone/bed" if pct(rms, 50) > -70 else "very quiet")
    res["lufs_integrated"], res["lra_lu"] = ebur128(path, start, dur)
    return res


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("files", nargs="+")
    ap.add_argument("--start", type=float, default=0); ap.add_argument("--dur", type=float, default=0)
    ap.add_argument("--model", default="small.en"); ap.add_argument("--name")
    o = ap.parse_args()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    db = json.load(open(OUT, encoding="utf8")) if os.path.exists(OUT) else {}
    for f in o.files:
        r = measure(f, o.start, o.dur or None, o.model)
        db[o.name or os.path.splitext(os.path.basename(f))[0]] = r
        json.dump(db, open(OUT, "w", encoding="utf8"), indent=1)
        print(json.dumps(r))
