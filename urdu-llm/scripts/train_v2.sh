#!/usr/bin/env bash
# train_v2.sh : sync the round-1 Urdish dialogue data into the WSL work dir and train LoRA "v2" on it.
# Run from WSL: bash /mnt/c/Users/Ehtesham/Bol/urdu-llm/scripts/train_v2.sh [epochs]
set -euo pipefail
REPO=/mnt/c/Users/Ehtesham/Bol/urdu-llm
WORK=$HOME/urdu-llm
mkdir -p "$WORK/scripts" "$WORK/data/gen" "$WORK/data/sft" "$WORK/data/bakeoff"
cp "$REPO/scripts/train_sft.py" "$REPO/scripts/prompts.py" "$WORK/scripts/"
cp "$REPO/data/gen/businesses.json" "$WORK/data/gen/"
cp "$REPO/data/bakeoff/probe_systems.json" "$WORK/data/bakeoff/"
cp "$REPO/data/sft/train_v2.jsonl" "$WORK/data/sft/"
cd "$WORK"
source .venv-train/bin/activate
nvidia-smi --query-gpu=memory.used,memory.total --format=csv
python scripts/train_sft.py --train data/sft/train_v2.jsonl --out models/lora-v2 --epochs "${1:-2}" --bs 1 --accum 4
echo FINISHED
