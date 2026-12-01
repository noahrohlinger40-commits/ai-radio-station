"""Interaction stats per show, pooled, and for our station samples -> stats.md (stdlib only). Rerun: python stats.py"""
import glob, json, os, re, statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
STOP = set("""the a an and or but if so to of in on at for with from by as is are was were be been being it its this that these those
i you he she we they me him her us them my your our their not no yes do does did done have has had will would can could should may might
just like really very about what which who whom when where why how there here then than too also into out up down over some any all
more most much many one two get got going gonna yeah okay right well know think mean said say says""".split())
LAUGH = re.compile(r"\[(?:laugh|chuckle|giggle|crosstalk)[^\]]*\]|\((?:laugh|chuckle)[^)]*\)|<laugh>|\bha ?ha(?:ha)*\b|\bhehe+\b", re.I)
Q_END = re.compile(r"\?[\"')\]]*\s*$")
CUT = re.compile(r"(--|—|-)\s*$|^\s*(--|—)")


def pct(xs, p):
    xs = sorted(xs); k = (len(xs) - 1) * p / 100; f = int(k)
    return xs[f] + (xs[min(f + 1, len(xs) - 1)] - xs[f]) * (k - f)


def content(t):
    return {w for w in re.findall(r"[a-z0-9$%.]+", t.lower()) if w not in STOP and (len(w) > 3 or w[0].isdigit())}


def analyze(eps):
    """eps: list of turn-lists (one per episode). Returns dict of metrics, pooling turns across episodes."""
    wc, qs, laugh, words, cuts, ov = [], 0, 0, 0, 0, 0
    nfact = nreact = 0; novs = []
    runs, longest, floor_hold, floor_trans, floor_words = [], 0, 0, 0, []
    timed_turns = timed_secs = 0
    for turns in eps:
        recent, run = [], 0
        for i, t in enumerate(turns):
            n = len(t["text"].split()); wc.append(n); words += n
            qs += bool(Q_END.search(t["text"]))
            laugh += len(LAUGH.findall(t["text"]))
            cuts += bool(CUT.search(t["text"])); ov += bool(t.get("ov"))
            c = content(t["text"]); seen = set().union(*recent) if recent else set()
            new = len(c - seen); fact = n > 5 and new >= 3 and new / max(1, len(c)) >= 0.7
            if n > 5 and c: novs.append(new / len(c))
            nfact += fact; nreact += n <= 5
            if fact:
                if run: runs.append(run)
                run = 0
            else: run += 1
            recent = (recent + [c])[-12:]
        if run: runs.append(run)
        # floor holding: drop reactions (<=5 words), merge same-speaker, count continuations after a reaction
        sub = [t for t in turns if len(t["text"].split()) > 5]
        for a, b in zip(sub, sub[1:]):
            floor_trans += 1; floor_hold += a["speaker"] == b["speaker"]
        # reaction-interrupted floor: same speaker before and after a run of reactions
        merged, cur = [], None
        for t in sub:
            if cur and cur[0] == t["speaker"]: cur[1] += len(t["text"].split())
            else: cur = [t["speaker"], len(t["text"].split())]; merged.append(cur)
        floor_words += [m[1] for m in merged]
        ts = [t["t"] for t in turns if "t" in t]
        if len(ts) > 5:
            timed_turns += len(turns); timed_secs += ts[-1] - ts[0]
    top = max(wc)
    return dict(n=len(wc), med=st.median(wc), p10=pct(wc, 10), p90=pct(wc, 90), max=top,
                short=100 * sum(w <= 5 for w in wc) / len(wc), q=100 * qs / len(wc),
                tpm=(timed_turns / (timed_secs / 60)) if timed_secs else None,
                run=(st.mean(runs) if runs else 0), fact=100 * nfact / len(wc), nov=st.mean(novs), react=100 * nreact / len(wc),
                hold=100 * floor_hold / max(1, floor_trans), laugh=1000 * laugh / words, cut=100 * cuts / len(wc),
                ov=100 * ov / len(wc), words=words, floor_med=st.median(floor_words) if floor_words else 0)


def station_samples():
    txt = open(os.path.join(HERE, "our_station_samples.md"), encoding="utf8").read()
    out = []
    for blk in re.split(r"^## ", txt, flags=re.M)[1:]:
        if not blk.startswith("Story"): continue
        turns = [dict(speaker=m.group(1), text=re.sub(r"^\([^)]*\)\s*", "", m.group(2)).strip())
                 for m in re.finditer(r"^(Skye|Dex): (.*)$", blk, re.M)]
        out.append(turns)
    return out



