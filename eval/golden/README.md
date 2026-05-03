# eval/golden/

Hand-curated, version-controlled prompts that pin the adapter's
expected behavior. Used by `eval.py` for format-compliance scoring and
for spot-checking regressions across releases.

Format: one JSON file per prompt, like:

```json
{
  "id": "go-table-test-001",
  "prompt": "Write a table-driven test for ParseConfig in pkg/config.",
  "must_contain": ["func Test", "tests :="],
  "must_not_contain": ["panic("],
  "format_compliance": "valid_go"
}
```

Keep each file under ~2 KB. Cover the three behaviors that matter most
for the adapter's role; do not try to be exhaustive.
