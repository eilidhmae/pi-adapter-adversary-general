#!/usr/bin/env bash
# convert-gguf.sh — merged safetensors → GGUF Q4_K_M and Q5_K_M for
# Ollama / llama.cpp consumers. Runs on M5 Max.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY_ENV="${PY_ENV:-$HOME/.pi/agent/venv}"
LLAMA_CPP_DIR="${LLAMA_CPP_DIR:-$HOME/src/llama.cpp}"
MERGED_DIR="$REPO_ROOT/build/merged"
OUT_DIR="$REPO_ROOT/build/release"

# shellcheck disable=SC1091
source "$PY_ENV/bin/activate"

if [[ ! -d "$MERGED_DIR" ]]; then
    echo "ERROR: merged model dir missing: $MERGED_DIR" >&2
    echo "       Run merge.sh first." >&2
    exit 1
fi
if [[ ! -x "$LLAMA_CPP_DIR/build/bin/llama-quantize" ]]; then
    echo "ERROR: llama.cpp not built. Run pi-tools/server/bootstrap-mac.sh first." >&2
    exit 1
fi

mkdir -p "$OUT_DIR"

GGUF_F16="$OUT_DIR/merged-f16.gguf"
GGUF_Q4="$OUT_DIR/merged-q4_k_m.gguf"
GGUF_Q5="$OUT_DIR/merged-q5_k_m.gguf"

echo "==> safetensors → GGUF f16"
python "$LLAMA_CPP_DIR/convert_hf_to_gguf.py" \
    "$MERGED_DIR" \
    --outfile "$GGUF_F16" \
    --outtype f16

echo "==> quantizing → Q4_K_M"
"$LLAMA_CPP_DIR/build/bin/llama-quantize" "$GGUF_F16" "$GGUF_Q4" Q4_K_M

echo "==> quantizing → Q5_K_M"
"$LLAMA_CPP_DIR/build/bin/llama-quantize" "$GGUF_F16" "$GGUF_Q5" Q5_K_M

# We ship the quantized variants only; remove the f16 to save disk.
rm -f "$GGUF_F16"

echo
echo "==> GGUF artifacts in $OUT_DIR"
ls -lh "$OUT_DIR"
echo
echo "    next: ./training/scripts/release.sh <version>"
