"""Build the speaker-labeled podcast corpus (stdlib only). Rerun: python fetch.py
Every source here publishes speaker names itself (no YouTube caption had labels).
Raw pages are cached in corpus/_raw; output: corpus/<show>/<id>.json + corpus/manifest.csv.
Analysis only; the corpus is gitignored and never published."""
import csv, html, json, os, re, time, urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus")
RAW = os.path.join(ROOT, "_raw")
WINDOW_WORDS = 3500  # ~22 min of speech (the 10-15 min close-read stretch is a subset)
SKIP_WORDS = 1500    # skip intro, follow-up and housekeeping
AD = re.compile(r"brought to you by|promo code|offer code|our sponsor|sponsored by|use the code|"
                r"go to \w+\.(com|fm|tv)|free trial|\bcode (twit|syntax)\b|thanks to .{0,40} for (sponsoring|supporting)", re.I)


def get(url, name):
    os.makedirs(RAW, exist_ok=True)
    p = os.path.join(RAW, name)
    if not os.path.exists(p):
        time.sleep(1.5)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research; analysis only)"})
        with urllib.request.urlopen(req, timeout=60) as r:
            open(p, "wb").write(r.read())
    return open(p, encoding="utf8", errors="replace").read()


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def secs(ts):
    n = [int(x) for x in ts.split(":")]
    return n[0] * 60 + n[1] if len(n) == 2 else n[0] * 3600 + n[1] * 60 + n[2]


# ---- parsers: each returns (meta, [(t_or_None, speaker, text)]) ----
def atp(n, date):
    h = get(f"https://catatp.fm/{date}/atp{n}.mp3/", f"atp{n}.html")
    title = clean(re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S).group(1)) if "<h1" in h else f"ATP {n}"
    segs = [(float(t), clean(s), clean(x)) for t, s, x in
            re.findall(r"currentTime = ([\d.]+);.*?<sup><em>(.*?)</em></sup>(.*?)</p>", h, re.S)]
    # diarizer tags overlap as "John, Casey" and cuts mid-sentence: continue the previous speaker if the sentence is open,
    # else take the first name; the overlap is kept as a flag in the text-free "ov" count (see stats.py)
    fixed, prev = [], None
    for t, sp, x in segs:
        if "," in sp:
            names = [a.strip() for a in sp.split(",")]
            sp = prev if prev in names and prev and not re.search(r"[.?!]$", fixed[-1][2]) else names[0]
            fixed.append((t, sp, x, True))
        else: fixed.append((t, sp, x, False))
        prev = sp
    segs = fixed
    return dict(title=f"ATP {n}: {title}", url=f"https://catatp.fm/{date}/atp{n}.mp3/", date=date.replace("/", "-"),
                source="diarized", id=f"atp{n}"), segs


def twit(slug, show_id, n):
    h = get(f"https://twit.tv/posts/transcripts/{slug}", f"twit_{slug}.html")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", h, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", re.sub(r"<(br|/p|/div)[^>]*>", "\n", t)))
    segs, cur = [], None
    for ln in t.splitlines():
        m = re.match(r"^\s*(\d+:\d\d(?::\d\d)?) - (.+?) \((\w[\w ]*)\)\s*$", ln)  # old style "00:27 - Name (Host)"
        m2 = re.match(r"^\s*(.+?) \[(\d+:\d\d(?::\d\d)?)\]:\s*$", ln)            # new style "Name [00:00:31]:"
        if m or m2:
            t0, nm = (m.group(1), m.group(2)) if m else (m2.group(2), m2.group(1))
            cur = [secs(t0), nm.strip(), ""]; segs.append(cur)
        elif cur and ln.strip():
            if re.match(r"^\s*(Hosts?:|Guests?:|Thanks for)", ln): cur = None
            else: cur[2] += " " + ln.strip()
    segs = [(a, b, c.strip()) for a, b, c in segs if c.strip()]
    d = re.search(r'datePublished"\s*:\s*"(\d{4}-\d\d-\d\d)', h)
    return dict(title=f"{show_id} {n} transcript", url=f"https://twit.tv/posts/transcripts/{slug}",
                date=d.group(1) if d else "", source="published", id=f"{show_id.lower().replace(' ', '')}{n}"), segs


