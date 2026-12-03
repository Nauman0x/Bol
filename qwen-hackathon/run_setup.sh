#!/usr/bin/env bash
set -u
mkdir -p ~/qwen-hackathon && cd ~/qwen-hackathon
cp /mnt/c/Users/Ehtesham/Bol/qwen-hackathon/setup_wsl.sh .
cp -r /mnt/c/Users/Ehtesham/Bol/qwen-hackathon/train .
sed -i 's/\r$//' setup_wsl.sh train/*.py
bash setup_wsl.sh train > setup_train.log 2>&1
bash setup_wsl.sh llamacpp > setup_llamacpp.log 2>&1
echo DONE >> setup_llamacpp.log
