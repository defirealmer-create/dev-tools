# Checklist

Acceptance criteria for Crosspack v1. Test / Recheck columns are owned by those agents — leave their cells alone once filled. Docs marks coverage from this documentation pass. Org checks tree shape against [`LAYOUT.md`](LAYOUT.md).

| ID | Criterion | Test | Docs | Recheck |
|----|-----------|------|------|---------|
| C-01 | Lint good → exit 0; bad fixtures → non-zero | Pass | Pass | Pass — good-skill 0; escaping-ref / missing-name 1 |
| C-02 | Map dry-run stable; `--write` / `--force` behavior documented and tested | Pass | Pass | Pass — dry-run/write/force ok; `--host all` coalesces shared paths as `shared_ok` (28 pytest) |
| C-03 | Day-one transcript (`examples/day_one.sh`) documented and runnable | Pass | Pass | Pass — `./examples/day_one.sh` exit 0 |
| C-04 | README honesty vs live CLI (`check` / `paths` / `map` flags and limits) | Pass | Pass | Pass — flags/exit codes match `cli.py` |
| C-05 | No secrets in tree (no `.env`, no committed credentials) | Pass | Pass | Pass — no `.env` / key files; gitignore covers `.env*` |
| C-06 | Tree cleanliness (no `__pycache__`, no egg-info, no stray junk tracked) | Pass | Pass | Pass — local artifacts gitignored (`check-ignore` ok) |
| H-01 | HOSTS.md paths match `hosts.py` for Claude / Codex / Grok / Cursor | Pass | Pass | Pass — table == `destinations_for` |
| H-02 | `.agents/skills` labeled **shared** for Codex + Cursor in docs and CLI | Pass | Pass | Pass — four shared rows in `paths` |
| H-03 | Cursor `--path cursor-native` → `.cursor/skills/`; Grok uses `.grok/skills` only | Pass | Pass | Pass — live `paths` output matches |
| Org | On-disk package tree matches [`LAYOUT.md`](LAYOUT.md) | Pass | Pass | Pass — top-level + fixtures match LAYOUT |

Test column: Test agent (26 pytest + day_one; [`TEST_LOG.md`](TEST_LOG.md)). Docs column: Docs/org. Recheck: independent second pass 2026-12-07 (this file).

## Docs coverage notes

- **C-01** — README `check` section + fixtures table; ARCHITECTURE lint flow.
- **C-02** — README `map` flags/actions; ARCHITECTURE map branch.
- **C-03** — README Day one + Scripts table.
- **C-04** — README “What it is not” + command sections aligned to `cli.py`.
- **C-05 / C-06** — LAYOUT + `.gitignore`; Org row for tree.
- **H-01–H-03** — HOSTS.md tables and Cursor/Grok sections.

Test evidence: [`TEST_LOG.md`](TEST_LOG.md).

## Recheck notes

Independent recheck on `cursor/crosspack-7723` (2026-12-07). Did not trust Test/Docs alone; re-ran commands.

| Step | Result |
|------|--------|
| `pip install -e ".[dev]"` + `python3 -m pytest -q` | **28 passed** (after shared_ok fix) |
| `./examples/day_one.sh` | exit 0 |
| Spot-check `check` | good-skill / good-skill-with-script → 0; escaping-ref / missing-name → 1 |
| `map` dry-run `map-source` | all `would_copy`; source SHA256 unchanged; no project dest dirs created |
| `map --write` / conflict / `--force` | copied → conflict+exit 1 → force copied; source SHA unchanged |
| `paths` | four hosts; shared on `.agents/skills`; `--path cursor-native` → `.cursor/skills/` |
| No skill-script execution | marker script under `good-skill-with-script`; check+map dry-run → marker absent; no `subprocess`/`Popen`/`os.system` in `src/crosspack` |
| Tree | no `.env`/credentials; `__pycache__` / `*.egg-info` / `.pytest_cache` present after install but `git check-ignore` |

**C-02 fix (post-recheck):** Shared Codex/Cursor `.agents/skills` paths now coalesce in one `map` run — first row `copied`/`would_copy`, later rows `shared_ok`. Regression: `test_host_all_write_coalesces_shared_agents_skills`.

**Doc mismatch (non-blocking, still open):** `ARCHITECTURE.md` symlink wording — `symlinks=False` dereferences; dest gets file content, not symlink nodes.
