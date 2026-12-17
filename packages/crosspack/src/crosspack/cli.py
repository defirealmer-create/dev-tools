"""crosspack CLI — check, paths, map."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .hosts import HOSTS, all_destinations, format_paths_row
from .lint import check_skill
from .map import map_skill


def _cmd_check(args: argparse.Namespace) -> int:
    result = check_skill(Path(args.skill_dir))
    if result.ok:
        name = result.name or Path(args.skill_dir).name
        print(f"ok: {name}")
        return 0
    for err in result.errors:
        print(f"error: {err}", file=sys.stderr)
    return 1


def _cmd_paths(args: argparse.Namespace) -> int:
    skill_dir = Path(args.skill_dir)
    result = check_skill(skill_dir)
    # Always surface lint failures (not only when name is missing).
    if not result.ok:
        for err in result.errors:
            print(f"error: {err}", file=sys.stderr)
    # A missing directory must not look like a successful path dump.
    if not skill_dir.exists() or not skill_dir.is_dir():
        return 1

    skill_name = result.name or skill_dir.resolve().name
    cursor_path = "cursor-native" if args.path == "cursor-native" else "shared"
    for dest in all_destinations(cursor_path=cursor_path):
        print(format_paths_row(dest, skill_name))
    return 0 if result.ok else 1


def _cmd_map(args: argparse.Namespace) -> int:
    cursor_path = "cursor-native" if args.path == "cursor-native" else "shared"
    host = args.host
    result = map_skill(
        Path(args.skill_dir),
        host=host,
        write=args.write,
        force=args.force,
        cursor_path=cursor_path,
        project_root=Path(args.project_root) if args.project_root else None,
        include_user=args.user,
    )
    for row in result.rows:
        print(row.format())
    for note in result.notes:
        print(f"hint: {note}", file=sys.stderr)
    for err in result.errors:
        print(f"error: {err}", file=sys.stderr)
    return 0 if result.ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="crosspack",
        description="Lint and map Agent Skills across Claude, Codex, Grok, and Cursor",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    check_p = sub.add_parser("check", help="lint a skill directory")
    check_p.add_argument("skill_dir", type=str)
    check_p.set_defaults(func=_cmd_check)

    paths_p = sub.add_parser(
        "paths",
        help="print host|scope|destination for Claude/Codex/Grok/Cursor",
    )
    paths_p.add_argument("skill_dir", type=str)
    paths_p.add_argument(
        "--path",
        choices=["cursor-native"],
        default=None,
        help="use .cursor/skills for Cursor project path",
    )
    paths_p.set_defaults(func=_cmd_paths)

    map_p = sub.add_parser(
        "map",
        help="map skill to host destinations (dry-run by default)",
    )
    map_p.add_argument("skill_dir", type=str)
    map_p.add_argument(
        "--host",
        choices=["all", *HOSTS],
        default="all",
        help="target host (default: all)",
    )
    map_p.add_argument(
        "--write",
        action="store_true",
        help=(
            "copy the skill into project destinations "
            "(.claude, .agents, .grok, .cursor). Does not write "
            "~/.claude, ~/.agents, ~/.cursor, or ~/.grok unless --user is set."
        ),
    )
    map_p.add_argument(
        "--user",
        action="store_true",
        help=(
            "also copy into user-home skill directories "
            "(~/.claude, ~/.agents, ~/.cursor, ~/.grok). Off by default."
        ),
    )
    map_p.add_argument(
        "--force",
        action="store_true",
        help="overwrite existing destination directories",
    )
    map_p.add_argument(
        "--path",
        choices=["cursor-native"],
        default=None,
        help="use .cursor/skills for Cursor project path",
    )
    map_p.add_argument(
        "--project-root",
        default=None,
        help=argparse.SUPPRESS,  # testing hook
    )
    map_p.set_defaults(func=_cmd_map)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
