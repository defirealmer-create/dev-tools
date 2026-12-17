<p align="center">
  <img src="docs/assets/label.svg" alt="Lanledger shelf label: neighbor diffs and a hash chain" width="100%"/>
</p>

<p align="center">
  <a href="https://github.com/defirealmer-create/dev-tools"><img alt="dev-tools shelf" src="https://img.shields.io/badge/shelf-dev--tools-0b0d10?style=flat-square&labelColor=171c24&color=e8a54b"/></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-0b0d10?style=flat-square&labelColor=171c24&color=3ecfbe"/>
  <img alt="license" src="https://img.shields.io/badge/license-MIT-0b0d10?style=flat-square&labelColor=171c24&color=e8a54b"/>
</p>

# Lanledger

LAN neighbor diff journal. Snapshot the neighbor table, commit a diff, ask “what showed up overnight?”

## What

Lanledger records **changes** in your local neighbor / ARP table over time:

- `appeared` — new IP/MAC
- `disappeared` — gone from the table
- `mac_changed` — same IP, different MAC
- `ip_moved` — same MAC, new IP
- `port_or_dev_changed` — same identity, different interface

Each journal line carries `seq`, `prev_hash`, and `hash` (SHA-256 of the
canonical line without the hash field). Appends take an exclusive flock
and fsync. A crash that leaves a partial last line is moved to
`journal.jsonl.quarantine` and does not break later reads. `lanledger verify`
walks the chain.

`lanledger verify` detects in-place edits and torn writes; does NOT detect tail truncation or file deletion. A missing file is an error (`journal does not exist`). A prefix of a valid chain still reports intact. It is **not** an HMAC: a process that rewrites the file and recomputes
every hash can still forge a chain. Commits are idempotent for the same
prev/next bytes, and `--prev` must be a different file from `--next`.

## Problem

You wake up and want a short answer: what joined, left, or swapped overnight? Full network monitors and IDS are the wrong tool for that question. You need a ledger of observed neighbor-table deltas, not a dashboard.

## Get

```bash
cd lanledger
pip install -e ".[dev]"
# [dev] includes the mcp SDK the test suite exercises.
# Runtime-only extra, without pytest:
# pip install -e ".[mcp]"
```

No root required when `ip neigh show` (or `/proc/net/arp`) is readable as your user — the usual case on a Linux host for its own interfaces. You may need `CAP_NET_ADMIN` / root only if the kernel or a network namespace hides neigh entries from unprivileged readers.

`lanledger snapshot` **fails nonzero** if neither source can be read — it will not write a false empty baseline. Snapshots use temp-file + `os.replace`.

## Day one

```bash
./examples/day_one.sh
# or: ./scripts/demo.sh
```

That runs two fixture snapshots → `commit` → `what-changed` with no live network.

Live loop (cron / agent):

```bash
lanledger snapshot --out ~/.lanledger/snapshots/evening.json
# … later …
lanledger snapshot --out ~/.lanledger/snapshots/morning.json
lanledger commit \
  --prev ~/.lanledger/snapshots/evening.json \
  --next ~/.lanledger/snapshots/morning.json
lanledger what-changed --since 24h
lanledger verify
```

## Example

```text
$ lanledger what-changed --since 24h
2026-12-07T08:00:00+00:00 | disappeared | 192.168.1.40 | aa:bb:cc:dd:ee:04 | eth0
2026-12-07T08:00:00+00:00 | appeared | 192.168.1.60 | aa:bb:cc:dd:ee:06 | eth0
2026-12-07T08:00:00+00:00 | ip_moved | 192.168.1.21 | aa:bb:cc:dd:ee:02 | eth0
2026-12-07T08:00:00+00:00 | mac_changed | 192.168.1.30 | aa:bb:cc:dd:ee:99 | wlan0
2026-12-07T08:00:00+00:00 | port_or_dev_changed | 192.168.1.50 | aa:bb:cc:dd:ee:05 | br0
```

Agent hook: `lanledger mcp` exposes tool `what_changed` (optional `since`) over stdio.

## Not this

- Not a monitor UI
- Not IDS / IPS
- No packet capture
- Not a host inventory or CMDB — it journals neighbor-table observations (see `docs/HOSTS_OR_DATA.md`)

## Rival honesty

| Tool | Honest niche | Where Lanledger differs |
|------|----------------|-------------------------|
| **arpwatch** | Classic ARP watcher: mail/syslog on new/changed Ethernet↔IP pairs, often as a daemon | Lanledger is snapshot→diff→JSONL on demand (or cron). No daemon, no mailer, agent-queryable `what-changed` / MCP |
| **arpdvark** | Modern ARP/ND monitoring with richer alerting and runtime presence | Same gap: Lanledger is a **change journal**, not a live monitor. Prefer arpwatch/arpdvark when you want continuous watch + alerts; prefer Lanledger when you want an append-only overnight ledger an agent can read |

## License

MIT
