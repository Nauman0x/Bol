"""gen_eval_v2.py : replies from LoRA v2 on the held-out sets, same nf4 base and greedy decoding as gen_eval.py.

Variants (written to data/work/eval/<set>_<tag><suffix>.jsonl):
  <set>_v2          old prompt (rules + card), directly comparable with <set>_base / <set>_c1 from gen_eval.py
  <set>_v2_female   prompt with 'AGENT GENDER: female' (scripts/prompts.py), for the gender-agreement check
  <set>_v2_male     prompt with 'AGENT GENDER: male'
  python scripts/gen_eval_v2.py [--adapter models/lora-v2] [--tag v2]"""
import argparse, json, pathlib, sys

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from prompts import system_prompt  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--base", default=str(ROOT / "models/qwen25-bnb4"))
ap.add_argument("--adapter", default=str(ROOT / "models/lora-v2"))
ap.add_argument("--tag", default="v2")
a = ap.parse_args()

sets = {"eval40": ROOT / "data/sft/eval_40.jsonl", "probe30": ROOT / "data/bakeoff/probe_30.jsonl"}
tok = AutoTokenizer.from_pretrained(a.base)
model = PeftModel.from_pretrained(AutoModelForCausalLM.from_pretrained(a.base, device_map={"": 0}, torch_dtype=torch.bfloat16), a.adapter)
model.eval()
out = ROOT / "data/work/eval"; out.mkdir(parents=True, exist_ok=True)


def reply(t, gender):
    msgs = [{"role": "system", "content": system_prompt(t["biz"], gender)}, *t["history"], {"role": "user", "content": t["user"]}]
    ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True).to("cuda")
    with torch.no_grad():
        o = model.generate(**ids, max_new_tokens=100, do_sample=False, pad_token_id=tok.pad_token_id)
    return tok.decode(o[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()


for name, path in sets.items():
    turns = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    for gender, suffix in ((None, ""), ("female", "_female"), ("male", "_male")):
        rows = [{"id": t["id"], "tag": t["tag"], "model": f"{name}_{a.tag}{suffix}", "reply": reply(t, gender)} for t in turns]
        p = out / f"{name}_{a.tag}{suffix}.jsonl"
        p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
        print(p.name, len(rows), "avg words", round(sum(len(r["reply"].split()) for r in rows) / len(rows), 1), flush=True)
