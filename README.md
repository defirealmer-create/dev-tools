# dev-tools

Five local tools. Each one does one job. See `packages/<tool>/README.md` for details.

| Tool | One-line | Install |
| --- | --- | --- |
| [crosspack](packages/crosspack/) | Lint one `SKILL.md` folder and map it to Claude Code, Codex, Grok Build, and Cursor paths. | `pip install crosspack` |
| [lanledger](packages/lanledger/) | Append-only hash-chained journal of LAN neighbor changes, with what-changed queries. | `pip install lanledger` |
| [skillpi](packages/skillpi/) | Headless rack for Agent Skills: list, validate, install `SKILL.md` folders on a Pi or Linux box. | `pip install skillpi` |
| [verifykit](packages/verifykit/) | Exit-code gate for verify skills, with a trivial-script heuristic and a 60s process-group timeout. | `pip install realmer-verifykit` |
| [mcp-doctor](packages/mcp-doctor/) | Reads an MCP config, probes each configured server, prints why the broken ones broke. | `pip install realmer-mcp-doctor` |
