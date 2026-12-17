<p align="center">
  <img src="docs/assets/banner.svg" alt="Crosspack packing-slip banner: one skill crate mapped to Claude, Codex, Grok, and Cursor" width="100%"/>
</p>

<p align="center">
  <strong>One skill folder. Four honest destinations.</strong><br/>
  Lint it. See where it goes. Copy only when you mean to.<br/>
  <em>Built for humans who maintain Agent Skills across more than one coding agent.</em>
</p>

<p align="center">
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-0b0d10?style=flat-square&labelColor=171c24&color=3ecfbe"/>
  <img alt="license" src="https://img.shields.io/badge/license-MIT-0b0d10?style=flat-square&labelColor=171c24&color=e8a54b"/>
  <img alt="hosts" src="https://img.shields.io/badge/hosts-claude%20%7C%20codex%20%7C%20grok%20%7C%20cursor-0b0d10?style=flat-square&labelColor=171c24&color=9fb0c3"/>
  <a href="https://github.com/defirealmer-create/dev-tools"><img alt="dev-tools shelf" src="https://img.shields.io/badge/shelf-dev--tools-0b0d10?style=flat-square&labelColor=171c24&color=e8a54b"/></a>
</p>

---

## Why this helps a human

If you write skills once and use them in Claude Code, Codex, Grok Build, and Cursor, you already know the failure modes:

- the skill lands in the wrong folder and never shows up
- `name` and the folder disagree, so one host loads it and another ignores it
- a `../` reference escapes the skill tree
- a “universal installer” maps Cursor to **rules** (`.mdc`) instead of **skills** (`SKILL.md`)

Crosspack is a small local tool for that person. It answers three plain questions:

1. Is this skill folder portable enough to share?
2. Where would each host look for it?
3. What would a copy do — before any file is written?

It does **not** try to be a marketplace, a coding agent, or “the” skill linter. Those already exist. The helpful part is **honest multi-host path mapping** plus a strict portability check that never runs skill scripts.

---

## Demo

<p align="center">
  <img src="docs/assets/terminal-demo.svg" alt="Animated terminal: crosspack check, paths, and map dry-run" width="920"/>
</p>

```bash
cd crosspack
pip install -e ".[dev]"
./examples/day_one.sh
```

---

## Install

Needs Python 3.10+. From this package directory:

```bash
cd crosspack
pip install -e ".[dev]"
```

Runtime: `PyYAML`. Dev extra: `pytest`.

---

## Commands

### `check`

Lint one skill directory. Exit `0` on pass, non-zero on any error.

```bash
crosspack check path/to/my-skill
# ok: my-skill
```

What it checks (scripts are **never** executed):

- `SKILL.md` exists with closed YAML frontmatter
- required `name` and `description`
- `name` is kebab-case, max 64 chars, equals the folder name
- `description` non-blank, max 1024 chars
- Markdown body after frontmatter is non-empty
- declared resource paths + the **full** skill tree are scanned for escapes
  (symlinks/paths that resolve outside the skill root fail `check`)

### `paths`

```bash
crosspack paths path/to/my-skill
crosspack paths path/to/my-skill --path cursor-native
```

```text
host | scope | destination
host | scope | destination | shared
```

`--path cursor-native` switches Cursor’s **project** path from `.agents/skills/<name>/` to `.cursor/skills/<name>/`.

### `map`

Dry-run by default. Lint must pass before any plan or write.

```bash
crosspack map path/to/my-skill
crosspack map path/to/my-skill --host claude
crosspack map path/to/my-skill --write
crosspack map path/to/my-skill --write --force
```

| Flag | Meaning |
|------|---------|
| `--host` | `all` (default), or `claude` / `codex` / `grok` / `cursor` |
| `--write` | copy the skill tree into **project** destinations only |
| `--user` | also copy into `~/.claude`, `~/.agents`, `~/.cursor`, and `~/.grok` (off by default) |
| `--force` | allow overwrite |
| `--path cursor-native` | Cursor project path → `.cursor/skills/` |

Actions: `would_copy`, `copied`, `shared_ok`, `conflict`, `skip`.  
When Codex and Cursor share `.agents/skills/<name>/`, the first row copies and later rows are `shared_ok` — not a false conflict.

`--write` without `--user` does **not** touch `~/.claude`, `~/.agents`,
`~/.cursor`, or `~/.grok`. Pass `--user` to copy into those home directories.

`--force` stages then swaps (does not wipe-first). A backup left behind after
a successful swap is not reported as a failed copy. Symlink destinations are
replaced as nodes (not followed). Dry-run exits nonzero if any row would
`conflict`. Map refuses when the skill source sits inside the destination tree.
Absolute symlinks inside the skill fail `check` (they would still point at
the source tree after copy). `paths` prints no destination rows when the
skill directory does not exist.

---

## Hosts

| Host | Project | User | Notes |
|------|---------|------|-------|
| Claude Code | `.claude/skills/<name>/` | `~/.claude/skills/<name>/` | Host-specific |
| Codex | `.agents/skills/<name>/` | `~/.agents/skills/<name>/` | **shared** |
| Grok Build | `.grok/skills/<name>/` | `~/.grok/skills/<name>/` | Grok-only here |
| Cursor (default) | `.agents/skills/<name>/` | `~/.cursor/skills/` + `~/.agents/skills/` | shared project/user where noted |
| Cursor (`cursor-native`) | `.cursor/skills/<name>/` | same user paths | project not shared |

Detail: [`docs/HOSTS.md`](docs/HOSTS.md).

---

## Day one & tests

```bash
./examples/day_one.sh   # install + check + paths + dry-run map
./scripts/test.sh       # pytest
```

Fixtures under `tests/fixtures/` cover good skills, broken frontmatter, name mismatches, escaping refs, and nested Codex-style trees.

---

## Docs

| Doc | What |
|-----|------|
| [`docs/THEME.md`](docs/THEME.md) | Packing-slip visual language (this GitHub look) |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Modules and data flow |
| [`docs/LAYOUT.md`](docs/LAYOUT.md) | Package tree |
| [`docs/HOSTS.md`](docs/HOSTS.md) | Path table + rival honesty |
| [`docs/CHECKLIST.md`](docs/CHECKLIST.md) | Multi-agent acceptance log |

---

## What it is not

Not a skill marketplace. Not a new agent runtime. Not a full replacement for `skills-ref validate` or [check-skills](https://github.com/spences10/check-skills). It does not call host APIs and does not execute packaged scripts during `check` or `map`.

## How this differs from nearby tools

[`agent-skills-lint`](https://github.com/swarmclawai/agent-skills-lint) inspired later ideas (`--json`, collisions). We stay different: Cursor maps to **Agent Skills folders** (not `.cursor/rules/*.mdc`); **Grok** is included; dry-run is default; scripts never run during check/map. Marketplaces like [skills.md](https://skills.md/) distribute content — Crosspack only checks and places a folder you already have.

---

<p align="center">
  <sub>PACKING SLIP THEME · dry-run by default · scripts never run during check or map</sub>
</p>
