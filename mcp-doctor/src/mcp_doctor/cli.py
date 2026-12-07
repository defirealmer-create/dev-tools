from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import read
from .diagnose import summary_line
from .probe import probe


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mcp-doctor", description="Diagnose why an MCP server won't connect.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List configured servers without probing them.")
    p_list.add_argument("--config", type=Path, default=Path(".mcp.json"))

    p_check = sub.add_parser("check", help="Probe each configured server and print results.")
    p_check.add_argument("--config", type=Path, default=Path(".mcp.json"))
    p_check.add_argument("--timeout", type=float, default=5.0)
    p_check.add_argument("--json", dest="as_json", action="store_true", help="Emit machine-readable output.")

    args = parser.parse_args(argv)

    try:
        specs = read(args.config)
    except FileNotFoundError:
        print(f"error: config not found: {args.config}", file=sys.stderr)
        return 1
    except (ValueError, json.JSONDecodeError) as e:
        print(f"error: could not parse {args.config}: {e}", file=sys.stderr)
        return 1

    if args.cmd == "list":
        for spec in specs:
            target = spec.url if spec.kind == "http" else " ".join(spec.command or [])
            print(f"{spec.kind:<5} {spec.name:<24} {target}")
        return 0

    results = [probe(spec, timeout=args.timeout) for spec in specs]

    if args.as_json:
        print(json.dumps([vars(r) for r in results], indent=2))
    else:
        for r in results:
            print(summary_line(r))

    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
