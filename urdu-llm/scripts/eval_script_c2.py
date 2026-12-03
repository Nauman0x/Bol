"""eval_script_c2.py : c1 vs c2 on the 40 held-out caller lines, with BOL's exact Esha-agent prompt.

Needs llama-server with both adapters loaded and off by default:
    --lora models/lora-c1/lora-c1-f16.gguf --lora models/lora-c2/lora-c2-f16.gguf --lora-init-without-apply
Each request turns on one adapter (id 0 = c1, id 1 = c2). Scores: share of replies with no Latin letters (what the
Piper voices can read), share at most 35 words. Writes report/finetune/c2_script_check.json with every reply.
    python scripts/eval_script_c2.py [port]"""
import json, pathlib, re, sys, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
PORT = sys.argv[1] if len(sys.argv) > 1 else "8080"
train = [json.loads(l) for l in (ROOT / "data/sft/train_ur.jsonl").read_text(encoding="utf-8").splitlines() if l]
system = {r["biz"]: r["system"] for r in train}
rows = [json.loads(l) for l in (ROOT / "data/sft/eval_40.jsonl").read_text(encoding="utf-8").splitlines() if l]
LATIN = re.compile(r"[A-Za-z]")


def ask(r, lora_id):
    msgs = [{"role": "system", "content": system[r["biz"]]}, *r["history"], {"role": "user", "content": r["user"]}]
    body = {"messages": msgs, "max_tokens": 120, "temperature": 0,
            "lora": [{"id": 0, "scale": float(lora_id == 0)}, {"id": 1, "scale": float(lora_id == 1)}]}
    req = urllib.request.Request(f"http://localhost:{PORT}/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))["choices"][0]["message"]["content"].strip()


out, summary = [], {}
for name, lid in (("c1", 0), ("c2", 1)):
    replies = [ask(r, lid) for r in rows]
    summary[name] = {"urdu_script_only": sum(not LATIN.search(x) for x in replies) / len(rows),
                     "max_35_words": sum(len(x.split()) <= 35 for x in replies) / len(rows)}
    for r, x in zip(rows, replies):
        out.append({"id": r["id"], "model": name, "user": r["user"], "reply": x})
    print(name, summary[name], flush=True)

rep = ROOT / "report/finetune"; rep.mkdir(parents=True, exist_ok=True)
(rep / "c2_script_check.json").write_text(json.dumps({"summary": summary, "replies": out}, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
