"""Turn a station recording plus its captions into a captioned short video (Reels / LinkedIn). Needs ffmpeg on PATH.

Record: python clip.py record 600 clips/today   (the running station: station.mp3 + captions.json from what /now shows)
Make:   python clip.py make <audio> <captions.json> <out.mp4> [--start S] [--secs 60] [--size 1080x1920] [--bg image.png]
       captions.json = [{"start": 0.0, "end": 4.2, "name": "Skye", "text": "..."}, ...] in seconds from the audio's start
Check: python clip.py demo
"""
import argparse, json, subprocess, sys, tempfile, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from station import STATION_NAME

FONT = "Segoe UI"
# ASS colors are &HBBGGRR: Skye warm orange, Dex cool blue, anyone else white
COLORS = {"Skye": "&H47B3FF&", "Dex": "&HFFC05B&"}
WHITE = "&HFFFFFF&"


def stamp(t):  # ASS time h:mm:ss.cc
    c = round(t * 100)
    return f"{c // 360000}:{c // 6000 % 60:02d}:{c // 100 % 60:02d}.{c % 100:02d}"


def fit(text, width, height):
    """Biggest font size (px) whose wrapped text fits in width x height. Rough Segoe UI average: 0.52 em per char."""
    for size in range(96, 35, -4):
        lines = -(-len(text) * size * 0.52 // width) + 1  # +1: ragged wrap wastes a line
        if lines * size * 1.2 <= height:
            return size
    return 36  # ponytail: a 50-word line fits at 40+; longer text gets 36 and may overflow, split the caption instead


def build_ass(caps, start, secs, w, h):
    tall = h / w > 1.5  # 9:16: keep clear of Instagram's UI (top ~200, bottom ~250)
    top, bottom = (200, 250) if tall else (90, 90)
    side = 70
    wave_h = 260 if tall else 200
    text_top, text_bot = top + 120, h - bottom - wave_h - 40
    cy = (text_top + text_bot) // 2
    out = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,"
        "ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
        f"Style: Cap,{FONT},60,{WHITE},{WHITE},&H000000&,&H000000&,1,0,0,0,100,100,0,0,1,3,0,5,{side},{side},0,1",
        f"Style: Top,{FONT},40,&HCCCCCC&,&HCCCCCC&,&H000000&,&H000000&,1,0,0,0,100,100,6,0,1,2,0,8,{side},{side},0,1",
        "", "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text",
        f"Dialogue: 0,{stamp(0)},{stamp(secs)},Top,,0,0,0,,{{\\pos({w // 2},{top})}}{STATION_NAME.upper()}",
    ]
    for c in caps:
        s, e = max(c["start"] - start, 0), min(c["end"] - start, secs)
        if e <= s:
            continue
        # no braces/backslashes/newlines from the caption may reach ASS as override codes
        text = " ".join(str(c["text"]).replace("{", "(").replace("}", ")").replace("\\", "/").split())
        size = fit(text, w - 2 * side, text_bot - text_top - 90)  # 90 px for the name line
        name = str(c["name"])
        out.append(
            f"Dialogue: 0,{stamp(s)},{stamp(e)},Cap,,0,0,0,,{{\\an5\\pos({w // 2},{cy})\\fs{size}}}"
            f"{{\\c{COLORS.get(name, WHITE)}\\fs56}}{name.upper()}\\N{{\\c{WHITE}\\fs{size}}}{text}"
        )
    return "\n".join(out) + "\n", wave_h, h - bottom - wave_h


def make(audio, caps_file, out, start=0.0, secs=60.0, size="1080x1920", bg=None):
    w, h = map(int, size.lower().split("x"))
    caps = json.loads(Path(caps_file).read_text(encoding="utf-8"))
    ass, wave_h, wave_y = build_ass(caps, start, secs, w, h)
    out = str(Path(out).resolve())
    audio = str(Path(audio).resolve())
    bg_in = ["-loop", "1", "-framerate", "30", "-i", str(Path(bg).resolve())] if bg else \
            ["-f", "lavfi", "-i", f"color=c=0x12151c:s={w}x{h}:r=30"]
    # Background scaled to cover and darkened so text stays readable; plain dark color if no image.
    base = f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},eq=brightness=-0.35,fps=30[bg]" if bg else "[0:v]null[bg]"
    graph = (f"{base};[1:a]asplit[a1][a2];"
             f"[a2]volume=4,showwaves=scale=sqrt:s={w - 140}x{wave_h}:mode=cline:draw=full:colors=0xEDEDED:rate=30,format=rgba[wv];"
             f"[bg][wv]overlay=70:{wave_y}:shortest=1,subtitles=c.ass,format=yuv420p[v]")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "c.ass").write_text(ass, encoding="utf-8")
        # cwd = temp dir so the filter gets the bare name c.ass: no Windows drive-colon escaping needed
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *bg_in, "-ss", str(start), "-t", str(secs), "-i", audio,
                            "-filter_complex", graph, "-map", "[v]", "-map", "[a1]", "-t", str(secs),
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", "-preset", "medium", "-crf", "20",
                            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out],
                           cwd=tmp, capture_output=True, text=True)
    if r.returncode:
        sys.exit("ffmpeg failed:\n" + r.stderr[-1500:])
    return out


