"""arm_a_elevenlabs.py : closed-platform arm (Arm A) for the speech stages, ElevenLabs as a client would use it.

  tts  Synthesise the 47 benchmark sentences (the same text our Piper voices and the stock voice read) with an
       ElevenLabs Urdu voice -> data/tts/elevenlabs_<voice>/<id>.wav + data/tts_manifest_elevenlabs_<voice>.tsv.
       Score exactly like ours:  python scripts/eval_asr.py --manifest data/tts_manifest_elevenlabs_<voice>.tsv --tag tts_elevenlabs
  stt  Transcribe the recorded benchmark clips (data/manifest.tsv) with ElevenLabs Scribe -> data/stt_scribe.tsv.
       Score:  python scripts/eval_asr.py --hyp-tsv data/stt_scribe.tsv --tag scribe
       ONLY with the speaker's explicit consent to cloud processing (Ashna's current consent covers local use).

Key: environment variable ELEVENLABS_API_KEY (never written to a file). Before running: turn off training use of
your content in ElevenLabs settings (Data use), and note the Prohibited Use Policy §12 ("research or develop products
or services that compete with ours"); the supervisor decides whether this academic benchmark is acceptable.
Models with Urdu per the docs (2026-12-02): TTS eleven_v3 / eleven_v4 / eleven_v4_turbo; STT scribe_v2 / scribe_v3.
ElevenLabs output is used for evaluation only, never as training data (policy §12).
  python scripts/arm_a_elevenlabs.py tts --voice <voice_id> [--model eleven_v3]
  python scripts/arm_a_elevenlabs.py stt [--model scribe_v2]"""
import argparse, csv, io, os, sys, time, wave
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
API = "https://api.elevenlabs.io/v1"


def key():
    k = os.environ.get("ELEVENLABS_API_KEY")
    if not k: sys.exit("set ELEVENLABS_API_KEY in the environment first")
    return k


def rows(manifest):
    with open(manifest, encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f, delimiter="\t") if r["ref"] and "invalid_stimulus" not in r["flags"]]


def tts(a):
    src = rows(DATA / "tts_manifest_stock_fasih.tsv")  # same 47 sentences and text the Piper systems read
    name = f"elevenlabs_{a.voice[:8]}"
    out = DATA / "tts" / name; out.mkdir(parents=True, exist_ok=True)
    lat = []
    with httpx.Client(timeout=120) as c:
        for r in src:
            t0 = time.perf_counter()
            resp = c.post(f"{API}/text-to-speech/{a.voice}", params={"output_format": "pcm_16000"},
                          headers={"xi-api-key": key()},
                          json={"text": r["ref"], "model_id": a.model, "language_code": "ur"})
            resp.raise_for_status(); lat.append(time.perf_counter() - t0)
            with wave.open(str(out / f"{r['sentence_id']}.wav"), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(resp.content)
            print(r["sentence_id"], f"{lat[-1]:.2f}s", flush=True)
    with open(DATA / f"tts_manifest_{name}.tsv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(src[0]), delimiter="\t"); w.writeheader()
        for r in src: w.writerow({**r, "speaker_id": name, "wav": f"tts/{name}/{r['sentence_id']}.wav", "flags": ""})
    lat.sort()
    print(f"{len(src)} clips -> data/tts/{name}; request time p50 {lat[len(lat) // 2]:.2f}s (full clip, not streaming)")


def stt(a):
    src = rows(DATA / "manifest.tsv")
    res = []
    with httpx.Client(timeout=300) as c:
        for r in src:
            with open(DATA / r["wav"], "rb") as fh:
                resp = c.post(f"{API}/speech-to-text", headers={"xi-api-key": key()},
                              data={"model_id": a.model, "language_code": "ur"}, files={"file": (Path(r["wav"]).name, fh)})
            resp.raise_for_status()
            res.append({"wav": r["wav"], "text": resp.json().get("text", "")})
            print(r["sentence_id"], res[-1]["text"][:60], flush=True)
    with open(DATA / "stt_scribe.tsv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["wav", "text"], delimiter="\t"); w.writeheader(); w.writerows(res)
    print(f"{len(res)} transcripts -> data/stt_scribe.tsv")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    t = sp.add_parser("tts"); t.add_argument("--voice", required=True); t.add_argument("--model", default="eleven_v3")
    s = sp.add_parser("stt"); s.add_argument("--model", default="scribe_v2")
    a = ap.parse_args(); {"tts": tts, "stt": stt}[a.cmd](a)
