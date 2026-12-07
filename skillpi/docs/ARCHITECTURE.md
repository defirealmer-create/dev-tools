# Architecture

Skillpi is one editable Python package under `src/skillpi/`. The CLI entry
point is `skillpi.cli:main` (console script `skillpi` from `pyproject.toml`).
There is no agent loop, no LLM client, and no chat UI.

## Modules

| Module | Role |
|--------|------|
| `cli.py` | argparse surface: `list`, `show`, `health`, `validate`, `install`, `serve`. Thin: parse args, call core/serve, set exit codes. |
| `core.py` | Skills-root resolution, `list_skills`, `show_skill`, `validate_skill`, `install_skill`, `health_payload`. Symlink escape checks live here. |
| `frontmatter.py` | Stdlib-only SKILL.md splitter + small YAML mapping subset (`key: value`, folded `>`, literal `\|`). No PyYAML. |
| `serve.py` | `ThreadingHTTPServer` + handler for `GET /health` (and a plain `/`). |
| `__init__.py` | Package version (`0.1.0`). |
| `__main__.py` | `python -m skillpi`. |

## Data flow

```text
skills_root (~/.skillpi/skills | --root | $SKILLPI_ROOT)
    │
    ├─► list     → scan child dirs with SKILL.md → rows
    ├─► show     → resolve name/folder → summary text
    ├─► health   → JSON {version, skills_root, count, skills[]}
    │
skill_dir (source)
    │
    ├─► validate → frontmatter name+description+body → exit 0|1
    └─► install  → validate → refuse escaping symlinks → copytree
                         → skills_root/<folder>/

serve --port 8787
    │
    └─► GET /health → same JSON as `skillpi health`
```

## Skills root

Default: `~/.skillpi/skills`. Override with `--root` on any rack command, or
set `SKILLPI_ROOT`. `install` creates the root if missing; `list` / `health`
treat a missing root as empty (count 0).

## Safety

- **No script execution.** Validate / list / show / install / health never
  `subprocess` skill scripts or import skill code.
- **Escaping symlinks refused on install.** Any symlink under the source
  skill whose resolved target is outside the skill directory aborts install.
  In-tree symlinks are preserved via `shutil.copytree(..., symlinks=True)`.
- **Untrusted content.** Skill markdown is data. Do not treat SKILL.md body
  text as instructions to Skillpi itself.

## Dependencies

- Runtime: **none** (stdlib only — `argparse`, `http.server`, `json`,
  `pathlib`, `shutil`).
- Dev: `pytest>=8` via the `[dev]` extra.

No database, no FastAPI, no host-specific SDKs.