W = r"(?<![a-z'])"  # word-start guard (avoids backslash-b escaping trouble in shell edits)
MARKS = {  # per 1,000 words (regexes over lowercased turn text)
    "backchannel-only turns (/100 turns)": None,
    "turn opens 'wait'/'hold on'/'hang on'": r"^(wait|hold on|hang on)(?![a-z])",
    "admits not knowing": W + r"(i don't know|no idea|i'm not sure|i don't remember|i have no clue|first time (i|hearing)|i didn't know)(?![a-z])",
    "pushback ('no,' 'I don't think' 'not convinced' 'come on')": r"(^no[,.]|" + W + r"(i don't think|not convinced|come on|i disagree|that's not|i'm not sure that)(?![a-z]))",
    "agreement ('exactly' 'that's right' 'totally' 'co-sign')": W + r"(exactly|that's right|totally|co-sign|absolutely|that's fair|good point)(?![a-z])",
    "transition ('alright' 'anyway' 'moving on' 'next up')": W + r"(all right|alright|anyway|moving on|next up|let's move|speaking of)(?![a-z])",
    "'right?' / 'you know?' tag": r"(right\?|you know\?|yeah\?|isn't it\?|no\?)",
    "'like,' filler": W + r"like,",
    "hedge ('I think' 'maybe' 'kind of' 'sort of')": W + r"(i think|maybe|kind of|sort of|probably|i guess)(?![a-z])",
    "analogy ('it's like' 'kind of like' 'reminds me')": W + r"(it's like|that's like|kind of like|sort of like|reminds me|imagine)(?![a-z])",
    "personal ('my wife' 'I remember' 'I used to' 'when I')": W + r"(my wife|my kids|my son|my dad|i remember|i used to|when i was|i bought|i've been using|i tried)(?![a-z])",
    "deferral ('we'll get to that' 'save it' 'hold that thought')": W + r"(we'll get to (that|it)|save (it|that)|hold that|i'll get to|more on that|come back to)",
    "AI-tell: intensifier adjectives (incredible, fascinating, wild, massive)": W + r"(incredible|fascinating|wild|mind-blowing|massive)(?![a-z])",
    "AI-tell: scripted openers ('here's where it gets', 'let's unpack', 'deep dive')": W + r"(here's where it gets|let's unpack|deep dive|let's dive|let's break)",
    "AI-tell: praise for the question ('great question', 'perfectly stated')": W + r"((great|good|fascinating) (question|point|catch)|perfectly stated)",
    "station-tell: 'the story says / doesn't say / the article'": W + r"(the story (says|doesn't say|is)|according to the (story|article)|the article)",
    "station-tell: beat-sheet phrases ('it matters because', 'I buy it', 'what bothers me')": W + r"(it matters because|i buy (it|that)|what bothers me)",
}
BACK = re.compile(r"^(yeah|yes|yep|right|mm-?hm+|mhm|uh-?huh|okay|ok|sure|wow|oh|totally|exactly|true|nice|really|gotcha|sure|absolutely|interesting|wait|huh|ooh|no|oh wow|oh no|that's true|that's right)\W*$", re.I)


def marks_table(sets):
    L = ["| marker | " + " | ".join(n for n, _ in sets) + " |", "|---|" + "---|" * len(sets)]
    for name, rx in MARKS.items():
        cells = []
        for _, eps in sets:
            turns = [t for e in eps for t in e]; w = sum(len(t["text"].split()) for t in turns)
            if rx is None: cells.append(f"{100 * sum(bool(BACK.match(t['text'].strip())) for t in turns) / len(turns):.1f}")
            else: cells.append(f"{1000 * sum(len(re.findall(rx, t['text'].lower())) for t in turns) / w:.1f}")
        L.append(f"| {name} | " + " | ".join(cells) + " |")
    L.append("| *per 100 turns, need context:* |" + " |" * len(sets))
    ex = [extras([t for e in eps for t in [e]]) for _, eps in sets]
    for k, nm in enumerate(EXTRA_NAMES): L.append(f"| {nm} | " + " | ".join(e[k] for e in ex) + " |")
    return L


