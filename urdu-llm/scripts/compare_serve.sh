#!/usr/bin/env bash
# compare_serve.sh : llama-server for scripts/compare_chat.py. Qwen2.5-7B Q4_K_M + lora-c1 (id 0) + lora-v2 (id 1),
# adapters loaded but off by default; each request picks one with its "lora" field. Run in WSL.
set -euo pipefail
cd ~/urdu-llm
S=$(find llama.cpp -name llama-server | head -1)
export LD_LIBRARY_PATH="$(dirname "$S"):$(dirname "$S")/../cudart-llama-b12283-bin-ubuntu-cuda-12.8-x64:${LD_LIBRARY_PATH:-}"
exec "$S" -m models/qwen25/qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf -ngl 99 -c 12288 --parallel 3 --port 8091 \
  -a qwen25-compare --jinja --lora models/lora-c1/lora-c1-f16.gguf,models/lora-v2/lora-v2-f16.gguf --lora-init-without-apply
