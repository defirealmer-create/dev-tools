<p align="center">
  <img src="docs/assets/banner.svg" alt="Dev tools packing slip: Skillpi, Crosspack, Verifykit, and Lanledger" width="100%"/>
</p>

<p align="center">
  <strong>Four local tools. Each one does one job.</strong><br/>
  A skill rack, a path map, an exit-code gate, and a neighbor-table journal.
</p>

<p align="center">
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-0b0d10?style=flat-square&amp;labelColor=171c24&amp;color=3ecfbe"/>
  <img alt="license" src="https://img.shields.io/badge/license-MIT-0b0d10?style=flat-square&amp;labelColor=171c24&amp;color=e8a54b"/>
  <img alt="tools" src="https://img.shields.io/badge/tools-4-0b0d10?style=flat-square&amp;labelColor=171c24&amp;color=7aa2ff"/>
</p>

Python 3.10+. Each folder is its own package, with a README, an MIT license, tests, and `examples/day_one.sh`. Install and run one without the others.

## Who this helps

You run agents on more than one machine, you maintain `SKILL.md` folders across more than one agent, or you want a diff of what showed up on your LAN overnight. Each tool below is a small, local answer to one of those.

This is **not** a marketplace, a runtime, a new agent protocol, or an LLM. No network calls at check time. No telemetry. No daemon by default. Stdlib-first (PyYAML is the one runtime dep, in Crosspack only).

