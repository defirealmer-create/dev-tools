# Checklist

## Install

- [ ] `pip install -e ".[dev]"` from `lanledger/`
- [ ] `./scripts/test.sh` green (fixture-only; no live network)
- [ ] Optional: `pip install -e ".[mcp]"` if agents will call `lanledger mcp`

## Day-one smoke

- [ ] `./examples/day_one.sh` prints overnight-style events from fixtures
- [ ] Journal path used in the demo is a temp file (does not clobber `~/.lanledger`)

## Live capture (optional)

- [ ] `lanledger snapshot --out /tmp/a.json` succeeds without sudo
- [ ] If empty/fail: check `ip neigh show` as the same user; only then consider CAP/netadmin
- [ ] Second snapshot later → `lanledger commit --prev … --next …`
- [ ] `lanledger what-changed --since 24h`

## Agent

- [ ] `lanledger mcp` answers `tools/list` / `tools/call` for `what_changed`
- [ ] Journal path documented for the agent (`--journal` or default home path)

## Hygiene

- [ ] Journal remains append-only (never edit past lines)
- [ ] Snapshots treated as observations, not authoritative host inventory