def sn(n):
    h = get(f"https://www.grc.com/sn/sn-{n}.txt", f"sn{n}.txt")
    title = (re.search(r"TITLE:\s*(.+)", h) or [0, ""])[1].strip()
    date = (re.search(r"DATE:\s*(.+)", h) or [0, ""])[1].strip()
    body = h.split("DESCRIPTION:", 1)[-1]
    body = body[body.find("\n\n") + 2:] if "\n\n" in body else body
    segs = []
    for blk in re.split(r"\n\s*\n", body):
        m = re.match(r"^(STEVE|LEO|MIKAH|[A-Z][A-Z .]{2,20}):\s+(.*)", blk.strip(), re.S)
        if m: segs.append((None, m.group(1).title(), clean(m.group(2))))
        elif segs and blk.strip() and not blk.strip().startswith(("Copyright", "SERIES")):
            pass  # unlabeled paragraph (show-note chatter); skip
    return dict(title=f"Security Now {n}: {title}", url=f"https://www.grc.com/sn/sn-{n}.txt", date=date,
                source="published", id=f"sn{n}"), segs


def syntax(n, slug):
    u = f"https://syntax.fm/show/{n}/{slug}/transcript"
    h = get(u, f"syntax{n}.html")
    segs = [(secs(t), clean(s), clean(x)) for t, s, x in re.findall(
        r'class="button-nunya[^"]*">([\d:]+)</button>\s*<p class="speaker[^"]*">(.*?)</p>.*?<div class="text[^"]*"><p[^>]*>(.*?)</p>', h, re.S)]
    title = clean(re.search(r"<title>(.*?)</title>", h, re.S).group(1))
    return dict(title=f"Syntax {n}: {title}", url=u, date="", source="published", id=f"syntax{n}"), segs


def changelog(n):
    u = f"https://raw.githubusercontent.com/thechangelog/transcripts/master/friends/changelog--friends-{n}.md"
    h = get(u, f"cl{n}.md")
    segs = []
    for blk in h.split("\n\n"):
        m = re.match(r"^\*\*(.+?):\*\*\s*(.*)", blk.strip(), re.S)
        if m: segs.append((None, m.group(1), re.sub(r"\\\[(.*?)\\\]", r"[\1]", m.group(2)).replace("\n", " ").strip()))
    return dict(title=f"Changelog & Friends {n}", url=u, date="", source="published", id=f"friends{n}"), segs


def npr(story, slug_date, show="Indicator"):
    h = get(f"https://www.npr.org/transcripts/{story}", f"npr_{story}.html")
    title = clean(re.search(r'class="transcript"><a[^>]*>(.*?)</a>', h, re.S).group(1))
    segs = []
    for p in re.findall(r"<p>(.*?)(?=<p>|</div>)", h.split('class="transcript storytext"', 1)[-1], re.S):
        p = clean(p)
        m = re.match(r"^([A-Z][A-Z .'-]{2,30}):\s+(.*)", p)
        if m: segs.append((None, m.group(1).title(), m.group(2)))
    return dict(title=f"{show}: {title}", url=f"https://www.npr.org/transcripts/{story}", date=slug_date,
                source="published", id=f"npr{story[-7:]}"), segs


# ---- turns, windows ----
def to_turns(segs):
    out = []
    for seg in segs:
        t, s, x = seg[:3]; ov = len(seg) > 3 and seg[3]
        x = re.sub(r"\s+", " ", x).strip()
        if not x: continue
        if out and out[-1]["speaker"] == s:
            out[-1]["text"] += " " + x; out[-1]["ov"] = out[-1].get("ov", False) or ov
        else:
            out.append(dict(speaker=s, text=x, **({"t": t} if t is not None else {}), **({"ov": True} if ov else {})))
    return out


def window(turns, hosts=None):
    wc = [len(t["text"].split()) for t in turns]
    best = None
    for i in range(0, len(turns), 5):
        if sum(wc[:i]) < SKIP_WORDS: continue
        j, w = i, 0
        while j < len(turns) and w < WINDOW_WORDS: w += wc[j]; j += 1
        if w < WINDOW_WORDS * 0.8: break
        sub = turns[i:j]
        pen = sum(10 for t in sub if AD.search(t["text"])) + (sum(3 for t in sub if t["speaker"] not in hosts) if hosts else 0)
        if best is None or pen < best[0]: best = (pen, i, j)
        if pen == 0: break
    if best is None: return turns
    return turns[best[1]:best[2]]