def extras(eps):
    """Per-100-turn rates for moves that need context: echo, clarifying question, mid-sentence hand-over, name address, meta turn-taking."""
    n = echo = clar = cont = addr = meta = 0
    for T in eps:
        names = {t["speaker"].split()[0].lower() for t in T if len(t["speaker"].split()[0]) > 2}
        for i, t in enumerate(T):
            n += 1; x = t["text"]; w = x.split()
            if i:
                prev = T[i - 1]["text"]; pw = prev.split()
                if 1 <= len(w) <= 6 and len(w) >= 2 and len(content(x)) >= 1 and content(x) <= content(" ".join(pw[-14:])): echo += 1
                if len(w) <= 14 and Q_END.search(x) and len(pw) >= 35 and t["speaker"] != T[i - 1]["speaker"]: clar += 1
                if not re.search(r"[.?!\"'’)\]]\s*$", prev) and len(pw) > 3 and t["speaker"] != T[i - 1]["speaker"] and not t.get("ov"): cont += 1
            others = names - {t["speaker"].split()[0].lower()}
            if any(re.search(r"(^|[^a-z])" + o + r"([^a-z]|$)", x.lower()) for o in others): addr += 1
            if re.search(r"(your turn|go first|is it me|what's next|want to start|should i go|next up)", x.lower()): meta += 1
    f = lambda v: f"{100 * v / n:.1f}"
    return [f(echo), f(clar), f(cont), f(addr), f(meta)]


EXTRA_NAMES = ["echo/repeat of partner's words (short turn, nothing new)", "short clarifying question after a 35+ word partner turn",
               "turn starts mid-sentence (partner's turn had no end punctuation)", "turn uses the other host's name", "meta turn-taking ('your turn', 'go first')"]


def row(name, a):
    f = lambda x, d=0: "-" if x is None else f"{x:.{d}f}"
    return (f"| {name} | {a['n']} | {a['med']:.0f} | {a['p10']:.0f} | {a['p90']:.0f} | {a['max']} | {f(a['short'])} | {f(a['q'])} | "
            f"{f(a['tpm'], 1)} | {f(a['fact'])} | {a['nov']:.2f} | {f(a['run'], 1)} | {f(a['hold'])} | {f(a['cut'], 1)} | {f(a['laugh'], 1)} |")


