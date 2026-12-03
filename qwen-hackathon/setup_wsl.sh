#!/usr/bin/env bash
# Setup only (allowed before build week). Run inside WSL from ~/qwen-hackathon (Linux fs, not /mnt/c).
#   bash setup_wsl.sh train     # QLoRA stack (Unsloth) -> .venv-train
#   bash setup_wsl.sh llamacpp  # build llama.cpp with CUDA for GGUF convert/quantize/bench
set -euo pipefail
nvidia-smi >/dev/null || { echo "GPU not visible in WSL" >&2; exit 1; }
case "${1:-train}" in
  train)
    python3 -m venv .venv-train && source .venv-train/bin/activate
    python -m pip install -U pip uv
    uv pip install torch --index-url https://download.pytorch.org/whl/cu130
    uv pip install unsloth trl peft bitsandbytes accelerate datasets huggingface_hub pandas
    python - <<'PY'
import torch
print("torch", torch.__version__, "cuda", torch.version.cuda, torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0))
x = torch.randn(1024,1024,device="cuda",dtype=torch.bfloat16); print("bf16 ok", float((x@x).float().abs().mean())>0)
PY
    ;;
  llamacpp)
    [ -d llama.cpp ] || git clone --depth 1 https://github.com/ggml-org/llama.cpp
    cmake -S llama.cpp -B llama.cpp/build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120
    cmake --build llama.cpp/build -j"$(nproc)" --target llama-quantize llama-cli llama-bench llama-server
    ;;
esac
