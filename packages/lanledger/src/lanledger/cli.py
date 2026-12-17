"""Lanledger CLI."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .journal import (
    commit_snapshots,
    default_journal_path,
    verify_journal,
    what_changed,
)
from .snapshot import CaptureError, default_snapshot_path, write_snapshot


def _cmd_snapshot(args: argparse.Namespace) -> int:
    if args.out:
        try:
            path = write_snapshot(Path(args.out))
        except CaptureError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    else:
        try:
            path = write_snapshot(default_snapshot_path(), unique=True)
        except CaptureError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    print(f"ok: wrote {path}")
    return 0


def _cmd_commit(args: argparse.Namespace) -> int:
    journal = Path(args.journal) if args.journal else default_journal_path()
    events = commit_snapshots(Path(args.prev), Path(args.next), journal=journal)
    print(f"ok: appended {len(events)} event(s) → {journal}")
    for ev in events:
        print(
            f"{ev.get('type')} | {ev.get('ip') or '-'} | {ev.get('mac') or '-'} | {ev.get('dev') or '-'}"
        )
    return 0


def _cmd_what_changed(args: argparse.Namespace) -> int:
    journal = Path(args.journal) if args.journal else default_journal_path()
    events = what_changed(since=args.since, journal=journal)
    if args.json:
        print(json.dumps(events, indent=2))
    elif not events:
        print("ok: no changes")
    else:
        for ev in events:
            print(
                f"{ev.get('at')} | {ev.get('type')} | "
                f"{ev.get('ip') or '-'} | {ev.get('mac') or '-'} | {ev.get('dev') or '-'}"
            )
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    journal = Path(args.journal) if args.journal else default_journal_path()
    errors = verify_journal(journal)
    if errors:
        for err in errors:
            print(f"error: {err}", file=sys.stderr)
        return 1
    print(f"ok: chain intact → {journal}")
    return 0


def _cmd_mcp(_args: argparse.Namespace) -> int:
    from .mcp_server import run_stdio

    run_stdio()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="lanledger",
        description=(
            "LAN neighbor diff journal (snapshot → commit → what-changed). "
            "Each line has seq, prev_hash, and hash. `verify` walks the chain. "
            "A full rewrite that recomputes hashes can still forge it."
        ),
    )
    p.add_argument("--version", action="version", version=f"lanledger {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("snapshot", help="Capture current neighbor table to JSON")
    s.add_argument(
        "--out",
        default=None,
        help="Output path (default ~/.lanledger/snapshots/<UTC stamp>.json)",
    )
    s.set_defaults(func=_cmd_snapshot)

    c = sub.add_parser("commit", help="Diff two snapshots; append events to journal")
    c.add_argument("--prev", required=True, help="Previous snapshot JSON")
    c.add_argument("--next", required=True, help="Next snapshot JSON")
    c.add_argument("--journal", help=f"Journal JSONL (default {default_journal_path()})")
    c.set_defaults(func=_cmd_commit)

    w = sub.add_parser("what-changed", help="Query journal events since a time")
    w.add_argument("--since", default="24h", help="ISO time or duration like 24h, 7d")
    w.add_argument("--journal", help="Journal JSONL path")
    w.add_argument("--json", action="store_true", help="Print JSON array")
    w.set_defaults(func=_cmd_what_changed)

    v = sub.add_parser(
        "verify",
        help="Walk the journal hash chain",
        description=(
            "Walk seq, prev_hash, and hash. "
            "detects in-place edits and torn writes; "
            "does NOT detect tail truncation or file deletion."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    v.add_argument("--journal", help="Journal JSONL path")
    v.set_defaults(func=_cmd_verify)

    m = sub.add_parser("mcp", help="Run stdio MCP server (tool: what_changed)")
    m.set_defaults(func=_cmd_mcp)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
