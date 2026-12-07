# Architecture

```
ip neigh show  ─┐
                ├─► snapshot JSON  ─► diff ─► append JSONL journal ─► what-changed / MCP
/proc/net/arp  ─┘
```

## Pieces

1. **Snapshot** (`snapshot.py`) — read the kernel neighbor table. Prefer `ip neigh show`; fall back to `/proc/net/arp`. Write a versioned JSON document (`lanledger.snapshot.v1`) with `captured_at` and `neighbors[{ip,mac,dev,state}]`. No sockets, no pcap.

2. **Diff** (`diff.py`) — compare two snapshots into discrete events. Matching prefers **MAC as stable id** when present; otherwise **IP**. Event types: `appeared`, `disappeared`, `mac_changed`, `ip_moved`, `port_or_dev_changed`.

3. **Journal** (`journal.py`) — JSONL under `~/.lanledger/journal.jsonl` by default. Each line is `lanledger.event.v1` plus `seq`, `prev_hash`, and `hash`. Appends flock and fsync. A torn tail is quarantined. `verify` walks the chain. A full rewrite that recomputes hashes can still forge it. Re-committing the same prev/next bytes is refused.

4. **CLI** (`cli.py`) — `snapshot`, `commit`, `what-changed`, `mcp`.

5. **MCP** (`mcp_server.py`) — stdio tool `what_changed` with optional `since`. Uses the `mcp` SDK when the optional extra is installed; otherwise a narrow JSON-RPC fallback.

## Privileges

Unprivileged reads of the local neigh table are enough for normal hosts. Elevated privileges are only needed when the environment withholds neigh visibility (restricted netns, hardened policies). Lanledger never requires root as a hard dependency.

## Non-goals

Packet capture, continuous sniffing, UI, scoring, or “threat” verdicts. The engine of record here is the journal of observed table deltas — models (if any) only narrate those events.
