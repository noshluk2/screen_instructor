#!/usr/bin/env bash
set -e
cd "$HOME/qwen3_tts_local"
source .venv/bin/activate

export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1

python test_clone.py