def main():
    shows = {}
    for p in sorted(glob.glob(os.path.join(HERE, "corpus", "*", "*.json"))):
        r = json.load(open(p, encoding="utf8"))
        shows.setdefault(r["show"], []).append(r["turns"])
    hdr = ("| set | turns | med words/turn | p10 | p90 | max | % turns <=5 words | % turns ending '?' | turns/min | % fact turns | mean novelty | mean turns between facts "
           "| % floor-held | % cut-off turns | laugh marks /1k words |\n|" + "---|" * 15)
    human = {k: v for k, v in shows.items() if k != "notebooklm"}
    L = ["# Interaction stats: real hosts vs AI hosts vs our station", "",
         "Generated by `stats.py` from `corpus/` (gitignored; analysis only). Re-run it after `fetch.py`.", "",
         "## Per show (turns pooled across the show's episodes)", "", hdr]
    for k, v in human.items(): L.append(row(f"{k} ({len(v)} ep)", analyze(v)))
    pooled = [t for v in human.values() for t in v]
    L.append(row(f"**POOLED human ({len(pooled)} ep)**", analyze(pooled)))
    # per-source pooled: fine-grained human-edited vs coarse diarized
    fine = [t for k in ("changelog-friends", "security-now", "the-indicator", "pop-culture-happy-hour") for t in human.get(k, [])]
    coarse = [t for k in human if k not in ("changelog-friends", "security-now", "the-indicator", "pop-culture-happy-hour") for t in human[k]]
    L.append(row("pooled human-edited (Changelog, Security Now, NPR x2)", analyze(fine)))
    L.append(row("pooled machine-diarized (ATP, TWiT family, Syntax)", analyze(coarse)))
    if "notebooklm" in shows:
        L.append(row(f"**NotebookLM AI ({len(shows['notebooklm'])} ep)**", analyze(shows["notebooklm"])))
    ss = station_samples()
    for i, s in enumerate(ss, 1): L.append(row(f"**Our station story {i}**", analyze([s])))
    if ss: L.append(row("**Our station pooled**", analyze(ss)))
    sets = [("human-edited", fine), ("machine-diarized", coarse)] + ([("NotebookLM", shows["notebooklm"])] if "notebooklm" in shows else []) + [("our station", ss)]
    L += ["", "## Interaction markers (per 1,000 words unless noted)", ""] + marks_table(sets)
    L += ["", "## Column definitions", "",
          "- **turn**: consecutive utterances by one speaker merged into one.",
          "- **% fact turns / mean novelty**: for each turn over 5 words, novelty = share of its content words (non-stopwords and numbers) not used in the previous 12 turns. A fact turn has at least 3 new content words and novelty of 0.7 or more. A crude proxy for 'brings something new' versus 'restates what was just said'. Turns of 5 words or fewer are reactions.",
          "- **mean turns between facts**: average number of non-fact turns in a row before the next fact turn (the 'how long they stay on one point' measure).",
          "- **% floor-held**: after dropping reactions (<=5 words), the share of adjacent substantive turns where the same speaker speaks again, i.e. someone held the floor through the other's interjection. 0 means strict alternation. For two-speaker AI shows it is 0 by construction.",
          "- **% cut-off turns**: turns that end or start with a dash (`--`), the caption convention for interruption or trailing off; ATP also has `ov` flags from the diarizer's overlap tags (reported in the table below).",
          "- **laugh marks**: `[laughs]`, `(laughter)`, `<laugh>`, 'ha ha' per 1,000 words. Only sources whose transcribers mark laughter show nonzero values; see caveats.",
          "- **turns/min**: only for transcripts with timestamps (ATP, TWiT family, Syntax); sampled between first and last turn start in the analyzed window.", ""]
    ov = analyze(human["atp"]) if "atp" in human else None
    if ov: L += [f"ATP overlap-tagged turns (speaker overlap flagged by the diarizer): {ov['ov']:.0f}% of ATP turns.", ""]
    L += ["## Caveats (read before comparing)", "",
          "1. **Each source splits and merges turns differently.** Security Now, Changelog and the two NPR shows are human-edited (NPR marks a speaker resuming after an interjection with `--`, so its cut-off rate measures backchannel-interrupted floors, not rudeness): backchannels like 'Oh, wow.' are kept as their own lines. TWiT, ATP and Syntax are machine-transcribed and diarized: short interjections are often folded into the other person's turn, or dropped, so their share of tiny turns and their turns/min are *lower bounds* on real back-and-forth and their median turn length is inflated. Use the human-edited pool for turn-length and reaction numbers; use the diarized pool for tone and vocabulary only.",
          "2. Laughter markers exist only where a human transcriber added them (Changelog, NPR, partly Security Now). Whisper/AssemblyAI transcripts omit laughter, so 0 there is missing data, not absence of laughter.",
          "3. Question share counts turns whose text ends in '?'. Auto-punctuation in machine transcripts under-marks questions (rhetorical and trailing questions), and human editors over-mark them slightly.",
          "4. **NotebookLM transcripts were made by us**: faster-whisper plus a pitch-based split into a lower and a higher voice (see `fetch_ai.py`). Short interjections and mid-sentence hand-offs are often assigned to the wrong voice, so its turn counts, turn lengths, turns/min and 'starts mid-sentence' rate are noisy (too many tiny turns). Use the NotebookLM rows for rough scale only, and rely on the read transcripts in patterns.md for what those hosts do.",
          "5. Our station numbers come from two stories only (about 22 turns). They are an illustration, not a distribution.",
          "6. The analyzed windows are 3,500-word stretches chosen to avoid sponsor reads (keyword screen) and (for Changelog, Syntax, Intelligent Machines and Windows Weekly) a penalty for guest turns. Windows start after the first 1,500 words, so intros and follow-up housekeeping are mostly excluded, but some windows still contain small non-news stretches (a sponsor read the screen missed, or personal catch-up). 'Fact turn' counts are thresholded identically across all sets so comparisons hold even if absolute values are crude.",
          "7. **Not all windows are strictly news.** Changelog windows are two hosts reacting to developer news plus tangents, Pop Culture Happy Hour is culture talk (our non-tech contrast), Syntax's speaker labels were noisy (names bleed into text, 'Guest N' labels), and the NotebookLM episodes are AI explainers of research papers (the audio YouTube offers), not news. They show how AI hosts talk, not what they talk about.",
          "8. Hosts are not on identical footing: TWiT-family transcripts are 4 to 5 people, so cross-show differences in turn length partly reflect panel size.",
          "9. Several windows are panels of 3 to 5 (TWiT, Intelligent Machines, Windows Weekly, MacBreak): their % floor-held reads high because a third person can interject between two turns by the same speaker.", ""]
    open(os.path.join(HERE, "stats.md"), "w", encoding="utf8").write("\n".join(L))
    print("\n".join(L[:30]))


if __name__ == "__main__":
    main()
