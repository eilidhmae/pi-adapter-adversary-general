#!/usr/bin/env bash
# release.sh — package and upload the five artifacts to a GitHub Release.
# Usage: release.sh <version>           e.g. release.sh v1
# Runs on the M5 Max after merge.sh and convert-gguf.sh.

set -euo pipefail

VERSION="${1:?usage: release.sh <version>  (e.g. v1)}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ADAPTER_DIR="$REPO_ROOT/adapters"
RELEASE_DIR="$REPO_ROOT/build/release"
NAME="$(basename "$REPO_ROOT" | sed 's/^pi-adapter-//')"
TAG="${NAME}-${VERSION}"

if ! command -v gh >/dev/null 2>&1; then
    echo "ERROR: gh CLI not found." >&2
    exit 1
fi

# Stage MLX-native and PEFT-compatible adapter exports
cp "$ADAPTER_DIR/adapters.safetensors" "$RELEASE_DIR/adapter-mlx.safetensors"
# PEFT loads the same safetensors when paired with adapter_config.json.
# We name a second copy so consumers don't have to figure out which file is which.
cp "$ADAPTER_DIR/adapters.safetensors" "$RELEASE_DIR/adapter-peft.safetensors"
cp "$REPO_ROOT/adapter_config.json"    "$RELEASE_DIR/adapter_config.json"

# SHA256SUMS over everything we're shipping
( cd "$RELEASE_DIR" && shasum -a 256 \
    adapter-mlx.safetensors \
    adapter-peft.safetensors \
    adapter_config.json \
    merged-q4_k_m.gguf \
    merged-q5_k_m.gguf \
    > SHA256SUMS )

echo "==> staged release artifacts:"
ls -lh "$RELEASE_DIR"

if ! git -C "$REPO_ROOT" rev-parse "$TAG" >/dev/null 2>&1; then
    echo "==> creating tag $TAG"
    git -C "$REPO_ROOT" tag -a "$TAG" -m "Release $TAG"
    git -C "$REPO_ROOT" push origin "$TAG"
fi

echo "==> creating GitHub release $TAG"
gh release create "$TAG" \
    --title "$TAG" \
    --notes "See DATASHEET.md and eval/results/ for the metrics for this release." \
    "$RELEASE_DIR/adapter-mlx.safetensors" \
    "$RELEASE_DIR/adapter-peft.safetensors" \
    "$RELEASE_DIR/adapter_config.json" \
    "$RELEASE_DIR/merged-q4_k_m.gguf" \
    "$RELEASE_DIR/merged-q5_k_m.gguf" \
    "$RELEASE_DIR/SHA256SUMS"

echo
echo "==> released: https://github.com/eilidhmae/pi-adapter-${NAME}/releases/tag/${TAG}"
echo "    dogfood: pull adapter-mlx.safetensors back to ~/models/adapters/${NAME}/"
