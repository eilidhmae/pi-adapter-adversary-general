#!/usr/bin/env python3
"""eval.py — adversary-general format-compliance + verdict-agreement scoring.

Format compliance for adversary-general = the assistant's output contains
a parseable `adversary-review` fenced YAML block matching the v1 schema.

Verdict agreement = trained adapter's verdict matches the held-out
consensus verdict. Finding-level agreement counts overlapping
(file, line range, category) tuples.

Runs on M5 Max (mlx_lm to load adapter). The schema check is a
self-contained Python port of `extensions/adversary-parse.ts` and is
intentionally strict — keep it in sync if the schema ever moves to v2.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TEST = REPO_ROOT / "datasets" / "test.jsonl"
DEFAULT_ADAPTER = REPO_ROOT / "adapters"
RESULTS_DIR = REPO_ROOT / "eval" / "results"

FENCE_RE = re.compile(r"```adversary-review\s*\n([\s\S]*?)\n```")
ALLOWED_VERDICTS = {"PASS", "CONCERNS", "FAIL"}
ALLOWED_CONFIDENCE = {"high", "medium", "low"}
ALLOWED_SEVERITY = {"critical", "major", "minor"}
ALLOWED_CATEGORIES = {
    "race-condition", "error-handling", "resource-leak", "security",
    "correctness", "idiom", "performance", "maintainability",
}


def version_tag() -> str:
    try:
        out = subprocess.run(
            ["git", "describe", "--tags", "--always"],
            cwd=REPO_ROOT, capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


def parse_review(text: str) -> dict | None:
    """Tiny YAML reader for the adversary-review block. Strict on schema."""
    m = FENCE_RE.search(text)
    if not m:
        return None
    try:
        import yaml
    except ImportError:
        print("ERROR: pyyaml needed for eval. uv pip install pyyaml", file=sys.stderr)
        sys.exit(1)
    try:
        data = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return None
    if not isinstance(data, dict):
        return None
    if data.get("verdict") not in ALLOWED_VERDICTS:
        return None
    if data.get("confidence") not in ALLOWED_CONFIDENCE:
        return None
    findings = data.get("findings") or []
    if not isinstance(findings, list):
        return None
    for f in findings:
        if not isinstance(f, dict):
            return None
        if f.get("severity") not in ALLOWED_SEVERITY:
            return None
        if f.get("category") not in ALLOWED_CATEGORIES:
            return None
        if not isinstance(f.get("line"), int):
            return None
    return data


def finding_key(f: dict) -> tuple[str, int, int, str]:
    return (f.get("file", ""), int(f.get("line", 0)),
            int(f.get("line_end", f.get("line", 0))), f.get("category", ""))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", type=Path, default=DEFAULT_TEST)
    parser.add_argument("--adapter", type=Path, default=DEFAULT_ADAPTER)
    parser.add_argument("--base", type=Path,
                        default=Path.home() / "models" / "qwen3-coder-7b-4bit")
    parser.add_argument("--max-tokens", type=int, default=1024)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--compare-to", type=Path, default=None)
    args = parser.parse_args()

    try:
        from mlx_lm import load, generate
    except ImportError:
        print("ERROR: mlx_lm not installed. Run on Apple Silicon.", file=sys.stderr)
        sys.exit(1)

    model, tokenizer = load(str(args.base), adapter_path=str(args.adapter))

    examples = [json.loads(line) for line in args.test.read_text().splitlines() if line.strip()]
    if args.limit:
        examples = examples[: args.limit]

    parse_pass = verdict_pass = 0
    finding_overlap_total = finding_gold_total = 0

    for i, ex in enumerate(examples):
        msgs = ex["messages"]
        prompt = tokenizer.apply_chat_template(msgs[:-1], tokenize=False, add_generation_prompt=True)
        gold_text = msgs[-1]["content"]
        gold = parse_review(gold_text)
        out = generate(model, tokenizer, prompt=prompt, max_tokens=args.max_tokens, verbose=False)
        pred = parse_review(out)

        if pred is not None:
            parse_pass += 1
            if gold is not None and pred["verdict"] == gold["verdict"]:
                verdict_pass += 1
            if gold is not None:
                gold_keys = {finding_key(f) for f in (gold.get("findings") or [])}
                pred_keys = {finding_key(f) for f in (pred.get("findings") or [])}
                finding_overlap_total += len(gold_keys & pred_keys)
                finding_gold_total += len(gold_keys)
        if i % 10 == 0:
            print(f"  [{i}/{len(examples)}]  parse={parse_pass}  verdict_match={verdict_pass}", flush=True)

    n = max(1, len(examples))
    summary = {
        "version": version_tag(),
        "adapter": str(args.adapter),
        "base": str(args.base),
        "test_set": str(args.test),
        "n_examples": len(examples),
        "format_compliance_rate": parse_pass / n,
        "verdict_agreement_rate": verdict_pass / n,
        "finding_recall": (finding_overlap_total / finding_gold_total
                           if finding_gold_total else None),
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS_DIR / f"{summary['version']}.json"
    out_path.write_text(json.dumps(summary, indent=2))

    print()
    print(json.dumps(summary, indent=2))
    print(f"\nWrote {out_path}")

    if args.compare_to and args.compare_to.exists():
        prev = json.loads(args.compare_to.read_text())
        for k in ("format_compliance_rate", "verdict_agreement_rate", "finding_recall"):
            if k in prev and k in summary and summary[k] is not None and prev[k] is not None:
                print(f"  delta {k}: {summary[k] - prev[k]:+.4f}")


if __name__ == "__main__":
    main()
