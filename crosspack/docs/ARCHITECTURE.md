# Architecture

Crosspack is one editable Python package under `src/crosspack/`. The CLI entry point is `crosspack.cli:main` (console script `crosspack` from `pyproject.toml`). There is no daemon, no network client, and no plugin loader.

## Modules

| Module | Role |
|--------|------|
| `cli.py` | argparse surface: `check`, `paths`, `map`. Thin: parse args, call lint/hosts/map, print rows, set exit codes. |
| `lint.py` | `check_skill(path) → LintResult`. Reads `SKILL.md`, parses YAML with `yaml.safe_load`, validates name/description/body, scans declared resource paths, then walks the *entire* skill tree for path/symlink escapes (not only `scripts/` / `references/` / `assets/`). |
| `hosts.py` | Versioned destination table. `HOSTS = ("claude", "codex", "grok", "cursor")`. Builds `Destination` rows (host, scope, path template, optional `shared` label). `format_paths_row` prints the stable CLI line. |
| `map.py` | `map_skill(...) → MapResult`. Always lints first. Dry-run emits `would_copy` / `shared_ok` / `conflict` / `skip`. With `--write`, rejects escaping symlinks then `copytree(..., symlinks=True)` (preserves link nodes; does not dereference outside content). Duplicate absolute destinations in one run (Codex+Cursor `.agents/skills`) become `shared_ok` after the first copy. |
| `__init__.py` | Package version (`0.1.0`). |

## Data flow

```text
skill_dir
    │
    ▼
 check_skill (lint.py)
    │  reads SKILL.md + resource tree only
    │  never subprocess / never import skill code
    ▼
 LintResult { ok, name, description, errors }
    │
    ├─► check  → print ok / errors → exit 0|1
    │
    ├─► paths  → all_destinations(+ cursor_path)
    │              → format_paths_row(name or folder)
    │              → exit 0 if lint ok else 1
    │
    └─► map    → require lint.ok and name
                   → destinations_for / all_destinations
                   → for each Destination:
                        dry-run: would_copy | shared_ok | conflict | skip
                        write:   copytree → copied  (or refuse without --force)
```

`paths` still prints destinations when lint fails (using the folder name if `name` is missing) so you can inspect targets while fixing frontmatter. `map` refuses to plan or write until lint passes and a name is available.

## Cursor path switch

Default Cursor project destination is the shared `.agents/skills/<name>/` path. Passing `--path cursor-native` on `paths` or `map` flips only that project row to `.cursor/skills/<name>/`. User-scope Cursor destinations stay `~/.cursor/skills/<name>/` and `~/.agents/skills/<name>/`.

## No script execution guarantee

`check` and `map` (including dry-run and `--write`) never run skill scripts:

- Lint opens files and walks the tree; it does not `subprocess`, `exec`, or import anything from the skill.
- Map copies bytes with `shutil.copytree` / `copy2`. Preserving a script’s execute bit is not the same as running it.
- Day-one and demo scripts invoke the Crosspack CLI only; they do not invoke fixture scripts.

If a skill’s body mentions `scripts/foo.sh`, lint may verify that path exists and stays inside the skill root. It will not execute `foo.sh`.

## Dependencies

- Runtime: `PyYAML` (frontmatter parse only).
- Stdlib: `argparse`, `pathlib`, `re`, `shutil`, `stat`.
- Tests: `pytest` via the `[dev]` extra.

No database, no HTTP, no host-specific SDKs.
