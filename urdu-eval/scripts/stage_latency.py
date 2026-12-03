"""stage_latency.py : per-stage latency of the voice pipeline, each stage measured on its own (no live call).

  STT  same 15 synthetic Urdu clips (our Piper rasa_female output of benchmark sentences: no personal voice data)
       Groq whisper-large-v3-turbo (what BOL uses for Urdu)  vs  ElevenLabs Scribe            -> request time
  LLM  v2 on the local llama-server, time to first speakable clause (see urdu-llm/scripts/bench_v2_latency.py)
  TTS  same 15 v2 replies (Roman Urdu)  Piper server :8030 (Roman->Urdu lexicon)  vs  ElevenLabs streaming TTS
       -> time to first audio byte
Keys from the environment (GROQ_API_KEY, ELEVENLABS_API_KEY). Writes results/stage_latency.json.
Batch STT is measured after the clip ends, which is how BOL's Groq path works (it uploads the utterance after the
caller stops); a streaming STT would overlap with speech and is not compared here.
  python scripts/stage_latency.py [--n 15] [--el-voice <voice_id>] [--el-tts-model eleven_v4_turbo]"""
import argparse, json, os, statistics as st, time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, default=15)
ap.add_argument("--el-voice", default="cjVigY5qzO86Huf0OWal")
ap.add_argument("--el-tts-model", default="eleven_v4_turbo")
ap.add_argument("--el-stt-model", default="scribe_v2")
ap.add_argument("--piper", default="http://127.0.0.1:8030")
ap.add_argument("--piper-voice", default="esha")
a = ap.parse_args()
GROQ, EL = os.environ.get("GROQ_API_KEY"), os.environ.get("ELEVENLABS_API_KEY")
clips = sorted((ROOT / "data/tts/bol_rasa_female").glob("*.wav"))[: a.n]
replies = [json.loads(l)["reply"] for l in (ROOT.parent / "urdu-llm/data/work/eval/eval40_v2_female.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()][: a.n]
res = {}


def timed(fn):
    xs = []
    for x in fn():
        xs.append(x)
    xs = [round(v * 1000) for v in xs]
    return {"p50_ms": st.median(xs), "p90_ms": sorted(xs)[int(0.9 * (len(xs) - 1))], "min_ms": min(xs), "n": len(xs), "all_ms": xs}


with httpx.Client(timeout=60) as c:
    def groq_stt():
        for p in clips:
            t = time.perf_counter()
            r = c.post("https://api.groq.com/openai/v1/audio/transcriptions", headers={"Authorization": f"Bearer {GROQ}"},
                       data={"model": "whisper-large-v3-turbo", "language": "ur", "response_format": "json"},
                       files={"file": (p.name, p.read_bytes(), "audio/wav")})
            r.raise_for_status(); yield time.perf_counter() - t

    def scribe_stt():
        for p in clips:
            t = time.perf_counter()
            r = c.post("https://api.elevenlabs.io/v1/speech-to-text", headers={"xi-api-key": EL},
                       data={"model_id": a.el_stt_model, "language_code": "ur"}, files={"file": (p.name, p.read_bytes(), "audio/wav")})
            r.raise_for_status(); yield time.perf_counter() - t

    def first_byte(req):
        t = time.perf_counter()
        with c.stream(*req[:2], **req[2]) as r:
            r.raise_for_status()
            for chunk in r.iter_bytes():
                if chunk: return time.perf_counter() - t
        return time.perf_counter() - t

    def piper_tts():
        for txt in replies:
            yield first_byte(("POST", a.piper + "/tts", {"json": {"text": txt, "voice": a.piper_voice}}))

    def el_tts():
        for txt in replies:
            yield first_byte(("POST", f"https://api.elevenlabs.io/v1/text-to-speech/{a.el_voice}/stream",
                              {"params": {"output_format": "pcm_16000"}, "headers": {"xi-api-key": EL},
                               "json": {"text": txt, "model_id": a.el_tts_model, "language_code": "ur"}}))

    for name, fn, ok in [("stt_groq_whisper_turbo", groq_stt, GROQ), ("stt_elevenlabs_scribe", scribe_stt, EL),
                         ("tts_piper_first_audio", piper_tts, True), ("tts_elevenlabs_first_audio", el_tts, EL)]:
        if not ok: res[name] = "skipped: no key"; continue
        try: res[name] = timed(fn)
        except Exception as e: res[name] = f"error: {e}"[:200]
        print(name, {k: v for k, v in res[name].items() if k != "all_ms"} if isinstance(res[name], dict) else res[name], flush=True)

out = ROOT / "results/stage_latency.json"
out.write_text(json.dumps({"clips": [p.name for p in clips], "el_tts_model": a.el_tts_model, "el_voice": a.el_voice, **res}, indent=1), encoding="utf-8")
print("wrote", out)