def main():
    jobs = [("atp", "ATP", None, lambda: [atp(717, "2026/11/12"), atp(716, "2026/11/05"), atp(715, "2026/10/29")]),
            ("this-week-in-tech", "TWiT", None, lambda: [twit("week-tech-1110-transcript", "TWiT", 1110), twit("week-tech-1109-transcript", "TWiT", 1109), twit("week-tech-1107-transcript", "TWiT", 1107)]),
            ("intelligent-machines", "IM", IM_HOSTS, lambda: [twit(f"intelligent-machines-{n}-transcript", "IM", n) for n in (897, 896, 895)]),
            ("windows-weekly", "WW", WW_HOSTS, lambda: [twit(f"windows-weekly-{n}-transcript", "WW", n) for n in (1010, 1009, 1008)]),
            ("macbreak-weekly", "MBW", None, lambda: [twit(f"macbreak-weekly-{n}-transcript", "MBW", n) for n in (1050, 1049)]),
            ("security-now", "SN", None, lambda: [sn(n) for n in (1104, 1103, 1102)]),
            ("syntax", "Syntax", {"Wes Bos", "Scott Tolinski", "Guest 2"}, lambda: [syntax(n, s) for n, s in SYNTAX]),
            ("changelog-friends", "CF", {"Jerod Santo", "Adam Stacoviak"}, lambda: [changelog(n) for n in CHANGELOG]),
            ("the-indicator", "NPR", None, lambda: [npr(s, d) for s, d in NPR]),
            ("pop-culture-happy-hour", "PCHH", None, lambda: [npr(s, d, "Pop Culture Happy Hour") for s, d in PCHH])]
    rows = []
    for slug, name, hosts, fn in jobs:
        os.makedirs(os.path.join(ROOT, slug), exist_ok=True)
        for meta, segs in fn():
            turns = window(to_turns(segs), hosts)
            if len(turns) < 12:
                print("skip (too short)", meta["id"]); continue
            rec = dict(show=slug, title=meta["title"], url=meta["url"], date=meta["date"], source=meta["source"], turns=turns)
            json.dump(rec, open(os.path.join(ROOT, slug, meta["id"] + ".json"), "w", encoding="utf8"), ensure_ascii=False)
            rows.append([slug, meta["id"], meta["title"], meta["url"], meta["date"], meta["source"], len(turns),
                         sum(len(t["text"].split()) for t in turns), len({t["speaker"] for t in turns})])
            print(slug, meta["id"], len(turns), "turns")
    # AI baseline files (fetch_ai.py) are listed too
    for f in sorted(os.listdir(ROOT)):
        d = os.path.join(ROOT, f)
        if f == "_raw" or not os.path.isdir(d) or f in {r[0] for r in rows}: continue
        for fn in sorted(os.listdir(d)):
            r = json.load(open(os.path.join(d, fn), encoding="utf8"))
            rows.append([f, fn[:-5], r["title"], r["url"], r["date"], r["source"], len(r["turns"]),
                         sum(len(t["text"].split()) for t in r["turns"]), len({t["speaker"] for t in r["turns"]})])
    with open(os.path.join(ROOT, "manifest.csv"), "w", newline="", encoding="utf8") as f:
        w = csv.writer(f); w.writerow(["show", "id", "title", "url", "date", "source", "turns", "words", "speakers"]); w.writerows(rows)


# Edit these lists to change episodes. Syntax: host-only / news-style recent episodes. Changelog: Jerod+Adam episodes.
SYNTAX = [(1051, "mourning-the-death-of-code"), (1047, "adobe-has-a-big-problem"), (1054, "reddit-closing-it-s-doors")]
CHANGELOG = [122, 117, 115, 120]
NPR = [("nx-s1-6039338", "2026-11-13"), ("nx-s1-6035794", "2026-11-11")]
PCHH = [("nx-s1-6042902", "2026-11-17"), ("nx-s1-6036752", "2026-11-12"), ("nx-s1-6043854", "2026-11-18")]
IM_HOSTS = {"Leo Laporte", "Paris Martineau", "Jeff Jarvis", "Benito Gonzalez", "Fr. Robert Ballecer, SJ"}
WW_HOSTS = {"Paul Thurrott", "Leo Laporte", "Richard Campbell", "Mikah Sargent"}

if __name__ == "__main__":
    main()
