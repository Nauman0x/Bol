"""build_data.py : writes demo/web/data.json for the demo page: the 10 business cards (exactly the card text the model
sees, via scripts/prompts.py), grouped into trained vs unseen, plus the 70 held-out validation turns (eval40 + probe30).
  python demo/build_data.py"""
import json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from prompts import _BIZ, card  # noqa: E402

biz = [{"id": k, "type": v["type"], "unseen": k in ("academy", "bakery"), "name": card(k).split("BUSINESS:", 1)[-1].split(",")[0].split(".")[0].strip(),
        "card": card(k)} for k, v in _BIZ.items()]
turns = []
for name, p in (("eval40", "data/sft/eval_40.jsonl"), ("probe30", "data/bakeoff/probe_30.jsonl")):
    for l in (ROOT / p).read_text(encoding="utf-8").splitlines():
        if l.strip():
            t = json.loads(l)
            turns.append({"id": t["id"], "set": name, "biz": t["biz"], "tag": t["tag"], "history": t["history"], "user": t["user"]})
out = ROOT / "demo/web/data.json"
out.write_text(json.dumps({"businesses": biz, "validation": turns}, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(biz), "businesses,", len(turns), "validation turns ->", out)
