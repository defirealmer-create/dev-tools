<p align="center">
  <img src="docs/assets/label.svg" alt="Verifykit shelf label: exit code and a 60 second timeout" width="100%"/>
</p>

<p align="center">
  <a href="https://github.com/defirealmer-create/dev-tools"><img alt="dev-tools shelf" src="https://img.shields.io/badge/shelf-dev--tools-0b0d10?style=flat-square&labelColor=171c24&color=e8a54b"/></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-0b0d10?style=flat-square&labelColor=171c24&color=3ecfbe"/>
  <img alt="license" src="https://img.shields.io/badge/license-MIT-0b0d10?style=flat-square&labelColor=171c24&color=e8a54b"/>
</p>

# Verifykit

**Exit-code gate for verify skills, with a trivial-script heuristic and a 60s process-group timeout.**

Install: `pip install realmer-verifykit`. Command: `verifykit`.

The check runs `scripts/verify.sh` and `scripts/verify.py` when they exist.
It exits nonzero when a script is missing, when the heuristic rejects the
script, or when a script exits nonzero. A signal death is reported as
`128+N`. The 60s timeout kills the process group and exits 124.

The heuristic blocks the obvious non-checks:

- shell: literal `true`, `:`, `echo`, `exit 0`, and scripts with none of `[[`, `test -`, `exit 1`, `|| exit`, `raise`, or `assert`
- Python: bare `pass`, `assert True`, `assert 1 == 1`, `sys.exit(0)`, and scripts with no live `assert`, `raise`, `sys.exit(non-zero)`, or `return 1`

It does **not** catch a script that mentions those tokens and then exits 0.
These four pass `verifykit check` today:

- `case x in y) exit 1;; esac`
- `true || exit 1`
- `echo "assert ok"`
- `exit 0` followed by a later `exit 1` that never runs

That list is the limit of this version. A later design can ship known-bad
fixtures and require the verify script to return nonzero on them. This
package does not do that. Verifykit does not grade model answers.

Not a Promptfoo clone. Not a browser cloud.

---

## Day one

```bash
cd verifykit
pip install -e ".[dev]"
./examples/day_one.sh
```

That scaffolds each kind, runs `verifykit check` (expect pass), then removes a required artifact and expects a nonzero exit.

---

## Rival honesty

| | Promptfoo | Verifykit |
|---|---|---|
| Job | Eval suites for prompts / models | Scaffold verify skills for agent workflows |
| Unit | Cases, scorers, providers | `SKILL.md` + `scripts/verify.*` |
| Failure mode | Suite report | Nonzero exit when the heuristic rejects a script, a script exits nonzero, or the process group times out |
| Network | Often needed for model calls | Unit path needs **no network**; `web-smoke` uses a local HTML fixture |

Use Promptfoo when you are grading model answers. Use Verifykit when an agent
said “please test it” and you need a skill whose verify script can exit
nonzero in CI. CI stays red only if you wire `verifykit check` into the pipeline.

---

## Install

Python 3.10+. From this package directory:

```bash
cd verifykit
pip install -e ".[dev]"
```

Runtime: stdlib only. Dev extra: `pytest>=8`.

---

## Commands

### `list-kinds`

```bash
verifykit list-kinds
```

| Kind | What the scaffolded script checks |
|------|--------------------------------|
| `web-smoke` | Local `fixtures/smoke.html` markers (no network) |
| `cli-assert` | Command exit code + stdout substring (`scripts/verify.sh`) |
| `file-exists` | Required paths under the skill root |

### `scaffold`

```bash
verifykit scaffold web-smoke
verifykit scaffold cli-assert --out /tmp/my-cli-skill
verifykit scaffold file-exists --force
```

Creates a skill folder with `SKILL.md` and a runnable `scripts/verify.sh` or `scripts/verify.py`. Default destination: `./verify-<kind>`.

`--force` replaces a directory only when it already contains `SKILL.md` and `scripts/`. It refuses the working directory, `$HOME`, filesystem root, parent directories, and symlink destinations. Those cases print `error:` and exit 1.

### `check`

```bash
verifykit check path/to/skill
verifykit check path/to/skill --record /tmp/verify-artifacts
```

Runs every verify script in the skill. The gate is the exit code, plus the heuristic above:

- no `scripts/verify.sh` / `scripts/verify.py` → exit nonzero
- script with no assertion evidence → exit nonzero, with a message saying what was missing
- when both `verify.sh` and `verify.py` exist, **both** run; either failure fails the check (a passing shell script cannot hide a failing Python script)
- script assert failure → exit nonzero
- timeout (60s) kills the **process group** (a backgrounded child cannot hold the pipe open) and exits 124
- `file-exists` requires each path to be a **non-empty file**. A directory at that path fails.
- optional `--record DIR` writes `stdout.txt`, `stderr.txt`, `exit_code.txt`, `meta.txt`

---

## What it is not

- **Not Promptfoo** — no eval harness, no provider matrix, no scorecards.
- **Not a browser cloud** — `web-smoke` reads a local fixture file only.

---

## License

MIT. See [LICENSE](LICENSE).

Docs: [ARCHITECTURE.md](docs/ARCHITECTURE.md) · [CHECKLIST.md](docs/CHECKLIST.md)
