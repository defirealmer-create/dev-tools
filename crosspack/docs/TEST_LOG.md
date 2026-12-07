# Crosspack test log

Agent: Test (independent). Branch: `cursor/crosspack-7723`. Date: 2026-12-07. No product code changes. No commit.

## Commands

```bash
cd /agent/repos/Hunter/crosspack
pip install -e ".[dev]"
pytest -q
./scripts/test.sh
./examples/day_one.sh
```

## Outcomes

| Step | Result |
|------|--------|
| `pip install -e ".[dev]"` | OK (editable `crosspack==0.1.0`) |
| `pytest -q` | **26 passed** in ~0.05s |
| `./scripts/test.sh` | **26 passed** (reinstall + pytest) |
| `./examples/day_one.sh` | **exit 0** — check ok; paths for claude/codex/grok/cursor; map dry-run `would_copy` |

## Manual acceptance

### `crosspack check` fixtures

| Fixture | Expected | Actual |
|---------|----------|--------|
| good-skill | exit 0 | 0 |
| good-skill-with-script | exit 0 | 0 |
| missing-name | fail | exit 1 |
| missing-description | fail | exit 1 |
| bad-name-case | fail | exit 1 |
| name-folder-mismatch | fail | exit 1 |
| no-skill-md | fail | exit 1 |
| broken-frontmatter | fail | exit 1 |
| escaping-ref | fail | exit 1 |

### `crosspack paths`

Lists Claude, Codex, Grok, Cursor (project + user). Shared label on `.agents/skills` rows. `--path cursor-native` → Cursor project `.cursor/skills/...`.

### `crosspack map`

- Dry-run: prints rows (`would_copy`); no filesystem writes under project root.
- `--write`: creates destinations; source SHA256 fingerprint unchanged.
- Occupied dest without `--force`: `conflict`, ok=False; with `--force`: `copied`.

### Script non-execution

Replaced `good-skill-with-script/scripts/echo_hello.sh` temporarily with a marker-writing script; ran `check` + `map` (dry-run). Marker file **absent**. `rg` over `src/crosspack` found no `subprocess` / `Popen` / `os.system` / `os.exec`. Fixture restored; pytest still 26 passed.

## Checklist

Updated Test column for C-01..C-06 and H-01..H-03 → all **Pass**. Recheck left blank.
