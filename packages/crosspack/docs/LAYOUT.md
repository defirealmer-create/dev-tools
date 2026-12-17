# Layout

Exact top-level tree of this package and what each part is for.

```text
crosspack/
├── README.md                 # Install, commands, hosts summary, day one, limits
├── pyproject.toml            # Package metadata, console script, pytest config
├── .gitignore                # Bytecode, eggs, venv, caches, .env — not tracked
├── docs/
│   ├── ARCHITECTURE.md       # Modules, data flow, no-exec guarantee
│   ├── LAYOUT.md             # This file
│   ├── HOSTS.md              # Per-host discovery / destination paths
│   ├── CHECKLIST.md          # Acceptance criteria (Test / Docs / Recheck)
│   ├── TEST_LOG.md           # Independent Test agent run log (not product code)
│   ├── CODEX_RECHECK.md      # Codex-perspective path honesty recheck
│   ├── THEME.md              # Packing-slip GitHub visual language
│   └── assets/
│       ├── banner.svg        # README hero (animated, self-contained)
│       └── terminal-demo.svg # Day-one CLI animation
├── examples/
│   └── day_one.sh            # Editable install + check + paths + dry-run map
├── scripts/
│   ├── demo.sh               # Wrapper → examples/day_one.sh
│   └── test.sh               # Editable install [dev] + pytest -q
├── src/
│   └── crosspack/
│       ├── __init__.py       # __version__
│       ├── cli.py            # check / paths / map entrypoints
│       ├── lint.py           # Skill directory lint (no script execution)
│       ├── hosts.py          # Destination table for four hosts
│       └── map.py            # Dry-run / copy planner
└── tests/
    ├── test_lint.py
    ├── test_hosts.py
    ├── test_map.py
    └── fixtures/             # Intentionally good and bad skills for pytest
        ├── good-skill/
        ├── good-skill-with-script/
        ├── map-source/
        ├── missing-name/
        ├── missing-description/
        ├── bad-name-case/
        ├── name-folder-mismatch/
        ├── broken-frontmatter/
        ├── no-skill-md/
        ├── escaping-ref/
        └── codex-nested/services/demo/.agents/skills/echo-label/
```

## Top-level folders

| Path | Purpose |
|------|---------|
| `docs/` | Human documentation only. No runtime imports. |
| `examples/` | Operator-facing day-one transcript. Executable shell. |
| `scripts/` | Maintainer helpers (`demo`, `test`). Executable shell. |
| `src/crosspack/` | The installable library + CLI. |
| `tests/` | Pytest modules and fixture skill trees. |

## Skill shape (what Crosspack lints)

A skill under test is a directory whose name matches frontmatter `name`, containing:

```text
<skill-name>/
├── SKILL.md          # required — YAML frontmatter + Markdown body
├── scripts/          # optional
├── references/       # optional
└── assets/           # optional
```

Generated local artifacts (`__pycache__/`, `*.egg-info/`, `.pytest_cache/`, `.venv/`, `.env`) must not be committed; see `.gitignore`.
