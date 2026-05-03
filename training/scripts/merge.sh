#!/usr/bin/env bash
# merge.sh — fuse the trained adapter into the base model and write a
# merged safetensors model suitable for GGUF conversion or PEFT distribution.
# Runs on M5 Max.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY_ENV="${PY_ENV:-$HOME/.pi/agent/venv}"
BASE_MODEL_DIR="${BASE_MODEL_DIR:-$HOME/models/qwen3-coder-7b-4bit}"
ADAPTER_DIR="$REPO_ROOT/adapters"
MERGED_DIR="$REPO_ROOT/build/merged"

# shellcheck disable=SC1091
source "$PY_ENV/bin/activate"

if [[ ! -f "$ADAPTER_DIR/adapters.safetensors" ]]; then
    echo "ERROR: adapter weights not found at $ADAPTER_DIR/adapters.safetensors" >&2
    echo "       Run train.sh first." >&2
    exit 1
fi

mkdir -p "$MERGED_DIR"

echo "==> fusing adapter into base"
echo "    base     : $BASE_MODEL_DIR"
echo "    adapter  : $ADAPTER_DIR"
echo "    merged   : $MERGED_DIR"

mlx_lm.fuse \
    --model "$BASE_MODEL_DIR" \
    --adapter-path "$ADAPTER_DIR" \
    --save-path "$MERGED_DIR" \
    --de-quantize

echo
echo "==> merged model written to $MERGED_DIR"
echo "    next: ./training/scripts/convert-gguf.sh"
