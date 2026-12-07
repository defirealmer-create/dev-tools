# Dev tools

Four small Python tools, kept in their own folders, separate from Hunter.

| Folder | What it does |
| --- | --- |
| [skillpi](skillpi/README.md) | Headless rack for Agent Skills folders, plus `/health`. It does not run the skills. |
| [crosspack](crosspack/README.md) | Checks one skill folder and shows where Claude, Codex, Grok, and Cursor would put it. |
| [verifykit](verifykit/README.md) | Exit-code gate for a skill's verify script, with a trivial-script heuristic and a 60s timeout. |
| [lanledger](lanledger/README.md) | Local journal of neighbor-table changes. Not a network monitor. |

Each folder has its own README, MIT license, and `examples/day_one.sh`.

Paper only. Flags, not vouches. No real-money advice.
