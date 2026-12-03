"""bench_v2_latency.py : streaming latency of the served Urdish model, the way BOL uses it.

Sends held-out caller turns with the real system prompt (rules + business card + AGENT GENDER line, scripts/prompts.py),
streams the reply and records, per turn:
  ttft  request sent -> first token
  ttfs  request sent -> first speakable chunk (first , . ? ! or 25 characters), i.e. when TTS can start
  total request sent -> last token
Turn 1 of each business is the cold prefix (system prompt not cached yet); later turns reuse the cached prefix.
  python3 scripts/bench_v2_latency.py [--url http://127.0.0.1:8080] [--n 20] [--gender female]
Writes report/finetune/latency_v2.json."""
import argparse, json, pathlib, re, statistics as st, sys, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from prompts import system_prompt  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://127.0.0.1:8080")
ap.add_argument("--n", type=int, default=20)
ap.add_argument("--gender", default="female")
a = ap.parse_args()
SPEAK = re.compile(r"[,.?!،۔؟]")


def one(t):
    msgs = [{"role": "system", "content": system_prompt(t["biz"], a.gender)}, *t["history"], {"role": "user", "content": t["user"]}]
    body = json.dumps({"messages": msgs, "max_tokens": 120, "temperature": 0, "stream": True, "cache_prompt": True}).encode()
    req = urllib.request.Request(a.url + "/v1/chat/completions", body, {"Content-Type": "application/json"})
    t0 = time.perf_counter(); ttft = ttfs = None; text = ""
    with urllib.request.urlopen(req, timeout=120) as r:
        for line in r:
            line = line.decode().strip()
            if not line.startswith("data:") or line.endswith("[DONE]"): continue
            d = json.loads(line[5:])["choices"][0].get("delta", {}).get("content") or ""
            if not d: continue
            now = time.perf_counter()
            if ttft is None: ttft = now - t0
            text += d
            if ttfs is None and (SPEAK.search(text) or len(text) >= 25): ttfs = now - t0
    total = time.perf_counter() - t0
    return {"ttft_ms": round(ttft * 1000), "ttfs_ms": round((ttfs or total) * 1000), "total_ms": round(total * 1000),
            "words": len(text.split()), "reply": text.strip()}


turns = [json.loads(l) for l in (ROOT / "data/sft/eval_40.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
turns = sorted(turns, key=lambda t: t["biz"])[: a.n]
rows, seen = [], set()
one(turns[0])  # warm-up request (loads kernels); not counted
for t in turns:
    r = one(t); r["cold_prefix"] = t["biz"] not in seen; seen.add(t["biz"]); r["id"] = t["id"]; rows.append(r)
    print(f"{t['id']:4} ttft {r['ttft_ms']:4} ms  ttfs {r['ttfs_ms']:4} ms  total {r['total_ms']:5} ms  {r['words']:2} words"
          f"{'  (cold prefix)' if r['cold_prefix'] else ''}", flush=True)
warm = [r for r in rows if not r["cold_prefix"]]
q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(p * len(xs)))]
summ = {k: {"p50": st.median([r[k] for r in warm]), "p95": q([r[k] for r in warm], 0.95)} for k in ("ttft_ms", "ttfs_ms", "total_ms")}
print("WARM (cached prefix):", json.dumps(summ))
out = ROOT / "report/finetune/latency_v2.json"; out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({"url": a.url, "gender": a.gender, "warm_summary": summ, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
