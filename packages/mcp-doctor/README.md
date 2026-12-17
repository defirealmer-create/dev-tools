<p align="center">
  <img src="docs/assets/label.svg" alt="Mcp-doctor shelf label: reads the config, probes each server, prints a fix hint" width="100%"/>
</p>

<p align="center">
  <a href="https://github.com/defirealmer-create/dev-tools"><img alt="dev-tools shelf" src="https://img.shields.io/badge/shelf-dev--tools-0b0d10?style=flat-square&labelColor=171c24&color=e8a54b"/></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-0b0d10?style=flat-square&labelColor=171c24&color=3ecfbe"/>
  <img alt="license" src="https://img.shields.io/badge/license-MIT-0b0d10?style=flat-square&labelColor=171c24&color=e8a54b"/>
</p>

# Mcp-doctor

**Reads an MCP config, probes each configured server, prints why the broken ones broke.**

Install: `pip install realmer-mcp-doctor`. Command: `mcp-doctor`.

It opens `.mcp.json` (Claude Code) or `claude_desktop_config.json` (Claude
Desktop), spawns each stdio server with its configured command, sends one
MCP `initialize` JSON-RPC request, and waits for the response within a
timeout. For HTTP transports it issues a single HTTP GET against the
configured URL. Per server, it reports one of:

| Status | Meaning |
|---|---|
| `ok` | Spawned and responded to `initialize` within the timeout |
| `spawn_failed` | Command not found or not executable (ENOENT, EACCES) |
| `init_error` | Spawned but exited nonzero before responding |
| `init_timeout` | Spawned but never responded within the timeout |
| `http_error` | HTTP transport returned non-2xx or refused connect |

Each failure prints a fix hint next to the row. For `spawn_failed`: *check
that `<command>` is on PATH, or give an absolute path in the config.* For
`init_timeout`: *the server is running but never answered `initialize`
within the timeout; raise `--timeout` or check the server's stderr.* And so on.

Mcp-doctor **does not fix the config**. It reports. The fix is usually
one token the user should see themselves — a stale path, a missing `npx`,
an env var the server needs.

What the probe does **not** cover, stated plainly:

- The stdio probe only runs the MCP `initialize` handshake. A server
  that initializes cleanly but crashes on its first real tool call still
  reports `ok`.
- The HTTP probe is a plain GET. It verifies the URL is reachable and
  returns 2xx. It is **not** a full MCP-over-HTTP handshake and does
  **not** confirm protocol correctness.
- Transports other than stdio and the HTTP (streamable) variant that
  Claude Code / Claude Desktop configs currently express are not probed.
- No telemetry. No network calls beyond the explicit HTTP probe of a
  server URL you configured yourself.
- Windows is untested in CI (CI is `ubuntu-latest`, same as the other
  tools on this shelf).

Not an MCP inspector. Not a config editor. Not a server.

---

## Day one

```bash
cd mcp-doctor
pip install -e ".[dev]"
./examples/day_one.sh
```

That runs `mcp-doctor check` against a fixture config with one `ok` server,
one `spawn_failed` server, and one `init_timeout` server, and expects a
nonzero exit.

---

## Rival honesty

| | mcp inspector | tail -f claude-log | Mcp-doctor |
|---|---|---|---|
| Shape | Interactive GUI / CLI debugger | Read the host's server stderr by hand | One command, reads the config, probes every server |
| Input | You point it at one server at a time | You already know which server broke | `.mcp.json` or `claude_desktop_config.json` as-is |
| Output | Live protocol inspection | Raw stderr | Table of `ok` / `spawn_failed` / `init_error` / `init_timeout` / `http_error` + fix hint |
| Depth | Full protocol, including tool calls | Whatever the server logs | `initialize` only for stdio; GET-only reachability for HTTP |

Use `mcp inspector` when you are debugging one server's protocol exchange
by hand. Use `tail -f` when the server's stderr is where the real error
lives. Use Mcp-doctor when Claude Code says "server failed to start" for
one of six configured servers and you want to know **which one** and
**why** in a single command.

---

## Install

Python 3.10+. From this package directory:

```bash
cd mcp-doctor
pip install -e ".[dev]"
```

Runtime: standard library only. Dev extra: `pytest>=8`.

---

## Commands

### `check`

```bash
mcp-doctor check
mcp-doctor check --config ~/Library/Application\ Support/Claude/claude_desktop_config.json
mcp-doctor check --timeout 2.0
mcp-doctor check --json
```

With no `--config`, reads `.mcp.json` from the current working directory.
Probes every configured server and prints one row per server:

```text
server            transport   status         hint
fs-local          stdio       ok             -
weather           stdio       spawn_failed   command `uvx` not on PATH; use an absolute path in the config
old-notion        stdio       init_timeout   server did not answer `initialize` within 5.0s; check its stderr
docs-http         http        http_error     GET https://example.internal/mcp → connect refused
```

Exits `0` only when every server is `ok`. Any failure row exits nonzero.

`--timeout` overrides the per-server timeout (default 5s). `--json` prints
one JSON object per server for machine use. The stdio probe kills the
spawned server after each probe; a probe child cannot be left running.

Supported config files:

| Path | Host |
|---|---|
| `.mcp.json` (project) or `~/.mcp.json` | Claude Code |
| `~/Library/Application Support/Claude/claude_desktop_config.json` | Claude Desktop (macOS) |
| `%APPDATA%\Claude\claude_desktop_config.json` | Claude Desktop (Windows, untested in CI) |

### `list`

```bash
mcp-doctor list
mcp-doctor list --config ~/.mcp.json
```

Just lists the configured servers and their transport. No spawn, no HTTP
call, no side effects. Fast. Useful when you want to know what the config
*says* before you ask whether any of it works.

```text
server            transport   command / url
fs-local          stdio       node /opt/mcp/fs-local/dist/index.js
weather           stdio       uvx mcp-weather
docs-http         http        https://example.internal/mcp
```

---

## What it is not

- **Not an MCP inspector** — no interactive protocol exchange, no tool-call
  harness. `initialize` and done, for stdio. GET and done, for HTTP.
- **Not a config editor** — reports status, never writes back to the
  config. The user fixes the one line.
- **Not a server** — no daemon, no `/health` endpoint, no socket. One
  command, one exit code.
- **Not a protocol conformance test** — a `200 OK` on the HTTP probe
  means the URL answered, not that the server speaks MCP correctly.

---

**Who this is for:** you run Claude Code or Claude Desktop with more than
one MCP server configured, one of them refuses to connect, and the host's
own error message is `server failed to start` with no hint which of the
six it was or why. You want one command that reads the same config file
the host reads, tries each server, and prints `spawn_failed: command
`npx` not on PATH` next to the broken row.

**Alternative:** `tail -f` on the Claude log, one server at a time, and
reading each server's stderr by hand. Mcp-doctor aggregates that across
every server in the config and labels the common failure modes — within
the limits above, which are explicit on purpose.

---

## License

MIT. See [LICENSE](LICENSE).

Docs: [ARCHITECTURE.md](docs/ARCHITECTURE.md) · [CHECKLIST.md](docs/CHECKLIST.md)
