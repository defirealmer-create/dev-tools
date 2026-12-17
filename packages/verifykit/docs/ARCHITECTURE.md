# Architecture

Verifykit is one editable Python package under `src/verifykit/`. The CLI entry point is `verifykit.cli:main` (console script `verifykit`). There is no daemon, no network client, and no plugin loader.

## Modules

| Module | Role |
|--------|------|
| `cli.py` | argparse surface: `scaffold`, `check`, `list-kinds`. |
| `kinds.py` | Kind registry (`web-smoke`, `cli-assert`, `file-exists`) with embedded SKILL.md + verify script bodies + extras. |
| `scaffold.py` | Write a kind to a destination skill directory (`--force` overwrites). |
| `check.py` | Locate `scripts/verify.sh` or `scripts/verify.py`, run via subprocess, exit nonzero if the heuristic rejects the script or the script exits nonzero. Optional `--record` artifacts. |
| `__init__.py` | Package version (`0.1.0`). |

## Data flow

```text
verifykit scaffold <kind> [--out DIR] [--force]
        │
        ▼
  kinds → write SKILL.md + scripts/verify.* (+ fixtures / expected)
        ▼
  skill_dir/

verifykit check <skill-dir> [--record DIR]
        │
        ▼
  find scripts/verify.sh | scripts/verify.py
        │  missing → exit 1
        ▼
  subprocess (cwd=skill_dir, VERIFYKIT_SKILL_DIR set)
        │
        ├─ optional record: stdout.txt / stderr.txt / exit_code.txt / meta.txt
        ▼
  exit = script returncode (nonzero stays red)
```

## Exit-code gate contract

1. Missing skill directory → exit 1.
2. Missing verify script → exit 1 (never “pass with warning”).
3. Script nonzero → check nonzero.
4. `--record` does not soften failure; it only preserves evidence.

## Kind contracts (v1)

| Kind | Script | Assert |
|------|--------|--------|
| `web-smoke` | `scripts/verify.py` | `fixtures/smoke.html` contains fixed markers; no HTTP |
| `cli-assert` | `scripts/verify.sh` | default `python3 -c 'print("VERIFYKIT_CLI_OK")'` exit 0 + substring |
| `file-exists` | `scripts/verify.py` | `SKILL.md`, `scripts/verify.py`, `expected/marker.txt` exist |

## Dependencies

- Runtime: Python stdlib only.
- Tests: `pytest>=8` via the `[dev]` extra.

No database, no HTTP client, no model API.
