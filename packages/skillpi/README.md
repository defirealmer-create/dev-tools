<p align="center">
  <img src="docs/assets/label.svg" alt="Skillpi shelf label: stores skills, does not run them" width="100%"/>
</p>

<p align="center">
  <a href="https://github.com/defirealmer-create/dev-tools"><img alt="dev-tools shelf" src="https://img.shields.io/badge/shelf-dev--tools-0b0d10?style=flat-square&labelColor=171c24&color=e8a54b"/></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-0b0d10?style=flat-square&labelColor=171c24&color=3ecfbe"/>
  <img alt="license" src="https://img.shields.io/badge/license-MIT-0b0d10?style=flat-square&labelColor=171c24&color=e8a54b"/>
</p>

# Skillpi

**Headless Agent Skills rack** — store, list, validate, install `SKILL.md`
folders on a Pi or any Linux box, with a `/health` probe.

Skillpi does **not** run or execute skills. It manages the shelf. Another
runtime (Cursor, Codex, Hermes, …) consumes `SKILL.md`. `/health` reports
process + validate status (`ok:false` / HTTP 503 when the root is missing or
a listed skill fails validate) — not “cron will succeed.”

---

## What it is (and is not)

| Skillpi is | Skillpi is not |
|------------|----------------|
| A skill **rack** — install, list, show, validate | An LLM chat UI |
| CLI + `/health` (alive + validate status) | An agent loop / brain |
| Zero runtime deps (stdlib only) | OpenClaw, ChatGPT Desktop, or a local chat box |
| Safe install (refuses escaping symlinks) | A marketplace or skill CDN |

### Rival honesty vs OpenClaw

**OpenClaw** (and similar) is a **chat brain** — conversational agent, UI,
tool-calling loop. **Skillpi** is the opposite layer: a **skill rack + health
probe**. It assumes some other runtime (Hermes, Claude Code, Codex, Cursor,
or a Pi cron job) already knows how to *use* a `SKILL.md`. Skillpi only
checks that the shelf path exists and installed skills still validate.

If you need chat, use a chat product. If you need a durable, inspectable
shelf of Agent Skills on a headless host, use Skillpi.

---

## Day one

```bash
cd skillpi
python3 -m pip install -e ".[dev]"
./examples/day_one.sh
```

Default skills root: `~/.skillpi/skills`  
Override with `--root` or `$SKILLPI_ROOT`.

---

## Install

Needs Python 3.10+. Zero runtime dependencies.

```bash
cd skillpi
pip install -e ".[dev]"   # pytest>=8 for tests
```

---

## Commands

### `list`

```bash
skillpi list
skillpi list --root /var/lib/skillpi/skills
```

Prints `folder`, frontmatter `name`, and a short description for every
directory under the skills root that contains a `SKILL.md`. Names starting
with `.` (install staging and backup directories) are skipped. A missing
root exits 1.

### `show <name>`

```bash
skillpi show good-skill
```

Prints name, folder, path, description, validate status, and a short body
preview.

### `health`

```bash
skillpi health
# {"count": 1, "errors": [], "ok": true, "service": "skillpi", "skills": ["good-skill"], ...}
```

A missing root or a skill whose `SKILL.md` fails validate is not a 200:

```bash
skillpi health
# {"count": 1, "errors": ["broken-skill: SKILL.md: unclosed frontmatter"], "ok": false, "service": "skillpi", "skills": ["broken-skill"], ...}
# exit 1
# GET /health → HTTP 503 with that same JSON
```

JSON health: `version`, `skills_root`, `count`, skill name list, `errors`.
`ok` is false when the root is missing or any listed skill fails validate.
The CLI then exits 1. `GET /health` returns **503** in that case (200 when
`ok` is true). Suitable for cron wrappers and uptime checks.

### `validate <path>`

```bash
skillpi validate path/to/my-skill
# ok: my-skill
```

Basic `SKILL.md` check: closed YAML frontmatter, required `name` +
`description`, non-empty Markdown body. Does **not** execute skill scripts.

### `install <path>`

```bash
skillpi install path/to/my-skill
skillpi install path/to/my-skill --force
```

Copies a skill folder into the skills root after validate passes. **Refuses
escaping symlinks** (any symlink that resolves outside the skill tree).

### `serve`

```bash
skillpi serve --port 8787
# GET http://127.0.0.1:8787/health
```

Tiny **stdlib** `http.server` (no FastAPI). Exposes `GET /health` with the
same JSON as `skillpi health`. Bind defaults: `127.0.0.1:8787`.

Binding anything that is not loopback (`0.0.0.0`, a LAN address, or a
hostname such as `127.evil.example`) requires `--allow-public` and prints
a warning. Loopback means `localhost` or a parsed loopback address
(`127.0.0.0/8`, `::1`), not a name that starts with `127.`. That public
response omits the absolute `skills_root`. A port already in use prints
`error: port … already in use` and exits 1. Each request socket times out
after 10 seconds.

---

## Tests

```bash
cd skillpi
pip install -e ".[dev]"
python3 -m pytest -q
```

---

## Layout

```text
skillpi/
  src/skillpi/     # package (cli, core, frontmatter, serve)
  tests/           # pytest ≥8
  docs/            # ARCHITECTURE.md, CHECKLIST.md
  examples/        # day_one.sh
  LICENSE          # MIT
  README.md
  pyproject.toml
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and
[docs/CHECKLIST.md](docs/CHECKLIST.md).

---

## License

MIT — see [LICENSE](LICENSE).
