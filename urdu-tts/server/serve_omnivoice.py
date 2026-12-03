"""HTTP server for BOL's OmniVoice voices (Bol-Esha-Voice), with the same API as serve.py.

    # from the urdu-tts folder, in the OmniVoice venv (~/omnivoice/.venv), GPU recommended
    HF_HUB_OFFLINE=1 python server/serve_omnivoice.py --voices export/omnivoice --port 8031

serve.py forwards requests for these voices here (serve.py --upstream http://127.0.0.1:8031),
so BOL keeps a single PIPER_BASE_URL and sees them as more voices of its `piper` provider.
It runs as a separate process because OmniVoice needs torch 2.8, which Piper's venv lacks.

    GET  /health            -> {"ok": true, "voices": N}
    GET  /voices            -> [{"id", "label", "languages": ["ur"], "sample_rate"}]
    POST /tts               {"text": "...", "voice": "<id>"}
                            -> raw 16-bit mono PCM, streamed one sentence at a time
                               (X-Sample-Rate header), until the connection closes

A voice is <name>.json + <name>.pt in --voices (made by scripts/omnivoice_synth.py
--save-voice). Text gets the same number and Roman/English-to-Urdu-script normalisation
as the Piper voices, but not urdu_fix.tsv or phonemes.tsv: those are espeak respellings
and raw Piper phonemes. One model serves every voice; requests take turns on the GPU.

HF_HUB_OFFLINE=1 matters: otherwise each start asks the Hugging Face Hub about optional
kernels and fails outright when the Hub rate-limits (429). Weights are CC-BY-NC.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import torch
from omnivoice import OmniVoice
from omnivoice.models.omnivoice import OmniVoiceGenerationConfig, VoiceClonePrompt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from normalize_ur import load_lexicons, normalize  # noqa: E402

LEXICONS = [ROOT / "lexicon" / name for name in ("roman_ur.tsv", "english_ur.tsv", "roman_ur_extra.tsv")]
MAX_TEXT_CHARS = 2000
SAMPLE_RATE = 24000
# Sentence ends: Urdu full stop and question mark, plus Latin ones and newlines.
_SENTENCE_END = re.compile(r"(?<=[۔؟!?.])\s+|\n+")

logger = logging.getLogger("omnivoice-tts")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text) if s and s.strip()]


class Voices:
    def __init__(self, folder: Path, model: str, device: str, steps: int):
        dtype = torch.float32 if device == "cpu" else torch.float16
        self.model = OmniVoice.from_pretrained(model, device_map=device, dtype=dtype)
        self.cfg = OmniVoiceGenerationConfig(num_step=steps)
        self.lock = threading.Lock()
        self.prompts: dict[str, VoiceClonePrompt] = {}
        self.info: list[dict] = []
        for meta_path in sorted(folder.glob("*.json")):
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("engine") != "omnivoice":
                continue
            vid = meta.get("id") or meta_path.stem
            self.prompts[vid] = VoiceClonePrompt.load(str(folder / meta["voice_file"]), map_location=device)
            self.info.append({
                "id": vid,
                "label": meta.get("label") or vid,
                "languages": [meta.get("language", "ur")],
                "sample_rate": SAMPLE_RATE,
            })
            logger.info("loaded voice %s from %s", vid, meta_path.name)
        if not self.prompts:
            raise SystemExit(f"No OmniVoice voices (*.json with engine=omnivoice + .pt) in {folder}")
        self.lexicon = load_lexicons(p for p in LEXICONS if p.exists())

    def speak(self, vid: str, sentence: str) -> bytes:
        with self.lock:
            audio = self.model.generate(text=sentence, language="ur", voice_clone_prompt=self.prompts[vid],
                                        generation_config=self.cfg)[0]
        return (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2").tobytes()


def make_handler(voices: Voices):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"  # body ends when the connection closes: simple streaming

        def log_message(self, fmt, *args):
            logger.debug(fmt, *args)

        def send_json(self, code: int, obj) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self.send_json(200, {"ok": True, "voices": len(voices.prompts)})
            elif self.path == "/voices":
                self.send_json(200, voices.info)
            else:
                self.send_json(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/tts":
                return self.send_json(404, {"error": "not found"})
            try:
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                text = str(req.get("text", "")).strip()[:MAX_TEXT_CHARS]
                vid = req.get("voice") or next(iter(voices.prompts))
                voices.prompts[vid]
            except (ValueError, KeyError):
                return self.send_json(400, {"error": "need JSON {text, voice}; voices: " + ", ".join(voices.prompts)})

            started = time.perf_counter()
            parts = sentences(normalize(text, voices.lexicon))
            self.send_response(200)
            self.send_header("Content-Type", "audio/pcm")
            self.send_header("X-Sample-Rate", str(SAMPLE_RATE))
            self.end_headers()
            first = None
            try:
                for part in parts:
                    pcm = voices.speak(vid, part)
                    if first is None:
                        first = time.perf_counter() - started
                    self.wfile.write(pcm)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                return  # caller hung up or barged in
            logger.info("voice=%s chars=%d sentences=%d first_audio=%.0fms total=%.0fms", vid, len(text),
                        len(parts), (first or 0) * 1000, (time.perf_counter() - started) * 1000)

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voices", type=Path, default=ROOT / "export" / "omnivoice")
    ap.add_argument("--model", default="k2-fsa/OmniVoice")
    ap.add_argument("--device", default="cuda:0" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--steps", type=int, default=32, help="diffusion steps; fewer is faster, 32 is what was tested")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8031)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    voices = Voices(args.voices, args.model, args.device, args.steps)
    t0 = time.perf_counter()
    voices.speak(next(iter(voices.prompts)), "جی۔")  # warm-up: the first call compiles kernels
    logger.info("warm-up %.1fs", time.perf_counter() - t0)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(voices))
    server.daemon_threads = True
    logger.info("serving %d voice(s) on http://%s:%d (%s)", len(voices.prompts), args.host, args.port, args.device)
    server.serve_forever()


if __name__ == "__main__":
    main()