def record(secs, out_dir, url="http://127.0.0.1:8080"):
    """Record the running station for secs: station.mp3, and captions.json placed on the recording's clock from /now."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rec = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-i", url + "/stream", "-t", str(secs), "-c", "copy",
                            str(out / "station.mp3")], stdin=subprocess.DEVNULL)
    t0, shown, caps = time.time(), [], []
    while rec.poll() is None:
        try:
            d = json.load(urllib.request.urlopen(url + "/now", timeout=5))
        except Exception:
            d = {"lines": shown, "since": 0}
        now = time.time() - t0
        if d["lines"] != shown:  # the station moved on: close the last line, place the new story's lines
            if caps and "end" not in caps[-1]:
                caps[-1]["end"] = now
            begin = now - d["since"]  # when this item started, on the recording's clock
            caps += [{"start": begin + l["at"], "name": l["who"], "text": l["text"]} for l in d["lines"]]
            for a, b in zip(caps, caps[1:]):
                a.setdefault("end", b["start"])
            shown = d["lines"]
        time.sleep(1)  # ponytail: 1 s polling, so a story's last line ends up to 1 s late
    if caps:
        caps[-1].setdefault("end", time.time() - t0)
    (out / "captions.json").write_text(json.dumps(caps, indent=1), encoding="utf-8")
    return out / "station.mp3", out / "captions.json"


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,duration,pix_fmt",
                        "-show_entries", "format=duration", "-of", "json", path], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def demo():
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=330:duration=6",
                        str(t / "tone.wav")], check=True)
        caps = [{"start": 0, "end": 3, "name": "Skye", "text": "Wait, so the whole chip is made of light instead of electricity? That sounds like a magic trick."},
                {"start": 3, "end": 6, "name": "Dex", "text": "It is a light-based processor. Whether it ships is a different story, and I am not holding my breath."}]
        (t / "caps.json").write_text(json.dumps(caps), encoding="utf-8")
        out = make(t / "tone.wav", t / "caps.json", t / "out.mp4", secs=6)
        info = probe(out)
        kinds = sorted(s["codec_type"] for s in info["streams"])
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        assert Path(out).stat().st_size > 0 and kinds == ["audio", "video"], kinds
        assert abs(float(info["format"]["duration"]) - 6) < 0.5, info["format"]
        assert (v["width"], v["height"], v["pix_fmt"]) == (1080, 1920, "yuv420p"), v
        keep = Path(sys.argv[2]) if len(sys.argv) > 2 else None  # optional: python clip.py demo <copy.mp4>
        if keep:
            keep.write_bytes(Path(out).read_bytes())
        # record: a fake station streams the tone in real time and shows two caption lines for its first 3 s
        mp3 = t / "tone.mp3"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(t / "tone.wav"), str(mp3)], check=True)
        began, lines = time.time(), [{"who": "Skye", "text": "One.", "at": 0.5}, {"who": "Dex", "text": "Two.", "at": 1.5}]

        class Fake(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                if self.path == "/now":
                    gone = time.time() - began
                    return self.wfile.write(json.dumps({"lines": lines if gone < 3 else [], "since": gone}).encode())
                data = mp3.read_bytes()
                try:
                    for i in range(0, len(data), len(data) // 12):
                        self.wfile.write(data[i:i + len(data) // 12])
                        time.sleep(0.4)
                except OSError:
                    pass  # the recorder hangs up once it has its seconds
        fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=fake.serve_forever, daemon=True).start()
        audio, caps_file = record(4, t / "rec", f"http://127.0.0.1:{fake.server_address[1]}")
        fake.shutdown()
        got = json.loads(caps_file.read_text(encoding="utf-8"))
        assert [c["name"] for c in got] == ["Skye", "Dex"] and audio.stat().st_size > 1000, got
        assert abs(got[0]["start"] - 0.5) < 1 and got[0]["end"] == got[1]["start"] and 2.5 < got[1]["end"] < 5, got
    print("clip demo ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("audio"); m.add_argument("captions"); m.add_argument("out")
    m.add_argument("--start", type=float, default=0.0)
    m.add_argument("--secs", type=float, default=60.0)
    m.add_argument("--size", default="1080x1920")
    m.add_argument("--bg")
    r = sub.add_parser("record")
    r.add_argument("secs", type=float); r.add_argument("out_dir")
    r.add_argument("--url", default="http://127.0.0.1:8080")
    sub.add_parser("demo").add_argument("keep", nargs="?")
    a = ap.parse_args()
    if a.cmd == "demo":
        demo()
    elif a.cmd == "record":
        print(*record(a.secs, a.out_dir, a.url))
    else:
        print(make(a.audio, a.captions, a.out, a.start, a.secs, a.size, a.bg))
