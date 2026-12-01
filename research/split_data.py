"""Split teacher records into train/eval by story, so no held-out story reaches training.

  python split_data.py data/gpt-oss-20b.jsonl --eval 40     -> data/train.jsonl, data/eval.jsonl
"""
import argparse, hashlib, json, re
from pathlib import Path

norm = lambda s: re.sub(r"\s+", " ", s).strip().lower()  # both sides compared after the same clean-up


def split(recs, n_eval):
    titles = sorted({norm(r["meta"]["title"]) for r in recs}, key=lambda t: hashlib.sha1(t.encode()).hexdigest())
    held = set(titles[:n_eval])
    ev = [r for r in recs if norm(r["meta"]["title"]) in held]
    users = [norm(r["prompt"][1]["content"]) for r in recs]
    # a recap/"Rewind" record carries six stories in its prompt: if any is held out, it can't be trained on
    tr = [r for r, u in zip(recs, users) if norm(r["meta"]["title"]) not in held and not any(t in u for t in held)]
    assert ev and len(ev) >= min(n_eval, len(titles)) * 0.9, f"held-out titles matched {len(ev)} records"
    assert not held & {norm(r["meta"]["title"]) for r in tr}
    return tr, ev


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("src")
    p.add_argument("--eval", type=int, default=40)
    a = p.parse_args()
    recs = [json.loads(l) for l in open(a.src, encoding="utf-8") if l.strip()]
    tr, ev = split(recs, a.eval)
    out = Path(a.src).parent
    for name, rows in (("train", tr), ("eval", ev)):
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"{len(tr)} train, {len(ev)} eval ({len(recs) - len(tr) - len(ev)} dropped for leaking a held-out story) -> {out}")
