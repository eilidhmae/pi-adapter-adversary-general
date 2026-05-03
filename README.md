# pi-adapter-adversary-general

LoRA adapter for `mlx-community/Qwen3-Coder-7B-Instruct-4bit` specialized
for the **adversary role** in the [pi-tools](https://github.com/eilidhmae/pi-tools)
harness: read-only code review producing structured verdicts in the
`adversary-review` YAML schema (see `pi-tools/skills/adversary/SKILL.md`).

Language-agnostic. Composes with any worker domain — when reviewing Go
code, the adversary adapter handles the verdict structure while the file
context provides the language detail.

## How it's trained

This adapter is **capture-driven**. The training data accumulates
automatically while you use pi-tools normally:

1. The pi adversary skill emits a structured `adversary-review` YAML
   block on every review.
2. `extensions/quorum.ts` runs peer adversaries on CONCERNS/FAIL.
3. `extensions/adversary-capture.ts` writes a tier-classified record to
   `~/.pi/agent/training/adversary-captures/tier-{1,2,3}.jsonl`.
4. `training/scripts/build-dataset.py` (in this repo) reads those
   captures and emits chat-format JSONL for `mlx_lm.lora`.

| Tier | Source                                                                 |
| ---- | ---------------------------------------------------------------------- |
| 1    | Heterogeneous models agree on verdict AND finding (file:line:category) |
| 2    | Same model, temperature-diverse, agree on verdict AND finding          |
| 3    | Verdict-only agreement, same model — used for negative-example mining   |

The adapter does not invent quality beyond the base model's ceiling — it
sharpens the format, structure, and consistency of reviews. Run it inside
the heterogeneous quorum to keep raising the floor.

## Install (Apple Silicon)

```bash
mkdir -p ~/models/adapters/adversary-general
gh release download adversary-general-v1 \
    -R eilidhmae/pi-adapter-adversary-general \
    -p 'adapter-mlx.safetensors' -p 'adapter_config.json' \
    -D ~/models/adapters/adversary-general/
```

Add to `pi-tools/server/mlx-lm-multi/adapters.conf`:

```
adversary  8082  ~/models/adapters/adversary-general
```

## Use with pi

```bash
pi --provider local-mlx --model qwen3-coder-7b+adversary \
    --tools read,grep,ls,bash --no-write --no-edit \
    /skill:adversary
```

Or via the `adversary-pass.sh` shorthand:

```bash
bash ~/.pi/agent/tools/adversary-pass.sh src/auth.go --adapter
```

## Eval targets (v1)

- `adversary-review` block parse rate: ≥ 95%
- Verdict agreement with held-out consensus: ≥ 80%
- Finding-level agreement (file:line:category): ≥ 50%

## Reproducing

```bash
# Captures must exist; accumulate them by using pi-tools normally
ls ~/.pi/agent/training/adversary-captures/

./training/scripts/build-dataset.py
./training/scripts/train.sh
./training/scripts/eval.py
./training/scripts/merge.sh
./training/scripts/convert-gguf.sh
./training/scripts/release.sh v1
```

## License

MIT. See [`LICENSE`](LICENSE).
