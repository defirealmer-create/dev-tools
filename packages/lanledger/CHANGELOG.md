# Changelog

## 0.1.0 — 2026-12-17

Initial release. Append-only hash-chained journal of LAN neighbor changes (appeared / mac_changed / disappeared). Snapshot → commit → what-changed workflow; each event carries `seq`, `prev_hash`, `hash` to let `verify` walk the chain. Ships an MCP stdio server exposing `what_changed`.
