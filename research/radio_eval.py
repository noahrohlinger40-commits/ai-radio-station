"""Write chats for held-out records with the stock base or a tuned adapter, and count how many pass make_data's own checks.

  python radio_eval.py --eval data/eval.jsonl --adapter C:/.../lora-radio-v1 --limit 20 --out gen.jsonl
  python radio_eval.py --eval data/eval.jsonl --stock --limit 20 --out gen-stock.jsonl     # baseline

Same prompt the station sends. --stock turns thinking off (the hybrid base would think); an adapter is run with the
template default, which is what LM Studio does. Untested on GPU until the base weights are downloaded.
"""
import argparse, json, sys, time
from pathlib import Path

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent), r"C:\Users\NoahR\Desktop\Brain\jarvis-training"]
import finetune, make_data, station  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--eval", required=True)
p.add_argument("--adapter")
p.add_argument("--stock", action="store_true")
p.add_argument("--base", default="Qwen/Qwen3-1.7B")
p.add_argument("--limit", type=int, default=20)
p.add_argument("--max-new-tokens", type=int, default=900)
p.add_argument("--out", required=True)
a = p.parse_args()
assert bool(a.adapter) != a.stock, "pass exactly one of --adapter / --stock"
import torch  # noqa: E402
tok = finetune.tokenizer_for(a.base)
model = finetune.load_model(a.base, a.adapter).eval()
recs = [json.loads(l) for l in open(a.eval, encoding="utf-8") if l.strip()][:a.limit]
kw = {"enable_thinking": False} if a.stock else {}
ok, rows = 0, []
for r in recs:
    enc = tok.apply_chat_template(r["prompt"], add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt", **kw).to(model.device)
    t0 = time.time()
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=a.max_new_tokens, do_sample=True, temperature=0.7, top_p=0.8, top_k=20, pad_token_id=tok.pad_token_id)
    text = tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True)
    lines = station.parse_script(text)  # strips <think></think>, like the station
    story = {"title": r["meta"]["title"], "summary": r["prompt"][1]["content"]}  # prompt carries the summary; numbers are checked against it
    bad = make_data.problems(lines, story, r["meta"].get("callin")) if lines else ["no parsable lines"]
    ok += not bad
    rows.append({"title": r["meta"]["title"], "problems": bad, "secs": round(time.time() - t0, 1), "text": text})
    print(("OK   " if not bad else "BAD  " + ", ".join(bad) + " | ") + f"{rows[-1]['secs']}s {r['meta']['title'][:50]}", flush=True)
Path(a.out).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
print(f"{a.adapter or 'stock base'}: {ok}/{len(recs)} pass make_data.problems()")
