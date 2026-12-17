"""Test fixture: a minimal MCP stdio server used by mcp-doctor's tests.

Not a real MCP implementation. Reads one line of JSON-RPC from stdin; if it
looks like an ``initialize`` request, writes a minimal valid JSON-RPC response
to stdout and exits 0. When invoked with ``--hang``, it instead sleeps
forever (receiving nothing, writing nothing) until the parent kills it --
this is how we exercise the probe's init-timeout path.

Stdlib only, by design -- the probe tests must not depend on the mcp SDK.
"""

from __future__ import annotations

import json
import sys
import time


def main() -> int:
    if "--hang" in sys.argv[1:]:
        # Simulate a server that spawns but never responds. The probe is
        # expected to time out and kill us.
        while True:
            time.sleep(3600)

    line = sys.stdin.readline()
    if not line:
        return 1

    try:
        request = json.loads(line)
    except json.JSONDecodeError:
        return 1

    if request.get("method") != "initialize":
        return 1

    response = {
        "jsonrpc": "2.0",
        "id": request.get("id"),
        "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "serverInfo": {"name": "healthy", "version": "0.0.1"},
        },
    }
    sys.stdout.write(json.dumps(response) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
