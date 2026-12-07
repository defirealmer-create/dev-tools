# Layout

```
lanledger/
  README.md
  LICENSE
  pyproject.toml
  docs/
    ARCHITECTURE.md
    LAYOUT.md
    CHECKLIST.md
    HOSTS_OR_DATA.md
  src/lanledger/
    __init__.py
    cli.py
    snapshot.py
    diff.py
    journal.py
    mcp_server.py
  tests/
    fixtures/
      snap_a.json
      snap_b.json
      ip_neigh_sample.txt
      proc_net_arp_sample.txt
    test_diff.py
    test_cli.py
    test_mcp.py
  examples/
    day_one.sh
  scripts/
    test.sh
    demo.sh
```

Runtime data (not in repo):

```
~/.lanledger/
  journal.jsonl
  snapshots/<UTC-stamp>.json
```
