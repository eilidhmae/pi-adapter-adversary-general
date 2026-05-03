# DATASHEET — pi-adapter-adversary-general

## Identity

- **Adapter name**: `adversary-general`
- **Base model**: `mlx-community/Qwen3-Coder-7B-Instruct-4bit`
- **License**: MIT
- **Composes with role**: adversary (always); language-agnostic

## Intended use

Specialist for the pi-tools adversary role: structured, schema-compliant
code review with verdict + findings in the `adversary-review` YAML
block. Designed to be one of N members in a heterogeneous quorum, not
to replace the quorum.

## Out of scope

- Code generation. This is a reviewer, not a writer.
- Single-source-of-truth verdicts on safety-critical code without human
  review.
- General chat / open-ended Q&A.

## Training data — capture-driven

Source: `~/.pi/agent/training/adversary-captures/tier-{1,2,3}.jsonl`,
populated by `pi-tools/extensions/adversary-capture.ts` while the
harness runs normal adversary quorum reviews.

Tier policy:

| Tier | Condition                                                         | Used for                                  |
| ---- | ----------------------------------------------------------------- | ----------------------------------------- |
| 1    | ≥2 distinct base models agree on verdict AND finding              | Primary training signal (full weight)     |
| 2    | Same model, temperature-diverse, agree on verdict AND finding     | Augmentation (downweight 0.5×)            |
| 3    | Verdict-only agreement, same model                                 | Negative-example mining (manual review)   |

Anchor examples: `tools/bash/adversary-check.sh` mechanical-tool failures
(go vet, staticcheck, etc.) tagged as ground truth, preserved verbatim.

## Bias mitigations

The capture pipeline runs the heterogeneous quorum (multiple base
models). Without that, self-distillation entrenches the base model's
biases. Operators who train this adapter on a homogeneous quorum will
sharpen format compliance but not quality.

## Hyperparameters

| Knob                  | Value                          |
| --------------------- | ------------------------------ |
| Method                | LoRA on 4-bit base (QLoRA)     |
| Rank / alpha          | 16 / 32                        |
| Target modules        | q_proj, k_proj, v_proj, o_proj |
| LoRA layers           | 16                             |
| Iterations            | 1500                           |
| Batch size            | 4                              |
| Max sequence length   | 4096                           |
| Learning rate         | 1e-5                           |
| Optimizer             | AdamW (weight_decay=0.01)      |
| Gradient checkpoint   | on                             |
| Seed                  | 42                             |

## Evaluation

| Metric                                                   | v1 target | v1 actual |
| -------------------------------------------------------- | --------- | --------- |
| `adversary-review` block parse rate                      | ≥ 95%     | TBD       |
| Held-out verdict agreement with consensus                | ≥ 80%     | TBD       |
| Held-out finding-level agreement (file:line:category)    | ≥ 50%     | TBD       |
| Token-overlap loss proxy                                 | base − 5% | TBD       |

Per-version scores in `eval/results/`.

## Schema commitment

The `adversary-review` YAML schema is **v1 and frozen**. Changing it
invalidates the entire capture dataset. Lock for ≥ 6 months from first
release.

## Versioning

- v1.0: initial release once enough Tier-1+2 captures accumulate
  (~500 records minimum).
- v1.x: re-train with growing capture set, no schema change.
- v2.x: schema migration; requires tooling to convert old captures.

## Reproducibility

```bash
git checkout adversary-general-v1
./training/scripts/build-dataset.py \
    --captures ~/.pi/agent/training/adversary-captures \
    --seed 42
./training/scripts/train.sh
./training/scripts/eval.py --compare-to eval/results/adversary-general-v1.json
```

Eval scores must match within ±1% given the same captures.
