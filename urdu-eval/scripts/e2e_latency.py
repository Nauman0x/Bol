"""End-to-end voice-note turnaround without the messaging channel: audio in -> STT -> LLM -> full synthesis.

Caller audio is made from held-out text turns with a Piper voice, so no personal recordings are used.
Needs the LLM server (urdu-llm/scripts/serve_v2.sh, :8080), the Piper server (:8030) and GROQ_API_KEY.
Not counted: audio download/upload, encoding the outbound note, WhatsApp delivery.

  python scripts/e2e_latency.py                    # one request at a time
  python scripts/e2e_latency.py --concurrency 4    # run again with 2, 4, 8 for the cost model

Writes results/e2e_latency_c<N>.json. Standard library only.
"""
import argparse, io, json, os, pathlib, statistics as st, sys, time, urllib.request, uuid, wave
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "urdu-llm/scripts"))
from prompts import system_prompt  # noqa: E402


def post(url, body, headers):
    req = urllib.request.Request(url, body, {"User-Agent": "bol-bench", **headers})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read(), r.headers


def post_json(url, payload):
    return post(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})


def tts(base, text, voice):
    pcm, headers = post_json(base + "/tts", {"text": text, "voice": voice})
    if not pcm:
        raise RuntimeError("TTS returned no audio")
    return pcm, int(headers["X-Sample-Rate"])


def to_wav(pcm, rate):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    return buf.getvalue()


def stt(url, key, wav):
    mark = uuid.uuid4().hex
    parts = [f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
             for k, v in (("model", "whisper-large-v3-turbo"), ("language", "ur"))]
    parts.append(f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                 f'Content-Type: audio/wav\r\n\r\n'.encode() + wav + f"\r\n--{mark}--\r\n".encode())
    body, _ = post(url, b"".join(parts), {"Content-Type": "multipart/form-data; boundary=" + mark,
                                           "Authorization": "Bearer " + key})
    return json.loads(body)["text"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--llm", default="http://127.0.0.1:8080")
    ap.add_argument("--piper", default="http://127.0.0.1:8030")
    ap.add_argument("--stt-url", default="https://api.groq.com/openai/v1/audio/transcriptions")
    ap.add_argument("--voice", default="esha")
    ap.add_argument("--caller-voice", default="rasa_female")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--concurrency", type=int, default=1)
    ap.add_argument("--out")
    a = ap.parse_args()
    key = os.environ.get("GROQ_API_KEY") or sys.exit("set GROQ_API_KEY")

    lines = (ROOT / "urdu-llm/data/sft/eval_40.jsonl").read_text(encoding="utf-8").splitlines()
    turns = [json.loads(x) for x in lines if x.strip()][: a.n]
    for t in turns:  # made before timing starts
        t["wav"] = to_wav(*tts(a.piper, t["user"], a.caller_voice))

    def one(t):
        t0 = time.perf_counter()
        heard = stt(a.stt_url, key, t["wav"])
        t1 = time.perf_counter()
        msgs = [{"role": "system", "content": system_prompt(t["biz"], "female")}, *t["history"],
                {"role": "user", "content": heard}]
        body, _ = post_json(a.llm + "/v1/chat/completions",
                            {"messages": msgs, "max_tokens": 120, "temperature": 0, "cache_prompt": True})
        reply = json.loads(body)["choices"][0]["message"]["content"].strip()
        t2 = time.perf_counter()
        pcm, rate = tts(a.piper, reply, a.voice)
        t3 = time.perf_counter()
        return {"id": t["id"], "stt_ms": round((t1 - t0) * 1000), "llm_ms": round((t2 - t1) * 1000),
                "tts_ms": round((t3 - t2) * 1000), "total_ms": round((t3 - t0) * 1000),
                "reply_audio_s": round(len(pcm) / 2 / rate, 2)}

    one(turns[0])  # warm-up, not counted
    with ThreadPoolExecutor(a.concurrency) as pool:
        rows = list(pool.map(one, turns))

    summary = {}
    for k in ("stt_ms", "llm_ms", "tts_ms", "total_ms"):
        xs = sorted(r[k] for r in rows)
        summary[k] = {"p50": st.median(xs), "p90": xs[int(0.9 * (len(xs) - 1))]}
    result = {"n": len(rows), "concurrency": a.concurrency, "summary": summary,
              "median_under_2500ms": summary["total_ms"]["p50"] < 2500, "rows": rows}
    out = pathlib.Path(a.out or ROOT / f"urdu-eval/results/e2e_latency_c{a.concurrency}.json")
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    print("median under 2.5 s:", result["median_under_2500ms"], "->", out)


if __name__ == "__main__":
    main()
