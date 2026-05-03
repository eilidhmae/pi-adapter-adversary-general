#!/usr/bin/env python3
"""build-dataset.py — adversary capture records → train/valid/test JSONL.

Reads `~/.pi/agent/training/adversary-captures/tier-{1,2,3}.jsonl`
(produced by pi-tools/extensions/adversary-capture.ts) and emits chat-
format JSONL records for mlx_lm.lora.

The assistant target is the structured `adversary-review` YAML block
exactly as the parser expects it. The model learns to produce
schema-compliant output natively.

Tier weighting via duplication: tier-1 records appear 1× (canonical),
tier-2 records appear 1× (or downweighted by --tier2-weight),
tier-3 records are excluded by default (use --include-tier3 if you
have hand-validated them).

Runs anywhere with Python 3.10+.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Iterator

REPO_ROOT = Path(__file__).resolve().parents[2]
DATASETS_DIR = REPO_ROOT / "datasets"
PROMPT_FILE = REPO_ROOT / "training" / "prompt-template.md"
DEFAULT_CAPTURES = Path.home() / ".pi/agent/training/adversary-captures"


def load_system_prompt() -> str:
    text = PROMPT_FILE.read_text()
    if "```" in text:
        return text.split("```")[1].strip()
    return text.strip()


def format_findings_yaml(findings: list[dict]) -> str:
    if not findings:
        return "[]"
    lines = []
    for f in findings:
        lines.append(f"  - id: {f['id']}")
        lines.append(f"    severity: {f['severity']}")
        lines.append(f"    category: {f['category']}")
        lines.append(f"    file: {f['file']}")
        lines.append(f"    line: {f['line']}")
        lines.append(f"    line_end: {f.get('line_end', f['line'])}")
        msg = f["message"].strip().replace("\n", " ")
        lines.append(f"    message: >")
        # word-wrap roughly to keep YAML readable
        words = msg.split()
        cur = "      "
        for w in words:
            if len(cur) + 1 + len(w) > 78:
                lines.append(cur)
                cur = "      " + w
            else:
                cur = cur + " " + w if cur.strip() else "      " + w
        if cur.strip():
            lines.append(cur)
        if f.get("suggested_fix"):
            sf = f["suggested_fix"].strip().replace("\n", " ")
            lines.append(f"    suggested_fix: >")
            cur = "      "
            for w in sf.split():
                if len(cur) + 1 + len(w) > 78:
                    lines.append(cur)
                    cur = "      " + w
                else:
                    cur = cur + " " + w if cur.strip() else "      " + w
            if cur.strip():
                lines.append(cur)
    return "\n" + "\n".join(lines)


def render_assistant(record: dict) -> str:
    consensus = record["consensus"]
    artifact = record["artifact"]
    findings = consensus.get("findings", [])
    confidence = "high" if record.get("tier") == 1 else "medium"
    sha = artifact.get("content")
    sha_hex = (
        hashlib.sha256(sha.encode()).hexdigest()[:16] if sha else ""
    )

    yaml_block = (
        "```adversary-review\n"
        f"verdict: {consensus['verdict']}\n"
        f"confidence: {confidence}\n"
        "artifact:\n"
        f"  path: {artifact.get('path') or 'unknown'}\n"
        + (f"  sha256: {sha_hex}\n" if sha_hex else "")
        + "  lines_reviewed: all\n"
        f"findings:{format_findings_yaml(findings)}\n"
        "```"
    )

    intro = (
        f"## Adversary Review\n\n"
        f"**Scope**: {record.get('scope', 'unknown')}\n"
        f"**Verdict**: {consensus['verdict']} "
        f"({len(findings)} finding{'s' if len(findings) != 1 else ''})\n\n"
    )
    return intro + yaml_block


def render_user(record: dict) -> str:
    artifact = record["artifact"]
    content = artifact.get("content") or "(content not captured; review by path only)"
    path = artifact.get("path") or record.get("scope", "unknown")
    return (
        f"Review the artifact below. Emit a structured adversary-review "
        f"block with verdict, confidence, and findings.\n\n"
        f"Path: `{path}`\n\n"
        f"```\n{content[:8000]}\n```"
    )


def iter_capture_files(captures_dir: Path, include_tier3: bool) -> Iterator[Path]:
    for tier in (1, 2):
        p = captures_dir / f"tier-{tier}.jsonl"
        if p.exists():
            yield p
    if include_tier3:
        p = captures_dir / "tier-3.jsonl"
        if p.exists():
            yield p


def partition(key: str) -> str:
    h = int(hashlib.sha256(key.encode()).hexdigest(), 16) % 100
    if h < 80:
        return "train"
    if h < 90:
        return "valid"
    return "test"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--captures", type=Path, default=DEFAULT_CAPTURES)
    parser.add_argument("--out", type=Path, default=DATASETS_DIR)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--include-tier3", action="store_true")
    parser.add_argument("--tier2-weight", type=float, default=1.0,
                        help="Sample tier-2 records at this rate (0.5 = downweight)")
    args = parser.parse_args()

    if not args.captures.exists():
        print(f"captures dir not found: {args.captures}", file=sys.stderr)
        print("Run pi-tools normally to accumulate adversary captures first.")
        sys.exit(1)

    random.seed(args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    system = load_system_prompt()
    splits: dict[str, list[dict]] = {"train": [], "valid": [], "test": []}

    seen_hashes: set[str] = set()
    count = 0

    for capture_file in iter_capture_files(args.captures, args.include_tier3):
        tier = int(capture_file.stem.split("-")[1])
        for line in capture_file.read_text().splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            h = rec.get("hash") or hashlib.sha256(line.encode()).hexdigest()[:16]
            if h in seen_hashes:
                continue
            seen_hashes.add(h)

            if tier == 2 and random.random() > args.tier2_weight:
                continue

            user = render_user(rec)
            assistant = render_assistant(rec)
            example = {
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": assistant},
                ]
            }
            splits[partition(h)].append(example)
            count += 1
            if args.limit and count >= args.limit:
                break
        if args.limit and count >= args.limit:
            break

    for name, rows in splits.items():
        out_path = args.out / f"{name}.jsonl"
        with out_path.open("w") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"  {name:5s}  {len(rows):6d} rows  → {out_path}")

    if count == 0:
        print("\nWARNING: no captures consumed. Use pi-tools with the heterogeneous",
              "quorum (PI_QUORUM_MODELS) to accumulate tier-1 captures faster.")


if __name__ == "__main__":
    main()
