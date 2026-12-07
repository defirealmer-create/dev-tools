# Checklist

Acceptance criteria for Verifykit v1.

| ID | Criterion | Status |
|----|-----------|--------|
| V-01 | CLI exposes `scaffold`, `check`, `list-kinds` | Pass |
| V-02 | Kinds: `web-smoke`, `cli-assert`, `file-exists` | Pass |
| V-03 | Each scaffold includes a runnable `scripts/verify.sh` or `.py` | Pass |
| V-04 | `check` fails closed when verify script missing or asserts fail | Pass |
| V-05 | `check --record DIR` writes stdout/stderr/exit_code artifacts | Pass |
| V-06 | Unit tests need no network; web-smoke uses local HTML fixture | Pass |
| V-07 | README day-one + rival honesty vs Promptfoo | Pass |
| V-08 | MIT LICENSE, pytest≥8, `examples/day_one.sh` | Pass |
| V-09 | Docs: ARCHITECTURE.md, CHECKLIST.md | Pass |
| V-10 | README states the exit-code gate and the heuristic’s bypasses | Pass |

## Evidence

- `python3 -m pytest -q` under `verifykit/` (≥8 tests).
- `./examples/day_one.sh` exit 0 after `pip install -e ".[dev]"`.
