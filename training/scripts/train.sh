#!/usr/bin/env bash
# train.sh — wraps mlx_lm.lora with this adapter's config.yaml.
# Runs on the M5 Max (or any Apple Silicon with mlx-lm installed).

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CONFIG="$REPO_ROOT/training/config.yaml"
PY_ENV="${PY_ENV:-$HOME/.pi/agent/venv}"
BASE_MODEL_DIR="${BASE_MODEL_DIR:-$HOME/models/qwen3-coder-7b-4bit}"

if [[ ! -d "$PY_ENV" ]]; then
    echo "ERROR: venv not found at $PY_ENV. Run pi-tools/server/bootstrap-mac.sh" >&2
    exit 1
fi
# shellcheck disable=SC1091
source "$PY_ENV/bin/activate"

if [[ ! -d "$BASE_MODEL_DIR" ]]; then
    echo "ERROR: base model not found at $BASE_MODEL_DIR" >&2
    exit 1
fi

if [[ ! -s "$REPO_ROOT/datasets/train.jsonl" ]]; then
    echo "ERROR: datasets/train.jsonl is empty or missing." >&2
    echo "       Run training/scripts/build-dataset.py first." >&2
    exit 1
fi

mkdir -p "$REPO_ROOT/adapters"

echo "==> training $(basename "$REPO_ROOT")"
echo "    base    : $BASE_MODEL_DIR"
echo "    config  : $CONFIG"
echo "    output  : $REPO_ROOT/adapters/"

cd "$REPO_ROOT"

# mlx_lm.lora reads its config-file form for richer hyperparams.
# The CLI flag form below is equivalent for the most common knobs.
mlx_lm.lora \
    --model "$BASE_MODEL_DIR" \
    --train \
    --data "$REPO_ROOT/datasets" \
    --config "$CONFIG" \
    --adapter-path "$REPO_ROOT/adapters"

echo
echo "==> training complete"
echo "    weights : $REPO_ROOT/adapters/adapters.safetensors"
echo "    next    : ./training/scripts/eval.py"