| Tool | You use it when | First command |
| --- | --- | --- |
| [Skillpi](#skillpi) | You need a shelf of `SKILL.md` folders and a `/health` probe | `skillpi list` |
| [Crosspack](#crosspack) | One skill folder has to land in Claude, Codex, Grok, and Cursor | `crosspack check <skill>` |
| [Verifykit](#verifykit) | A verify script should fail CI when it is missing, trivial, or red | `verifykit check <skill>` |
| [Lanledger](#lanledger) | You want a journal of what joined, left, or moved on the local neighbor table | `lanledger what-changed --since 24h` |

---

## Skillpi

[Full README](skillpi/README.md). Headless rack for Agent Skills. It stores, lists, validates, and installs `SKILL.md` folders, and it answers `/health`.

It does not run skills, call a model, or open a chat UI. Cursor, Codex, Claude Code, Hermes, or a cron job is the thing that *uses* a skill. Skillpi only keeps the shelf honest: the folder is there, the frontmatter parses, and the install did not follow a symlink out of the tree.

Zero runtime dependencies. Python standard library only.

### Commands

| Command | What it does |
| --- | --- |
| `skillpi list` | Prints folder, frontmatter `name`, and a short description for every skill under the root. Names starting with `.` are skipped. A missing root exits 1. |
| `skillpi show <name>` | Prints name, folder, path, description, validate status, and a short body preview. |
| `skillpi validate <path>` | Closed YAML frontmatter, required `name` and `description`, non-empty Markdown body. Does not execute scripts. |
| `skillpi install <path>` | Copies the folder into the skills root after validate passes. `--force` overwrites. Refuses any symlink that resolves outside the skill tree. |
| `skillpi health` | JSON: `version`, `skills_root`, `count`, skill names, `errors`. `ok` is false when the root is missing or any listed skill fails validate. The CLI exits 1 in that case. |
| `skillpi serve --port 8787` | Stdlib HTTP server. `GET /health` returns the same JSON. 200 when `ok` is true, 503 when it is not. |

Default skills root: `~/.skillpi/skills`. Override with `--root` or `$SKILLPI_ROOT`.

`serve` binds `127.0.0.1:8787`. Anything that is not loopback (`0.0.0.0`, a LAN address, or a hostname such as `127.evil.example`) requires `--allow-public` and prints a warning. Loopback means `localhost` or a parsed loopback address (`127.0.0.0/8`, `::1`), not a name that merely starts with `127.`. A public response omits the absolute `skills_root`. A port already in use prints `error: port … already in use` and exits 1. Each request socket times out after 10 seconds.

`/health` reports process and validate status. It does not promise that a later cron run will succeed.

```bash
cd skillpi
pip install -e ".[dev]"
./examples/day_one.sh
```

**Who this is for:** you run a Pi, a NUC, or a homelab box that holds the `SKILL.md` folders your agents consume. You want one command that lists them, one that validates a new drop, and a `/health` endpoint a cron job or Uptime Kuma can poll.

**Alternative:** run skills by hand per host, or roll your own loop. Skillpi is the one script that lists, validates, installs, and probes a shelf — nothing more.

---

## Crosspack

[Full README](crosspack/README.md). Checks one skill folder and shows where Claude Code, Codex, Grok Build, and Cursor would put it. A copy happens only when you pass `--write`.

It answers three questions:

1. Is this skill folder portable enough to share?
2. Where would each host look for it?
3. What would a copy do, before any file is written?

`check` and `map` never execute skill scripts. Runtime dependency: PyYAML.

### Commands

| Command | What it does |
| --- | --- |
| `crosspack check <skill>` | Exit 0 on pass. Requires `SKILL.md`, closed YAML frontmatter, required `name` and `description`, kebab-case `name` of at most 64 characters that equals the folder name, a non-blank description of at most 1024 characters, and a non-empty Markdown body. Declared resource paths and the whole skill tree are scanned. A symlink or path that resolves outside the skill root fails. |
| `crosspack paths <skill>` | Prints `host \| scope \| destination`, with `shared` when two hosts use the same folder. `--path cursor-native` switches Cursor’s project path from `.agents/skills/<name>/` to `.cursor/skills/<name>/`. |
| `crosspack map <skill>` | Dry-run by default. Lint must pass before any plan or write. |

`map` flags:

| Flag | Meaning |
| --- | --- |
| `--host` | `all` (default), or `claude` / `codex` / `grok` / `cursor` |
| `--write` | Copy the skill tree into project destinations only |
| `--user` | Also copy into `~/.claude`, `~/.agents`, `~/.cursor`, and `~/.grok`. Off by default. |
| `--force` | Allow overwrite. Stages, then swaps. It does not delete the destination first. |
| `--path cursor-native` | Cursor project path becomes `.cursor/skills/` |

Actions in the plan: `would_copy`, `copied`, `shared_ok`, `conflict`, `skip`. When Codex and Cursor share `.agents/skills/<name>/`, the first row copies and later rows are `shared_ok`, not a false conflict. Dry-run exits nonzero if any row would `conflict`. Map refuses when the skill source sits inside the destination tree. Absolute symlinks inside the skill fail `check`, because they would still point at the source tree after a copy. `paths` prints no destination rows when the skill directory does not exist.

### Where each host looks

| Host | Project | User |
| --- | --- | --- |
| Claude Code | `.claude/skills/<name>/` | `~/.claude/skills/<name>/` |
| Codex | `.agents/skills/<name>/` | `~/.agents/skills/<name>/` |
| Grok Build | `.grok/skills/<name>/` | `~/.grok/skills/<name>/` |
| Cursor (default) | `.agents/skills/<name>/` | `~/.cursor/skills/` and `~/.agents/skills/` |
| Cursor (`cursor-native`) | `.cursor/skills/<name>/` | same user paths |

Cursor is mapped to Agent Skills folders, not to `.cursor/rules/*.mdc`. Detail: [crosspack/docs/HOSTS.md](crosspack/docs/HOSTS.md).

```bash
cd crosspack
pip install -e ".[dev]"
./examples/day_one.sh
```

**Who this is for:** you write skills once and use them in Claude Code, Codex, Grok Build, and Cursor, and you keep hitting the same four failure modes — skill lands in the wrong folder, `name` disagrees with the folder, a `../` escapes the tree, or a "universal installer" maps Cursor to `.mdc` rules instead of `SKILL.md` skills.

**Alternative:** four copies of the same `SKILL.md` and hoping the paths line up. Crosspack is the one script that lints once, prints where each host looks, and copies only when you pass `--write`.

---

## Verifykit

[Full README](verifykit/README.md). Scaffolds a verify skill and runs it as an exit-code gate, with a trivial-script heuristic and a 60-second process-group timeout.

`verifykit check` exits nonzero when a script is missing, when the heuristic rejects the script, or when a script exits nonzero. A signal death is reported as `128+N` (SIGTERM is 143). The timeout kills the process group and exits 124, so a background child cannot hold the pipe open.

Runtime: standard library only. Dev extra: `pytest>=8`.

### What the heuristic catches

Shell: literal `true`, `:`, `echo`, `exit 0`, and scripts with none of `[[`, `test -`, `exit 1`, `|| exit`, `raise`, or `assert`.

Python: bare `pass`, `assert True`, `assert 1 == 1`, `sys.exit(0)`, and scripts with no live `assert`, `raise`, `sys.exit(non-zero)`, or `return 1`.

### What still passes

A script that mentions a check token and then exits 0 is not caught. These four pass `verifykit check` today:

- `case x in y) exit 1;; esac`
- `true || exit 1`
- `echo "assert ok"`
- `exit 0` followed by a later `exit 1` that never runs

That list is the limit of this version. Verifykit does not grade model answers.

### Commands

| Command | What it does |
| --- | --- |
| `verifykit list-kinds` | Prints `web-smoke`, `cli-assert`, and `file-exists`. |
| `verifykit scaffold <kind>` | Writes `SKILL.md` and a runnable `scripts/verify.sh` or `scripts/verify.py`. Default destination: `./verify-<kind>`. `--out` picks another directory. |
| `verifykit check <skill>` | Runs every verify script. When both `verify.sh` and `verify.py` exist, both run, and either failure fails the check. |
| `verifykit check <skill> --record DIR` | Also writes `stdout.txt`, `stderr.txt`, `exit_code.txt`, and `meta.txt`. An unwritable record path prints `error:` and exits 1. It does not traceback. |

`--force` on scaffold replaces a directory only when it already contains `SKILL.md` and `scripts/`. It refuses the working directory, `$HOME`, filesystem root, parent directories, and symlink destinations.

| Kind | What the scaffolded script checks |
| --- | --- |
| `web-smoke` | Markers in a local `fixtures/smoke.html`. No network and no browser. |
| `cli-assert` | A command’s exit code and a stdout substring, via `scripts/verify.sh`. |
| `file-exists` | Each required path is a non-empty file. A directory at that path fails. |

```bash
cd verifykit
pip install -e ".[dev]"
./examples/day_one.sh
```

The day-one script scaffolds each kind, expects `verifykit check` to pass, removes a required artifact, and expects a nonzero exit.

**Who this is for:** you write verify scripts for CI or for agent-produced work, and you have been burned by a script that says `echo "assert ok"` and exits 0. You want a gate that rejects the obvious lies, admits the ones it can still be fooled by, and kills a hung child process group after 60s.

**Alternative:** `bats`, hand-rolled shell with `set -e`, a pytest assertion, or a verify script that mentions `assert` and exits 0 anyway. Verifykit's heuristic catches the obvious ones and prints the four it still misses, so you know what the gate does *not* cover.

---

## Lanledger

[Full README](lanledger/README.md). Snapshots the local neighbor / ARP table, commits a diff, and answers what showed up since a time you name.

Recorded changes:

| Event | Meaning |
| --- | --- |
| `appeared` | New IP/MAC |
| `disappeared` | Gone from the table |
| `mac_changed` | Same IP, different MAC |
| `ip_moved` | Same MAC, new IP |
| `port_or_dev_changed` | Same identity, different interface |

Each journal line carries `seq`, `prev_hash`, and `hash` (SHA-256 of the canonical line without the hash field). Appends take an exclusive flock and fsync. A crash that leaves a partial last line is moved to `journal.jsonl.quarantine` and does not break later reads. `lanledger verify` walks the chain.

`lanledger verify` detects in-place edits and torn writes; does NOT detect tail truncation or file deletion. A missing file is an error (`journal does not exist`). A prefix of a valid chain still reports intact. It is not an HMAC: a process that rewrites the file and recomputes every hash can still forge a chain. Commits are idempotent for the same prev/next bytes, and `--prev` must be a different file from `--next`.

The journal file is mode `0600`. Directory mode `0700` applies to directories Lanledger created and to `~/.lanledger`. An existing directory you pointed `--journal` at keeps the mode you set.

`snapshot` reads `ip neigh show`, and falls back to `/proc/net/arp` with a warning on stderr when that command fails. It exits nonzero if neither source can be read. It will not write an empty baseline and pretend the network was empty. Snapshots use a temp file and `os.replace`. No root is required when those sources are readable as your user. A network namespace that hides neighbor entries can still require `CAP_NET_ADMIN`.

Control characters are stripped from ip, mac, and dev. `--since` overflow and a non-object snapshot raise `ValueError`.

### Commands

```bash
lanledger snapshot --out ~/.lanledger/snapshots/evening.json
lanledger snapshot --out ~/.lanledger/snapshots/morning.json
lanledger commit \
  --prev ~/.lanledger/snapshots/evening.json \
  --next ~/.lanledger/snapshots/morning.json
lanledger what-changed --since 24h
lanledger verify
```

`lanledger mcp` speaks MCP over stdio and exposes the tool `what_changed` (`since`, optional `journal`). The `[dev]` extra installs the MCP SDK the test suite exercises. `pip install -e ".[mcp]"` is the runtime extra without pytest. A journal path passed over MCP must sit under `~/.lanledger` or `LANLEDGER_JOURNAL_ROOT`. A JSON-RPC body that is not an object (`[1]`, `"x"`) returns `-32600 Invalid Request`.

Day one uses two fixture snapshots and does not touch the live network:

```bash
cd lanledger
pip install -e ".[dev]"
./examples/day_one.sh
```

**Who this is for:** you run a home or small-office LAN and you want to know what joined overnight, whether a device just changed its MAC, or whether the same MAC moved to a new IP. You want a hash-chained journal you can grep and verify, not another email daemon.

**Alternative:** `arpwatch` (daemon, email per event, no journal diff), Pi-hole's device log, or scrolling `ip neigh` by hand. Lanledger writes a hash-chained append-only journal of structured events (`appeared`, `disappeared`, `mac_changed`, `ip_moved`, `port_or_dev_changed`) that `lanledger verify` can replay — and the MCP tool `what_changed` lets Claude Code, Cursor, or any MCP client ask the journal directly.

---

## Install from source

PyPI releases are planned. Until then, each package installs from its folder in this repo:

```bash
git clone https://github.com/defirealmer-create/dev-tools
cd dev-tools/<tool>      # one of: skillpi, crosspack, verifykit, lanledger
pip install -e ".[dev]"  # dev extra adds pytest; runtime install is `pip install -e .`
```

Linux (laptop, server, Raspberry Pi) is the primary target. macOS runs three of four; Lanledger needs `ip neigh` or `/proc/net/arp` and will not find either on macOS.

## Status

| | |
| --- | --- |
| Tests | per-package GitHub Actions workflow (see badges in each tool's README) |
| License | MIT, per package |
| Python | 3.10+ (tested on 3.12 in CI) |
| Runtime deps | Crosspack: PyYAML. Lanledger: stdlib for the CLI; `lanledger mcp` needs the `[mcp]` extra. Others: standard library only. |
| Platforms | Linux (all four, CI-verified on ubuntu-latest). macOS (skillpi, crosspack, verifykit; not CI-verified). |

## Contributing

Open an issue first for new scope. Patches with tests welcome, especially:

- a Crosspack host mapping for a new agent runtime
- a Verifykit `kind` beyond `web-smoke`, `cli-assert`, `file-exists`
- a Lanledger event type that the five-row table does not cover

See each package's own `README.md` for host tables, architecture notes, and checklists.
