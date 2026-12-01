"""Measure the study clips: download 5 min (from 2:00) of each real episode, measure, delete the audio.
Study only: the real shows' audio is never kept. Run: python run_sound_stats.py  (log: work/run_sound_stats.log)"""
import glob, json, os, subprocess, sys
from sound_stats import measure, OUT

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = os.path.join(HERE, "work", "real_audio"); os.makedirs(TMP, exist_ok=True)
YT = os.path.join(os.path.dirname(sys.executable), "yt-dlp.exe")
CLIPS = {"securitynow": "HWYxNVugkCA", "wanshow": "FQOnMUBN7_o", "pivot": "tOuwekM4o6k", "hardfork": "u_k8pJ2I9S4",
         "cortex": "9trmNs5i2eY", "upgrade": "W6dfIc7YtjM", "armchair": "DKAZWp9lYB0", "sysk": "8FSdO57I-jI",
         "notebooklm": "kKuPbptk6RQ"}
START, DUR = 120, 300

if __name__ == "__main__":
    db = json.load(open(OUT, encoding="utf8")) if os.path.exists(OUT) else {}
    for name, vid in CLIPS.items():
        if name in db: continue
        base = os.path.join(TMP, name)
        try:
            subprocess.run([YT, "-q", "-f", "ba", "-x", "--audio-format", "wav", "--download-sections", f"*{START}-{START + DUR}",
                            "--postprocessor-args", "-ar 16000 -ac 1", "-o", base + ".%(ext)s",
                            f"https://www.youtube.com/watch?v={vid}"], check=True)
            f = glob.glob(base + ".*")[0]
            r = measure(f, 0, None); r.update(show=name, video=vid, start_s=START)
            db[name] = r; json.dump(db, open(OUT, "w", encoding="utf8"), indent=1)
            print(name, "ok", r["split_ok"], flush=True)
        except Exception as e:
            print(name, "FAILED", e, flush=True)
        finally:
            for g in glob.glob(base + ".*"): os.remove(g)
    print("left in real_audio:", os.listdir(TMP), flush=True)
