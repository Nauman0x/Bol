#!/usr/bin/env bash
# serve_v2.sh : llama-server for BOL and the public demo (WSL, port 8080).
# Loads both fine-tuned adapters: id 0 = lora-v2 (latest, 500 dialogues), id 1 = lora-c1 (first fine-tune).
# Default after start: v2 on, c1 off, so BOL (which sends no "lora" field) always gets v2.
# A request can pick a model with  "lora": [{"id":0,"scale":0},{"id":1,"scale":0}]  (= base Qwen2.5-7B), etc.
# BOL: set LLM_BASE_URL=http://localhost:8080/v1 in bol/.env and restart the worker.
# Small context and 2 slots keep VRAM low (~6 GB) next to the Piper TTS server; the system prompt prefix is cached
# per slot, so only the new turn is prefilled on each request.
set -euo pipefail
cd ~/urdu-llm
PORT="${PORT:-8080}"
S=$(find llama.cpp -name llama-server | head -1)
export LD_LIBRARY_PATH="$(dirname "$S"):$(dirname "$S")/../cudart-llama-b12283-bin-ubuntu-cuda-12.8-x64:${LD_LIBRARY_PATH:-}"
"$S" -m models/qwen25/qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf -ngl 99 -c 8192 --parallel 2 --port "$PORT" \
  --host 0.0.0.0 -a urdish-v2 --jinja --lora models/lora-v2/lora-v2-f16.gguf,models/lora-c1/lora-c1-f16.gguf \
  --cache-reuse 256 &
PID=$!
trap 'kill $PID 2>/dev/null' INT TERM
until curl -sf "localhost:$PORT/health" >/dev/null; do kill -0 $PID 2>/dev/null || exit 1; sleep 1; done
# both adapters load at scale 1.0; set the default to v2 only
curl -sf -X POST "localhost:$PORT/lora-adapters" -H 'content-type: application/json' \
  -d '[{"id":0,"scale":1.0},{"id":1,"scale":0.0}]' >/dev/null
echo "serve_v2: ready on :$PORT, default adapter v2 (c1 loaded, off)"
wait $PID
