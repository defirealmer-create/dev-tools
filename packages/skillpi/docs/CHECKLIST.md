# Checklist

Acceptance criteria for Skillpi v1.

| ID | Criterion | Test | Docs |
|----|-----------|------|------|
| S-01 | `validate` good → exit 0; bad fixtures → non-zero | Pass | Pass |
| S-02 | `list` / `show` / `health` against an installed skill | Pass | Pass |
| S-03 | `install` copies into skills root; refuses escaping symlinks | Pass | Pass |
| S-04 | `serve` exposes `GET /health` JSON (stdlib) | Pass | Pass |
| S-05 | Day-one transcript (`examples/day_one.sh`) runnable | Pass | Pass |
| S-06 | README honesty vs OpenClaw (rack ≠ chat brain) | — | Pass |
| S-07 | Zero runtime deps; MIT LICENSE; pytest ≥8 | Pass | Pass |
| S-08 | No secrets in tree (no `.env`, no credentials) | Pass | Pass |
| S-09 | Differentiated: no LLM chat UI; no agent loop | — | Pass |
| S-10 | README states the rack job and the limits (no chat, no script execution) | — | Pass |

## Docs coverage notes

- **S-01** — README `validate`; ARCHITECTURE validate branch; fixtures under `tests/fixtures/`.
- **S-02** — README command sections; ARCHITECTURE data flow.
- **S-03** — README `install`; ARCHITECTURE safety section.
- **S-04** — README `serve`; ARCHITECTURE `serve.py`.
- **S-05** — README Day one + `examples/day_one.sh`.
- **S-06 / S-09** — README “What it is (and is not)” + rival honesty.
- **S-07** — `pyproject.toml` empty `dependencies`, `dev = ["pytest>=8.0"]`, LICENSE.
- **S-08** — `.gitignore` covers `.env*`.
- **S-10** — README “What it is (and is not)” and the OpenClaw section.

## Recheck notes

Local pass on `cursor/skillpi-7723` (2026-12-07):

| Step | Result |
|------|--------|
| `pip install -e ".[dev]"` + `python3 -m pytest -q` | **23 passed** |
| `./examples/day_one.sh` | exit 0 |
| Spot-check `validate` | good-skill → 0; missing-name / empty-body → 1 |
| `install` + escaping symlink | refused; destination not created |
| `serve` `/health` | 200 JSON with count/skills; `/nope` → 404 |
| Tree | no `.env` / credentials; runtime deps empty in `pyproject.toml` |
